"""
Pruebas automatizadas del backend de Code Tutor.

Ejecutar desde la carpeta backend con:
    pip install pytest
    python -m pytest tests -v
"""

import app.auth as auth
import app.db as db
from app.db import registrar_intento
from app.utils import salida_coincide, truncar_texto


class RespuestaJudge0Simulada:
    def __init__(self, datos):
        self._datos = datos

    def raise_for_status(self):
        return None

    def json(self):
        return self._datos


def simular_judge0(monkeypatch, stdout="", stderr=None, estado="Accepted"):
    import app.routers.sandbox as sandbox

    datos = {"stdout": stdout, "stderr": stderr, "compile_output": None,
             "status": {"description": estado}, "time": "0.01", "memory": 3000}
    monkeypatch.setattr(sandbox.httpx, "post", lambda *a, **k: RespuestaJudge0Simulada(datos))


# --- Catálogo ---------------------------------------------------------------

def test_p01_servicio_responde(cliente):
    assert cliente.get("/health").status_code == 200


def test_p02_catalogo_base_completo(cliente):
    datos = cliente.get("/ejercicios").json()
    lenguajes = [e["lenguaje"] for e in datos["ejercicios"]]
    assert lenguajes.count("python") == 14 and lenguajes.count("java") == 14


def test_p03_ejercicio_inexistente(cliente):
    assert cliente.get("/ejercicios/no-existe").status_code == 404


# --- Ejecución de código ----------------------------------------------------

def test_p04_codigo_vacio_rechazado(cliente):
    r = cliente.post("/sandbox/ejecutar", json={"codigo": "   ", "lenguaje": "python"})
    assert r.status_code == 422


def test_p05_codigo_muy_largo_rechazado(cliente):
    r = cliente.post("/sandbox/ejecutar", json={"codigo": "x" * 5001, "lenguaje": "python"})
    assert r.status_code == 422


def test_p06_lenguaje_no_soportado(cliente):
    r = cliente.post("/sandbox/ejecutar", json={"codigo": "print(1)", "lenguaje": "ruby"})
    assert r.status_code == 422


def test_p07_salida_correcta_marca_resuelto(cliente, monkeypatch):
    simular_judge0(monkeypatch, stdout="1190.0\n")
    r = cliente.post("/sandbox/ejecutar", json={
        "codigo": "print(1190.0)", "lenguaje": "python",
        "sesion_id": "prueba-07", "ejercicio_id": "var-01-py"})
    assert r.status_code == 200 and r.json()["resuelto"] is True


def test_p08_salida_distinta_no_marca_resuelto(cliente, monkeypatch):
    simular_judge0(monkeypatch, stdout="1000.19\n")
    r = cliente.post("/sandbox/ejecutar", json={
        "codigo": "print(1000.19)", "lenguaje": "python",
        "sesion_id": "prueba-08", "ejercicio_id": "var-01-py"})
    assert r.status_code == 200 and r.json()["resuelto"] is False


def test_p09_error_largo_recortado(cliente, monkeypatch):
    simular_judge0(monkeypatch, stderr="\n".join(f"linea {i}" for i in range(500)),
                   estado="Runtime Error (NZEC)")
    r = cliente.post("/sandbox/ejecutar", json={"codigo": "f()", "lenguaje": "python"})
    assert len(r.json()["error"].splitlines()) == 21  # 20 líneas + aviso de omitidas


def test_p10_comparacion_de_salidas():
    assert salida_coincide("1190.0\n", "1190.0")
    assert not salida_coincide("1190", "1190.0")
    assert truncar_texto("a\nb") == "a\nb"


# --- Tutor de IA (validaciones previas a la API) -----------------------------

def consulta_tutor(**cambios):
    base = {"codigo": "print(1)", "pregunta": "¿Por qué falla?", "lenguaje": "python",
            "sesion_id": "prueba-tutor", "ejercicio_id": "var-01-py"}
    base.update(cambios)
    return base


def test_p11_pregunta_muy_larga_rechazada(cliente):
    r = cliente.post("/ai/tutor", json=consulta_tutor(pregunta="a" * 501))
    assert r.status_code == 422


def test_p12_limite_de_consultas(cliente):
    for _ in range(15):
        registrar_intento("prueba-limite", "var-01-py", "pregunta", False)
    r = cliente.post("/ai/tutor", json=consulta_tutor(sesion_id="prueba-limite"))
    assert r.status_code == 429


# --- Acceso docente -----------------------------------------------------------

def test_p13_panel_cerrado_exige_token(cliente, panel_cerrado):
    assert cliente.get("/docente/resumen").status_code == 401


