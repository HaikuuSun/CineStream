"""CRUD de películas y consulta pública."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from bson import ObjectId
from pymongo import ReturnDocument

from config.database import get_db
from models import (
    PeliculaActualizar,
    PeliculaCrear,
    bson_a_json,
    documento_pelicula,
)
from utils.auth import usuario_admin

router = APIRouter(prefix="/api/peliculas", tags=["Películas"])


@router.get("")
def listar_peliculas(
    q: str | None = Query(None, max_length=100, description="Busca por título o género"),
    solo_disponibles: bool = True,
):
    filtro: dict = {}
    if solo_disponibles:
        filtro["disponible"] = True
    if q and q.strip():
        filtro["$text"] = {"$search": q.strip()}
    cursor = get_db()["peliculas"].find(filtro).sort("titulo", 1).limit(100)
    return [bson_a_json(doc) for doc in cursor]


@router.get("/{pelicula_id}")
def obtener_pelicula(pelicula_id: str):
    try:
        oid = ObjectId(pelicula_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Película no encontrada.") from None
    doc = get_db()["peliculas"].find_one({"_id": oid})
    if doc is None:
        raise HTTPException(status_code=404, detail="Película no encontrada.")
    return bson_a_json(doc)


@router.post("", status_code=status.HTTP_201_CREATED)
def crear_pelicula(datos: PeliculaCrear, _admin: dict = Depends(usuario_admin)):
    doc = documento_pelicula(datos)
    resultado = get_db()["peliculas"].insert_one(doc)
    doc["_id"] = resultado.inserted_id
    return bson_a_json(doc)


@router.patch("/{pelicula_id}")
def actualizar_pelicula(
    pelicula_id: str,
    datos: PeliculaActualizar,
    _admin: dict = Depends(usuario_admin),
):
    try:
        oid = ObjectId(pelicula_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Película no encontrada.") from None
    actualizado = get_db()["peliculas"].find_one_and_update(
        {"_id": oid},
        {"$set": datos.campos_a_actualizar()},
        return_document=ReturnDocument.AFTER,
    )
    if actualizado is None:
        raise HTTPException(status_code=404, detail="Película no encontrada.")
    return bson_a_json(actualizado)


@router.delete("/{pelicula_id}", status_code=status.HTTP_204_NO_CONTENT)
def eliminar_pelicula(pelicula_id: str, _admin: dict = Depends(usuario_admin)):
    try:
        oid = ObjectId(pelicula_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Película no encontrada.") from None
    db = get_db()
    funciones = db["funciones"].count_documents({"pelicula_id": oid})
    if funciones:
        raise HTTPException(
            status_code=409,
            detail="No se puede eliminar: existen funciones asociadas.",
        )
    resultado = db["peliculas"].delete_one({"_id": oid})
    if not resultado.deleted_count:
        raise HTTPException(status_code=404, detail="Película no encontrada.")
