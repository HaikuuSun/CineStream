"""Tipos comunes: enumeraciones y conversión de documentos BSON a JSON."""

from datetime import date, datetime
from enum import Enum
from typing import Any

from bson import ObjectId


class Rol(str, Enum):
    ADMIN = "admin"
    CLIENTE = "cliente"


class EstadoAsiento(str, Enum):
    DISPONIBLE = "disponible"
    RESERVADO = "reservado"
    OCUPADO = "ocupado"


class EstadoFuncion(str, Enum):
    ACTIVA = "activa"
    CANCELADA = "cancelada"


class EstadoTransaccion(str, Enum):
    PAGADA = "pagada"
    FALLIDA = "fallida"
    CANCELADA = "cancelada"


def bson_a_json(valor: Any) -> Any:
    """Convierte recursivamente un documento de MongoDB a algo serializable.

    - ``_id`` se renombra a ``id``; cualquier ObjectId pasa a ``str``.
    - ``datetime``/``date`` pasan a ISO 8601 (los datetime de Mongo son UTC,
      por eso se marcan con ``Z``).
    - ``password_hash`` se elimina SIEMPRE: nunca debe salir por la API.
    """
    if isinstance(valor, dict):
        resultado = {}
        for clave, contenido in valor.items():
            if clave == "password_hash":
                continue
            resultado["id" if clave == "_id" else clave] = bson_a_json(contenido)
        return resultado
    if isinstance(valor, (list, tuple)):
        return [bson_a_json(v) for v in valor]
    if isinstance(valor, ObjectId):
        return str(valor)
    if isinstance(valor, datetime):
        return valor.isoformat() + ("Z" if valor.tzinfo is None else "")
    if isinstance(valor, date):
        return valor.isoformat()
    return valor