def test_p14_login_correcto_da_acceso(cliente, panel_cerrado):
    r = cliente.post("/auth/login", json={"usuario": "profe_prueba", "clave": "clave_prueba"})
    token = r.json()["token"]
    r2 = cliente.get("/docente/resumen", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 200


def test_p15_token_alterado_rechazado(cliente, panel_cerrado):
    token = auth.crear_token("profe_prueba") + "x"
    r = cliente.get("/docente/resumen", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_p16_bloqueo_tras_cinco_intentos_fallidos(cliente):
    auth._fallidos.clear()
    for _ in range(5):
        r = cliente.post("/auth/login", json={"usuario": "profe_prueba", "clave": "mala"})
        assert r.status_code == 401
    r = cliente.post("/auth/login", json={"usuario": "profe_prueba", "clave": "clave_prueba"})
    assert r.status_code == 429
    auth._fallidos.clear()


# --- Gestión de ejercicios por el docente --------------------------------------

def test_p17_crear_editar_y_eliminar_ejercicio_propio(cliente):
    nuevo = {"titulo": "Ejercicio de prueba", "tema": "variables", "nivel": "básico",
             "lenguaje": "python", "enunciado": "Imprime 5.", "codigo_base": "",
             "salida_esperada": "5"}
    r = cliente.post("/docente/ejercicios", json=nuevo)
    assert r.status_code == 200
    ejercicio_id = r.json()["id"]
    assert cliente.get(f"/ejercicios/{ejercicio_id}").status_code == 200
    r = cliente.put(f"/docente/ejercicios/{ejercicio_id}", json={**nuevo, "titulo": "Editado"})
    assert r.status_code == 200
    assert cliente.delete(f"/docente/ejercicios/{ejercicio_id}").status_code == 200
    assert cliente.get(f"/ejercicios/{ejercicio_id}").status_code == 404


def test_p18_ocultar_y_restaurar_ejercicio_base(cliente):
    ids = lambda: [e["id"] for e in cliente.get("/ejercicios").json()["ejercicios"]]
    cliente.post("/docente/ejercicios/var-02-py/visibilidad", json={"oculto": True})
    assert "var-02-py" not in ids()
    cliente.post("/docente/ejercicios/var-02-py/visibilidad", json={"oculto": False})
    assert "var-02-py" in ids()


# --- Seguridad del navegador (CORS) -------------------------------------------

def preflight(cliente, origen):
    return cliente.options("/ejercicios", headers={
        "Origin": origen, "Access-Control-Request-Method": "GET"})


def test_p19_cors_acepta_la_aplicacion(cliente):
    r = preflight(cliente, "https://lti-code-tutor-frontend.vercel.app")
    assert r.headers.get("access-control-allow-origin") == "https://lti-code-tutor-frontend.vercel.app"


def test_p20_cors_rechaza_otros_sitios(cliente):
    for origen in ("https://sitio-ajeno.com", "https://lti-code-tutor-frontend.vercel.app.evil.com"):
        assert preflight(cliente, origen).headers.get("access-control-allow-origin") is None


# --- Modo de validación con usuarios ----------------------------------------

def _inicio(codigo, **cambios):
    datos = {"codigo": codigo, "apodo": "Gato", "lenguaje": "python",
             "ha_programado": False, "mayor_de_edad": True, "acepta": True}
    datos.update(cambios)
    return datos


def test_p21_validacion_exige_consentimiento(cliente):
    assert cliente.post("/validacion/inicio", json=_inicio("P90", acepta=False)).status_code == 400
    assert cliente.post("/validacion/inicio", json=_inicio("P90", mayor_de_edad=False)).status_code == 400
    assert cliente.post("/validacion/inicio", json=_inicio("X1")).status_code == 422


def test_p22_validacion_flujo_completo(cliente):
    sesion = cliente.post("/validacion/inicio", json=_inicio("P91")).json()["sesion_id"]
    assert sesion.startswith("val-P91-")
    tarea = {"sesion_id": sesion, "tarea": 1, "segundos": 42, "saltada": False}
    assert cliente.post("/validacion/tarea", json=tarea).status_code == 200
    assert cliente.post("/validacion/tarea", json=tarea).status_code == 200
    encuesta = {"sesion_id": sesion, "respuestas": {"facil_uso": 5, "mejoraria": ""}}
    assert cliente.post("/validacion/encuesta", json=encuesta).status_code == 200
    # El enlace de un participante que terminó no se puede reutilizar.
    assert cliente.post("/validacion/inicio", json=_inicio("P91")).status_code == 409
    conn = db.get_connection()
    total = conn.execute(
        "SELECT COUNT(*) AS total FROM validacion_tareas WHERE sesion_id = ?", (sesion,)
    ).fetchone()["total"]
    conn.close()
    assert total == 1


def test_p23_validacion_rechaza_datos_invalidos(cliente):
    sin_sesion = {"sesion_id": "no-existe", "tarea": 1, "segundos": 1}
    assert cliente.post("/validacion/tarea", json=sin_sesion).status_code == 404
    mala = {"sesion_id": "no-existe", "respuestas": {"facil_uso": 9}}
    assert cliente.post("/validacion/encuesta", json=mala).status_code == 422
