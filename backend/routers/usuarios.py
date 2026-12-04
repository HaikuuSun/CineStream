from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.errors import DuplicateKeyError

from bson import ObjectId
from pymongo import ReturnDocument

from config.database import get_db
from models import (
    LoginRequest,
    UsuarioActualizar,
    UsuarioActualizarAdmin,
    UsuarioAdminCrear,
    UsuarioRegistro,
    bson_a_json,
    documento_usuario,
)
from utils.auth import crear_token, hash_password, usuario_actual, usuario_admin, verify_password

router = APIRouter(prefix="/api/usuarios", tags=["Usuarios"])


@router.post("/registro", status_code=status.HTTP_201_CREATED)
def registrar(datos: UsuarioRegistro):
    usuarios = get_db()["usuarios"]
    if usuarios.find_one({"correo": datos.correo}):
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo.")
    doc = documento_usuario(datos, hash_password(datos.password))
    try:
        resultado = usuarios.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo.") from None
    doc["_id"] = resultado.inserted_id
    return {"token": crear_token(doc), "usuario": bson_a_json(doc)}


@router.post("/login")
def iniciar_sesion(datos: LoginRequest):
    usuario = get_db()["usuarios"].find_one({"correo": datos.correo})
    if not usuario or not verify_password(datos.password, usuario.get("password_hash", "")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Correo o contraseña incorrectos.")
    if not usuario.get("activo", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="La cuenta está inactiva.")
    return {"token": crear_token(usuario), "usuario": bson_a_json(usuario)}


@router.get("/perfil")
def perfil(usuario: dict = Depends(usuario_actual)):
    return bson_a_json(usuario)


@router.patch("/perfil")
def actualizar_perfil(datos: UsuarioActualizar, usuario: dict = Depends(usuario_actual)):
    cambios = datos.campos_a_actualizar()
    if "password" in datos.model_dump(exclude_unset=True):
        cambios["password_hash"] = hash_password(datos.password)
    resultado = get_db()["usuarios"].find_one_and_update(
        {"_id": usuario["_id"]},
        {"$set": cambios},
        return_document=ReturnDocument.AFTER,
    )
    return bson_a_json(resultado)


@router.get("")
def listar_usuarios(_admin: dict = Depends(usuario_admin)):
    cursor = get_db()["usuarios"].find().sort("nombre_completo", 1)
    return [bson_a_json(doc) for doc in cursor]


@router.post("", status_code=status.HTTP_201_CREATED)
def crear_usuario_admin(datos: UsuarioAdminCrear, _admin: dict = Depends(usuario_admin)):
    usuarios = get_db()["usuarios"]
    if usuarios.find_one({"correo": datos.correo}):
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo.")
    doc = documento_usuario(
        datos,
        hash_password(datos.password),
        rol=datos.rol.value,
        activo=datos.activo,
    )
    try:
        resultado = usuarios.insert_one(doc)
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Ya existe una cuenta con ese correo.") from None
    doc["_id"] = resultado.inserted_id
    return bson_a_json(doc)


@router.patch("/{usuario_id}")
def actualizar_usuario(
    usuario_id: str,
    datos: UsuarioActualizarAdmin,
    _admin: dict = Depends(usuario_admin),
):
    try:
        oid = ObjectId(usuario_id)
    except Exception:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.") from None
    cambios = datos.model_dump(exclude_unset=True)
    if "password" in cambios:
        cambios["password_hash"] = hash_password(cambios.pop("password"))
    if "rol" in cambios:
        cambios["rol"] = cambios["rol"].value if hasattr(cambios["rol"], "value") else cambios["rol"]
    actualizado = get_db()["usuarios"].find_one_and_update(
        {"_id": oid},
        {"$set": cambios},
        return_document=ReturnDocument.AFTER,
    )
    if actualizado is None:
        raise HTTPException(status_code=404, detail="Usuario no encontrado.")
    return bson_a_json(actualizado)
