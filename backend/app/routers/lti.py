"""
Integración LTI 1.3 (herramienta). Flujo:

1. La plataforma llama a GET/POST /lti/login (inicio de sesión OIDC). Se
   valida el emisor, se guarda un state y un nonce de un solo uso y se
   redirige al navegador a la URL de autenticación de la plataforma.
2. La plataforma devuelve un id_token firmado a POST /lti/launch. Se valida
   state, firma (llaves públicas de la plataforma), emisor, audiencia,
   vencimiento, nonce, tipo de mensaje, versión y despliegue.
3. Del token se toman solo el rol y un identificador de usuario, que se
   transforma en un código anónimo (no se guarda nombre ni correo). El
   navegador entra a la aplicación con un token firmado de 5 minutos, que
   /lti/sesion canjea por el código de sesión.

No incluye Assignment and Grade Services (devolución de notas).

Variables de entorno de la plataforma registrada:
  LTI_ISSUER, LTI_CLIENT_ID, LTI_DEPLOYMENT_ID (opcional),
  LTI_AUTH_URL, LTI_JWKS_URL, FRONTEND_URL, LTI_LAUNCH_URL (opcional).
Llave de la herramienta: LTI_PRIVATE_KEY (PEM); si falta, se genera una
al iniciar el servidor.
"""

import base64
import hashlib
import json
import os
import secrets
import time
from datetime import datetime, timedelta
from urllib.parse import urlencode

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import RedirectResponse

from app import auth
from app.db import USA_POSTGRES, get_connection
from app.logger import logger

router = APIRouter()

CLAIM = "https://purl.imsglobal.org/spec/lti/claim/"
ROL_DOCENTE = ("instructor", "administrator", "contentdeveloper", "teachingassistant")
VIGENCIA_STATE_SEGUNDOS = 10 * 60
VIGENCIA_ENTRADA_SEGUNDOS = 5 * 60


def _cfg(nombre: str, defecto: str = "") -> str:
    return os.getenv(nombre, defecto).strip()


def _llave_privada():
    pem = _cfg("LTI_PRIVATE_KEY").replace("\\n", "\n")
    if pem:
        return serialization.load_pem_private_key(pem.encode(), password=None)
    return _llave_generada


_llave_generada = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwk_publica() -> dict:
    publica = _llave_privada().public_key()
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(publica))
    jwk.update({"use": "sig", "alg": "RS256", "kid": "code-tutor-1"})
    return jwk


@router.get("/jwks")
def jwks():
    """Llaves públicas de la herramienta."""
    return {"keys": [_jwk_publica()]}


def _plataforma() -> dict:
    datos = {
        "iss": _cfg("LTI_ISSUER"),
        "client_id": _cfg("LTI_CLIENT_ID"),
        "deployment_id": _cfg("LTI_DEPLOYMENT_ID"),
        "auth_url": _cfg("LTI_AUTH_URL"),
        "jwks_url": _cfg("LTI_JWKS_URL"),
    }
    faltan = [k for k in ("iss", "client_id", "auth_url", "jwks_url") if not datos[k]]
    if faltan:
        raise HTTPException(
            status_code=503, detail="La plataforma LTI no está configurada en el servidor."
        )
    return datos


def _url_lanzamiento(request: Request) -> str:
    return _cfg("LTI_LAUNCH_URL") or str(request.url_for("lti_launch"))


def _limpiar_estados(conn):
    limite = datetime.utcnow() - timedelta(seconds=VIGENCIA_STATE_SEGUNDOS)
    conn.execute(
        "DELETE FROM lti_estados WHERE creado_en < ?",
        (limite if USA_POSTGRES else limite.strftime("%Y-%m-%d %H:%M:%S"),),
    )


async def _inicio(request: Request, params: dict):
    plataforma = _plataforma()
    if params.get("iss") != plataforma["iss"]:
        raise HTTPException(status_code=400, detail="Emisor no registrado.")
    if params.get("client_id") and params["client_id"] != plataforma["client_id"]:
        raise HTTPException(status_code=400, detail="client_id no registrado.")
    if not params.get("login_hint"):
        raise HTTPException(status_code=400, detail="Falta login_hint.")

    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    conn = get_connection()
    _limpiar_estados(conn)
    conn.execute("INSERT INTO lti_estados (state, nonce) VALUES (?, ?)", (state, nonce))
    conn.commit()
    conn.close()

    consulta = {
        "scope": "openid",
        "response_type": "id_token",
        "response_mode": "form_post",
        "prompt": "none",
        "client_id": plataforma["client_id"],
        "redirect_uri": _url_lanzamiento(request),
        "login_hint": params["login_hint"],
        "state": state,
        "nonce": nonce,
    }
    if params.get("lti_message_hint"):
        consulta["lti_message_hint"] = params["lti_message_hint"]
    separador = "&" if "?" in plataforma["auth_url"] else "?"
    return RedirectResponse(plataforma["auth_url"] + separador + urlencode(consulta), status_code=302)


