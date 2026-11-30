"""
Modo de validación con usuarios.

La aplicación web lo activa solo con un enlace del tipo ?p=P01. Guarda el
consentimiento (con un apodo, nunca el nombre real), el tiempo por tarea y la
encuesta final. Las ejecuciones y consultas al tutor quedan en las tablas de
siempre, asociadas a una sesión que empieza con "val-".

Códigos: P01 a P99 para participantes y T01 a T99 para pruebas del equipo
(las "T" se excluyen de los resultados).

No hay ninguna ruta que lea los datos: los resultados se consultan
directamente en la base (backend/resultados_validacion.sql).
"""

import json
import uuid
from datetime import datetime
from typing import Dict, Union

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.db import get_connection

router = APIRouter()

TOTAL_TAREAS = 4


class Inicio(BaseModel):
    codigo: str = Field(pattern=r"^[PT]\d{2}$")
    apodo: str = Field(min_length=1, max_length=30)
    lenguaje: str = Field(pattern=r"^(python|java)$")
    ha_programado: bool
    mayor_de_edad: bool
    acepta: bool

    @field_validator("apodo")
    @classmethod
    def limpiar_apodo(cls, valor: str) -> str:
        valor = valor.strip()
        if not valor:
            raise ValueError("Escribe un apodo.")
        return valor


class Tarea(BaseModel):
    sesion_id: str
    tarea: int = Field(ge=1, le=TOTAL_TAREAS)
    segundos: int = Field(ge=0, le=6 * 3600)
    saltada: bool = False


class Encuesta(BaseModel):
    sesion_id: str
    respuestas: Dict[str, Union[int, str]]

    @field_validator("respuestas")
    @classmethod
    def validar_respuestas(cls, valor):
        if not valor or len(valor) > 20:
            raise ValueError("Encuesta incompleta.")
        for clave, dato in valor.items():
            if isinstance(dato, int) and not 1 <= dato <= 5:
                raise ValueError("Las notas van de 1 a 5.")
            if len(clave) > 40 or (isinstance(dato, str) and len(dato) > 1000):
                raise ValueError("Respuesta demasiado larga.")
        return valor


def _participante(conn, sesion_id: str):
    fila = conn.execute(
        "SELECT codigo, terminado_en FROM validacion_participantes WHERE sesion_id = ?",
        (sesion_id,),
    ).fetchone()
    if not fila:
        conn.close()
        raise HTTPException(status_code=404, detail="La sesión de validación no existe.")
    return fila


@router.post("/inicio")
def iniciar(datos: Inicio):
    if not (datos.acepta and datos.mayor_de_edad):
        raise HTTPException(
            status_code=400,
            detail="Para participar debes ser mayor de 18 años y aceptar el consentimiento.",
        )
    conn = get_connection()
    ya = conn.execute(
        "SELECT 1 AS existe FROM validacion_participantes "
        "WHERE codigo = ? AND terminado_en IS NOT NULL",
        (datos.codigo,),
    ).fetchone()
    # Los códigos de prueba del equipo se pueden repetir.
    if ya and datos.codigo.startswith("P"):
        conn.close()
        raise HTTPException(status_code=409, detail="Este enlace ya fue utilizado.")
    sesion_id = f"val-{datos.codigo}-{uuid.uuid4().hex[:12]}"
    conn.execute(
        "INSERT INTO validacion_participantes "
        "(sesion_id, codigo, apodo, lenguaje, ha_programado) VALUES (?, ?, ?, ?, ?)",
        (sesion_id, datos.codigo, datos.apodo, datos.lenguaje, int(datos.ha_programado)),
    )
    conn.commit()
    conn.close()
    return {"sesion_id": sesion_id}


@router.post("/tarea")
def registrar_tarea(datos: Tarea):
    conn = get_connection()
    _participante(conn, datos.sesion_id)
    # Si el navegador reintenta el envío, se reemplaza el registro anterior.
    conn.execute(
        "DELETE FROM validacion_tareas WHERE sesion_id = ? AND tarea = ?",
        (datos.sesion_id, datos.tarea),
    )
    conn.execute(
        "INSERT INTO validacion_tareas (sesion_id, tarea, segundos, saltada) VALUES (?, ?, ?, ?)",
        (datos.sesion_id, datos.tarea, datos.segundos, int(datos.saltada)),
    )
    conn.commit()
    conn.close()
    return {"ok": True}


@router.post("/encuesta")
def registrar_encuesta(datos: Encuesta):
    conn = get_connection()
    fila = _participante(conn, datos.sesion_id)
    if not fila["terminado_en"]:
        conn.execute(
            "UPDATE validacion_participantes SET respuestas = ?, terminado_en = ? WHERE sesion_id = ?",
            (
                json.dumps(datos.respuestas, ensure_ascii=False),
                datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
                datos.sesion_id,
            ),
        )
        conn.commit()
    conn.close()
    return {"ok": True}
