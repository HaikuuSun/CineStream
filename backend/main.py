"""API del sistema de cine (FastAPI).

Ejecutar desde la carpeta backend/:
    python -m uvicorn main:app --reload --port 8000
Documentación técnica: ../Documentacion_CineStream.docx
"""

import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

load_dotenv()

from config.database import (  # noqa: E402
    DatabaseError,
    close_connection,
    get_db,
    inicializar_base_datos,
    ping,
)
from routers import compras, funciones, peliculas, usuarios  # noqa: E402

logger = logging.getLogger("cine")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # La API arranca aunque Atlas no responda, para poder mostrar el
    # problema en /api/salud en lugar de caerse sin explicación.
    try:
        resumen = inicializar_base_datos()
        logger.warning("Base de datos lista: %s", resumen)
    except DatabaseError as exc:
        logger.error("No se pudo inicializar la base de datos: %s", exc)
    yield
    close_connection()


app = FastAPI(
    title="CineStream",
    version="1.0.0",
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
)

origenes = {"http://127.0.0.1:5500", "http://localhost:5500"}
origenes.update(
    o.strip() for o in os.getenv("FRONTEND_ORIGIN", "").split(",") if o.strip()
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(origenes),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(DatabaseError)
async def error_base_datos(request: Request, exc: DatabaseError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(PyMongoError)
async def error_pymongo(request: Request, exc: PyMongoError):
    logger.error("Error de MongoDB: %s", exc)
    return JSONResponse(
        status_code=503,
        content={"detail": "Error al comunicarse con la base de datos."},
    )


@app.get("/", tags=["Sistema"])
def raiz():
    return {"mensaje": "API de CineStream"}


@app.get("/api/salud", tags=["Sistema"])
def salud():
    """Estado de la API y de la conexión con MongoDB Atlas."""
    try:
        ping()
        db = get_db()
        return {
            "api": "ok",
            "base_datos": {
                "estado": "ok",
                "nombre": db.name,
                "colecciones": sorted(db.list_collection_names()),
            },
        }
    except (DatabaseError, PyMongoError) as exc:
        return JSONResponse(
            status_code=503,
            content={"api": "ok", "base_datos": {"estado": "error", "detalle": str(exc)}},
        )


app.include_router(peliculas.router)
app.include_router(funciones.router)
app.include_router(usuarios.router)
app.include_router(compras.router)