@router.get("/login")
async def lti_login_get(request: Request):
    return await _inicio(request, dict(request.query_params))


@router.post("/login")
async def lti_login_post(request: Request):
    return await _inicio(request, dict((await request.form()).items()))


def _llaves_plataforma(url: str) -> dict:
    """Descarga las llaves públicas de la plataforma (se puede reemplazar en pruebas)."""
    respuesta = httpx.get(url, timeout=10)
    respuesta.raise_for_status()
    return respuesta.json()


def _validar_token(id_token: str, plataforma: dict, nonce_esperado: str) -> dict:
    try:
        kid = jwt.get_unverified_header(id_token).get("kid")
        llaves = _llaves_plataforma(plataforma["jwks_url"]).get("keys", [])
        jwk = next((k for k in llaves if k.get("kid") == kid), None) or (
            llaves[0] if len(llaves) == 1 and not kid else None
        )
        if not jwk:
            raise ValueError("No hay una llave pública que coincida con el token.")
        llave = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(jwk))
        datos = jwt.decode(
            id_token,
            llave,
            algorithms=["RS256"],
            audience=plataforma["client_id"],
            issuer=plataforma["iss"],
            leeway=60,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "nonce"]},
        )
    except Exception as error:
        logger.warning(f"Lanzamiento LTI rechazado: {repr(error)}")
        raise HTTPException(status_code=401, detail="El token del lanzamiento no es válido.")

    if not secrets.compare_digest(str(datos.get("nonce")), nonce_esperado):
        raise HTTPException(status_code=401, detail="Nonce no válido.")
    if datos.get(CLAIM + "message_type") != "LtiResourceLinkRequest":
        raise HTTPException(status_code=400, detail="Tipo de mensaje LTI no soportado.")
    if datos.get(CLAIM + "version") != "1.3.0":
        raise HTTPException(status_code=400, detail="Versión de LTI no soportada.")
    if plataforma["deployment_id"] and datos.get(CLAIM + "deployment_id") != plataforma["deployment_id"]:
        raise HTTPException(status_code=401, detail="Despliegue no registrado.")
    return datos


def _firmar_entrada(carga: dict) -> str:
    cuerpo = base64.urlsafe_b64encode(json.dumps(carga).encode()).decode()
    return f"{cuerpo}.{auth._firmar(cuerpo)}"


@router.post("/launch", name="lti_launch")
async def lti_launch(request: Request, id_token: str = Form(...), state: str = Form(...)):
    plataforma = _plataforma()
    conn = get_connection()
    _limpiar_estados(conn)
    fila = conn.execute("SELECT nonce FROM lti_estados WHERE state = ?", (state,)).fetchone()
    if fila:  # el state es de un solo uso
        conn.execute("DELETE FROM lti_estados WHERE state = ?", (state,))
        conn.commit()
    conn.close()
    if not fila:
        raise HTTPException(status_code=401, detail="State no válido o vencido.")

    datos = _validar_token(id_token, plataforma, fila["nonce"])

    roles = " ".join(datos.get(CLAIM + "roles", [])).lower()
    docente = any(r in roles for r in ROL_DOCENTE)
    # Solo se conserva un código anónimo derivado del identificador del usuario.
    anonimo = hashlib.sha256(f"{plataforma['iss']}|{datos['sub']}".encode()).hexdigest()[:16]
    entrada = _firmar_entrada({
        "sesion": f"lti-{anonimo}",
        "rol": "docente" if docente else "estudiante",
        "vence": int(time.time()) + VIGENCIA_ENTRADA_SEGUNDOS,
    })
    logger.info(f"Lanzamiento LTI correcto | usuario=lti-{anonimo} | rol={'docente' if docente else 'estudiante'}")
    destino = _cfg("FRONTEND_URL", "https://lti-code-tutor-frontend.vercel.app")
    return RedirectResponse(f"{destino}/?{urlencode({'lti': entrada})}", status_code=303)


@router.get("/sesion")
def canjear_entrada(token: str):
    """Canjea el token de entrada del lanzamiento por el código de sesión y el rol."""
    try:
        cuerpo, firma = token.split(".", 1)
        if not secrets.compare_digest(firma, auth._firmar(cuerpo)):
            raise ValueError("firma")
        carga = json.loads(base64.urlsafe_b64decode(cuerpo.encode()))
        if int(carga["vence"]) < time.time():
            raise ValueError("vencido")
    except Exception:
        raise HTTPException(status_code=401, detail="La entrada desde la plataforma venció. Vuelve a abrir la herramienta.")
    return {"sesion_id": carga["sesion"], "rol": carga["rol"]}
