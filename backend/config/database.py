"""Conexión a MongoDB Atlas, validadores $jsonSchema e índices.

- La URI y el nombre de la base se leen SOLO de variables de entorno (.env).
- ``get_client()`` crea un único MongoClient (singleton) y lo reutiliza.
- ``inicializar_base_datos()`` es idempotente: crea o actualiza las
  colecciones con validación estricta y crea los índices.
"""

import os
import logging

from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, TEXT, MongoClient
from pymongo.database import Database
from pymongo.errors import OperationFailure, PyMongoError

load_dotenv()

_client: MongoClient | None = None
logger = logging.getLogger("cine")


class DatabaseError(Exception):
    """Error de configuración o de conexión con la base de datos."""


def _leer_uri() -> str:
    uri = os.getenv("MONGO_URI", "").strip()
    if not uri or "<" in uri or ">" in uri:
        raise DatabaseError(
            "MONGO_URI no está configurada. Copia backend/.env.example como "
            "backend/.env y escribe allí tu cadena de conexión de Atlas."
        )
    return uri


def get_client() -> MongoClient:
    """Devuelve el cliente único; si aún no existe, lo crea y verifica."""
    global _client
    if _client is None:
        uri = _leer_uri()
        try:
            cliente = MongoClient(uri, serverSelectionTimeoutMS=5000)
            cliente.admin.command("ping")
        except PyMongoError as exc:
            # No se incluye la URI en el mensaje para no filtrar credenciales.
            raise DatabaseError(
                "No se pudo conectar a MongoDB Atlas. Revisa MONGO_URI, el "
                "usuario/contraseña y que tu IP esté en Network Access "
                f"({type(exc).__name__})."
            ) from exc
        _client = cliente
    return _client


def get_db() -> Database:
    return get_client()[os.getenv("DB_NAME", "cine_db").strip() or "cine_db"]


def ping() -> bool:
    """Comprueba que la conexión sigue viva."""
    try:
        get_client().admin.command("ping")
    except PyMongoError as exc:
        raise DatabaseError(
            f"Se perdió la conexión con MongoDB ({type(exc).__name__})."
        ) from exc
    return True


def close_connection() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None


# ------------------------------------------------------------- validadores
_ENTERO = ["int", "long"]

VALIDADORES = {
    "usuarios": {
        "bsonType": "object",
        "required": [
            "nombre_completo", "correo", "password_hash", "rol",
            "generos_preferidos", "activo", "fecha_registro",
        ],
        "properties": {
            "nombre_completo": {"bsonType": "string", "minLength": 1},
            "correo": {"bsonType": "string", "minLength": 3},
            "password_hash": {"bsonType": "string", "minLength": 1},
            "rol": {"enum": ["admin", "cliente"]},
            "generos_preferidos": {"bsonType": "array", "items": {"bsonType": "string"}},
            "activo": {"bsonType": "bool"},
            "fecha_registro": {"bsonType": "date"},
        },
    },
    "peliculas": {
        "bsonType": "object",
        "required": [
            "titulo", "genero", "duracion_min", "clasificacion",
            "descripcion", "fecha_estreno", "disponible",
        ],
        "properties": {
            "titulo": {"bsonType": "string", "minLength": 1},
            "genero": {"bsonType": "string", "minLength": 1},
            "duracion_min": {"bsonType": _ENTERO, "minimum": 1},
            "clasificacion": {"bsonType": "string"},
            "descripcion": {"bsonType": "string"},
            "fecha_estreno": {"bsonType": "date"},
            "disponible": {"bsonType": "bool"},
        },
    },
    "funciones": {
        "bsonType": "object",
        "required": [
            "pelicula_id", "sala", "fecha_hora", "precio",
            "total_asientos", "estado", "asientos",
        ],
        "properties": {
            "pelicula_id": {"bsonType": "objectId"},
            "sala": {"bsonType": "string", "minLength": 1},
            "fecha_hora": {"bsonType": "date"},
            "precio": {"bsonType": ["int", "long", "double", "decimal"], "minimum": 0},
            "total_asientos": {"bsonType": _ENTERO, "minimum": 1},
            "estado": {"enum": ["activa", "cancelada"]},
            "asientos": {"bsonType": "object"},
        },
    },
    "transacciones": {
        "bsonType": "object",
        "required": [
            "codigo_compra", "usuario_id", "funcion_id", "pelicula_id",
            "asientos", "cantidad", "precio_unitario", "total", "estado", "fecha",
        ],
        "properties": {
            "codigo_compra": {"bsonType": "string", "minLength": 1},
            "usuario_id": {"bsonType": "objectId"},
            "funcion_id": {"bsonType": "objectId"},
            "pelicula_id": {"bsonType": "objectId"},
            "asientos": {"bsonType": "array", "minItems": 1, "items": {"bsonType": "string"}},
            "cantidad": {"bsonType": _ENTERO, "minimum": 1},
            "precio_unitario": {"bsonType": ["int", "long", "double", "decimal"], "minimum": 0},
            "total": {"bsonType": ["int", "long", "double", "decimal"], "minimum": 0},
            "estado": {"enum": ["pagada", "fallida", "cancelada"]},
            "fecha": {"bsonType": "date"},
        },
    },
}

