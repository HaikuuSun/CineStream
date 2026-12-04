from fastapi import APIRouter, Depends, HTTPException, Query, status
from bson import ObjectId
from pymongo import ReturnDocument

from config.database import get_db
from models import (
    FuncionActualizar,
    FuncionCrear,
    bson_a_json,
    documento_funcion,
)
from utils.auth import usuario_admin

router = APIRouter(prefix="/api/funciones", tags=["Funciones"])


@router.get("")
def listar_funciones(
    pelicula_id: str | None = None,
    estado: str | None = Query(None, pattern="^(activa|cancelada)$"),
):
    filtro = {}
    if pelicula_id:
        try:
            filtro["pelicula_id"] = ObjectId(pelicula_id)
        except Exception:
            raise HTTPException(status_code=404, detail="Película no encontrada.") from None
    if estado:
        filtro["estado"] = estado
    cursor = get_db()["funciones"].find(filtro).sort("fecha_hora", 1)
    resultado = []
    for funcion in cursor:
        pelicula = get_db()["peliculas"].find_one(
            {"_id": funcion["pelicula_id"]},
            {"titulo": 1, "genero": 1, "clasificacion": 1},
        )
        item = bson_a_json(funcion)
        item["pelicula"] = bson_a_json(pelicula) if pelicula else None
        resultado.append(item)
    return resultado


@router.get("/{funcion_id}")
def obtener_funcion(funcion_id: str):
    try:
        oid = ObjectId(funcion_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Función no encontrada.") from None
    funcion = get_db()["funciones"].find_one({"_id": oid})
    if funcion is None:
        raise HTTPException(status_code=404, detail="Función no encontrada.")
    pelicula = get_db()["peliculas"].find_one(
        {"_id": funcion["pelicula_id"]},
        {"titulo": 1, "genero": 1, "clasificacion": 1},
    )
    item = bson_a_json(funcion)
    item["pelicula"] = bson_a_json(pelicula) if pelicula else None
    return item


@router.post("", status_code=status.HTTP_201_CREATED)
def crear_funcion(datos: FuncionCrear, _admin: dict = Depends(usuario_admin)):
    db = get_db()
    pelicula_oid = ObjectId(datos.pelicula_id)
    if db["peliculas"].find_one({"_id": pelicula_oid}) is None:
        raise HTTPException(status_code=404, detail="Película no encontrada.")
    doc = documento_funcion(datos)
    resultado = db["funciones"].insert_one(doc)
    doc["_id"] = resultado.inserted_id
    return bson_a_json(doc)


@router.patch("/{funcion_id}")
def actualizar_funcion(
    funcion_id: str,
    datos: FuncionActualizar,
    _admin: dict = Depends(usuario_admin),
):
    try:
        oid = ObjectId(funcion_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Función no encontrada.") from None
    actualizada = get_db()["funciones"].find_one_and_update(
        {"_id": oid},
        {"$set": datos.campos_a_actualizar()},
        return_document=ReturnDocument.AFTER,
    )
    if actualizada is None:
        raise HTTPException(status_code=404, detail="Función no encontrada.")
    return bson_a_json(actualizada)


@router.post("/{funcion_id}/cancelar")
def cancelar_funcion(funcion_id: str, _admin: dict = Depends(usuario_admin)):
    try:
        oid = ObjectId(funcion_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Función no encontrada.") from None
    db = get_db()
    funcion = db["funciones"].find_one_and_update(
        {"_id": oid},
        {"$set": {"estado": "cancelada"}},
        return_document=ReturnDocument.AFTER,
    )
    if funcion is None:
        raise HTTPException(status_code=404, detail="Función no encontrada.")
    db["transacciones"].update_many(
        {"funcion_id": oid, "estado": "pagada"},
        {"$set": {"estado": "cancelada"}},
    )
    return bson_a_json(funcion)
