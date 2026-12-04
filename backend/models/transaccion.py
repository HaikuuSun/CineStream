"""Esquemas de compra y transacción (colección ``transacciones``)."""

from datetime import datetime

from bson import ObjectId
from pydantic import BaseModel, ConfigDict, field_validator

from models.base import EstadoTransaccion
from utils.validaciones import (
    ahora_utc,
    generar_codigo_compra,
    validar_lista_asientos,
    validar_objectid_str,
    validar_precio,
)


class CompraRequest(BaseModel):
    """Lo único que envía el cliente al comprar.

    El usuario sale del token JWT y el precio se lee de la función en la
    base de datos: el cliente NUNCA decide quién compra ni cuánto paga.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    funcion_id: str
    asientos: list[str]

    @field_validator("funcion_id")
    @classmethod
    def _funcion(cls, v):
        return validar_objectid_str(v, "El id de la función")

    @field_validator("asientos")
    @classmethod
    def _asientos(cls, v):
        return validar_lista_asientos(v)


class TransaccionRespuesta(BaseModel):
    id: str
    codigo_compra: str
    usuario_id: str
    funcion_id: str
    pelicula_id: str
    asientos: list[str]
    cantidad: int
    precio_unitario: float
    total: float
    estado: EstadoTransaccion
    fecha: datetime


def documento_transaccion(
    usuario_id: ObjectId,
    funcion_id: ObjectId,
    pelicula_id: ObjectId,
    asientos: list[str],
    precio_unitario: float,
    estado: str = EstadoTransaccion.PAGADA.value,
    codigo_compra: str | None = None,
) -> dict:
    """Documento listo para ``insert_one`` en ``transacciones``.

    ``cantidad`` y ``total`` se calculan aquí a partir de los asientos y el
    precio, para que nunca queden inconsistentes entre sí.
    """
    asientos = validar_lista_asientos(asientos)
    precio_unitario = validar_precio(precio_unitario)
    return {
        "codigo_compra": codigo_compra or generar_codigo_compra(),
        "usuario_id": usuario_id,
        "funcion_id": funcion_id,
        "pelicula_id": pelicula_id,
        "asientos": asientos,
        "cantidad": len(asientos),
        "precio_unitario": precio_unitario,
        "total": round(precio_unitario * len(asientos), 2),
        "estado": estado,
        "fecha": ahora_utc(),
    }