# (claves, opciones) por colección
INDICES = {
    "usuarios": [([("correo", ASCENDING)], {"unique": True})],
    "peliculas": [
        ([("titulo", ASCENDING)], {}),
        ([("titulo", TEXT), ("genero", TEXT)], {"default_language": "spanish"}),
    ],
    "funciones": [
        ([("pelicula_id", ASCENDING), ("fecha_hora", ASCENDING)], {}),
        ([("sala", ASCENDING), ("fecha_hora", ASCENDING)], {}),
    ],
    "transacciones": [
        ([("codigo_compra", ASCENDING)], {"unique": True}),
        ([("usuario_id", ASCENDING), ("fecha", DESCENDING)], {}),
        ([("funcion_id", ASCENDING)], {}),
    ],
}


def inicializar_base_datos() -> dict:
    """Crea o actualiza colecciones (validación estricta) e índices.

    Se puede ejecutar todas las veces que se quiera: no borra datos.
    """
    try:
        db = get_db()
        existentes = set(db.list_collection_names())
        resumen = {"colecciones": {}, "indices": 0}

        for nombre, esquema in VALIDADORES.items():
            validador = {"$jsonSchema": esquema}
            if nombre in existentes:
                try:
                    db.command(
                        "collMod", nombre, validator=validador,
                        validationLevel="strict", validationAction="error",
                    )
                    resumen["colecciones"][nombre] = "actualizada"
                except OperationFailure as exc:
                    if exc.code != 8000:
                        raise
                    logger.warning(
                        "No se pudieron actualizar los validadores de '%s': "
                        "el usuario actual no tiene permiso collMod.",
                        nombre,
                    )
                    resumen["colecciones"][nombre] = "existente"
            else:
                db.create_collection(
                    nombre, validator=validador,
                    validationLevel="strict", validationAction="error",
                )
                resumen["colecciones"][nombre] = "creada"

        for nombre, lista in INDICES.items():
            for claves, opciones in lista:
                try:
                    db[nombre].create_index(claves, **opciones)
                    resumen["indices"] += 1
                except OperationFailure as exc:
                    # 85/86: ya existe un índice equivalente con otro nombre.
                    if exc.code not in (85, 86):
                        raise
        return resumen
    except DatabaseError:
        raise
    except PyMongoError as exc:
        raise DatabaseError(
            f"No se pudo inicializar la base de datos: {exc}. Si el error "
            "habla de permisos, el usuario de Atlas necesita el rol "
            "'Atlas admin' (o readWrite + dbAdmin)."
        ) from exc
