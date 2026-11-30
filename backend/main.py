"""
Punto de entrada del backend — lti-code-tutor

Levanta el servidor con:
    uvicorn main:app --reload
"""

import os

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import health, lti, ai, ejercicios, sandbox, docente, validacion
from app import auth
from app.db import init_db, cargar_catalogo_inicial
from app.catalogo_ejercicios import CATALOGO_EJERCICIOS

app = FastAPI(
    title="LTI Code Tutor API",
    description="Backend del sistema LTI-Blackboard con tutor de IA para Python y Java.",
    version="0.1.0",
)

init_db()
cargar_catalogo_inicial(CATALOGO_EJERCICIOS)

# CORS: solo la aplicación web puede consultar el backend desde el navegador.
# - CORS_ORIGENES: lista separada por comas (por defecto, producción en Vercel
#   y el servidor local de Vite para desarrollo).
# - Además se aceptan los despliegues de vista previa del mismo proyecto en
#   Vercel (lti-code-tutor-frontend-*.vercel.app).
ORIGENES_POR_DEFECTO = (
    "https://lti-code-tutor-frontend.vercel.app,"
    "http://localhost:5173,http://127.0.0.1:5173"
)
origenes_permitidos = [
    o.strip() for o in os.getenv("CORS_ORIGENES", ORIGENES_POR_DEFECTO).split(",") if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origenes_permitidos,
    allow_origin_regex=r"https://lti-code-tutor-frontend(-[a-z0-9-]+)?\.vercel\.app",
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health.router)
app.include_router(lti.router, prefix="/lti", tags=["LTI"])
app.include_router(ai.router, prefix="/ai", tags=["IA / Tutor"])
app.include_router(ejercicios.router, prefix="/ejercicios", tags=["Ejercicios"])
app.include_router(sandbox.router, prefix="/sandbox", tags=["Sandbox de ejecución"])
app.include_router(validacion.router, prefix="/validacion", tags=["Validación con usuarios"])
app.include_router(auth.router, prefix="/auth", tags=["Acceso docente"])
app.include_router(
    docente.router,
    prefix="/docente",
    tags=["Panel Docente"],
    dependencies=[Depends(auth.requiere_docente)],
)
