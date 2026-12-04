"""Esquemas de función (colección ``funciones``) y mapa de asientos."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from models.base import EstadoAsiento, EstadoFuncion
from utils.validaciones import (
    MAX_ASIENTOS_FUNCION,
    MAX_ASIENTOS_POR_FILA,
    a_datetime_utc,
    convertir_a_objectid,
    validar_distribucion_sala,
    validar_fecha_futura,
    validar_objectid_str,
    validar_precio,
    validar_texto,
)


def generar_asientos(total_asientos: int, asientos_por_fila: int = 10) -> dict:
    """Mapa inicial de asientos, todos ``disponible``.

    Ejemplo (25 asientos, 10 por fila): A1..A10, B1..B10, C1..C5.
    Las claves son etiquetas fila+número, que el servicio de inventario
    (Etapa 5) usará para actualizar cada asiento de forma atómica:
    ``{"asientos.A1.estado": "disponible"}``.
    """
    validar_distribucion_sala(total_asientos, asientos_por_fila)
    asientos = {}
    for indice in range(total_asientos):
        fila = chr(ord("A") + indice // asientos_por_fila)
        numero = indice % asientos_por_fila + 1
        asientos[f"{fila}{numero}"] = {"estado": EstadoAsiento.DISPONIBLE.value}
    return asientos


def resumen_asientos(asientos: dict) -> dict:
    """Conteo por estado, para mostrar disponibilidad en listados."""
    resumen = {e.value: 0 for e in EstadoAsiento}
    for asiento in asientos.values():
        resumen[asiento["estado"]] += 1
    return resumen


class FuncionCrear(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    pelicula_id: str
    sala: str
    fecha_hora: datetime
    precio: float
    total_asientos: int = Field(default=60, ge=1, le=MAX_ASIENTOS_FUNCION)
    # Solo define cómo se dibuja la sala al generar los asientos;
    # no se guarda en el documento.
    asientos_por_fila: int = Field(default=10, ge=1, le=MAX_ASIENTOS_POR_FILA)

    @field_validator("pelicula_id")
    @classmethod
    def _pelicula(cls, v):
        return validar_objectid_str(v, "El id de la película")

    @field_validator("sala")
    @classmethod
    def _sala(cls, v):
        return validar_texto(v, "La sala", 1, 30)

    @field_validator("fecha_hora")
    @classmethod
    def _fecha(cls, v):
        return validar_fecha_futura(v, "La fecha y hora de la función")

    @field_validator("precio")
    @classmethod
    def _precio(cls, v):
        return validar_precio(v)

    @model_validator(mode="after")
    def _distribucion(self):
        validar_distribucion_sala(self.total_asientos, self.asientos_por_fila)
        return self


class FuncionActualizar(BaseModel):
    """Campos editables. ``total_asientos`` NO es editable: cambiarlo con
    ventas hechas rompería el inventario. La cancelación tendrá su propio
    endpoint (Etapa 4) porque además debe tratar las compras existentes."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sala: str | None = None
    fecha_hora: datetime | None = None
    precio: float | None = None

    @field_validator("sala")
    @classmethod
    def _sala(cls, v):
        return validar_texto(v, "La sala", 1, 30)

    @field_validator("fecha_hora")
    @classmethod
    def _fecha(cls, v):
        return validar_fecha_futura(v, "La fecha y hora de la función")

    @field_validator("precio")
    @classmethod
    def _precio(cls, v):
        return validar_precio(v)

    @model_validator(mode="after")
    def _sin_nulos_y_no_vacio(self):
        enviados = self.model_fields_set
        if not enviados:
            raise ValueError("Envía al menos un campo para actualizar.")
        for campo in enviados:
            if getattr(self, campo) is None:
                raise ValueError(f"El campo '{campo}' no puede ser nulo.")
        return self

    def campos_a_actualizar(self) -> dict:
        campos = self.model_dump(exclude_unset=True)
        if "fecha_hora" in campos:
            campos["fecha_hora"] = a_datetime_utc(campos["fecha_hora"])
        return campos


class FuncionRespuesta(BaseModel):
    id: str
    pelicula_id: str
    sala: str
    fecha_hora: datetime
    precio: float
    total_asientos: int
    estado: EstadoFuncion
    asientos: dict[str, dict[str, str]]


def documento_funcion(datos: FuncionCrear) -> dict:
    """Documento listo para ``insert_one`` en ``funciones``.

    Los asientos se generan aquí, así que toda función nace con su
    inventario completo y consistente con ``total_asientos``.
    """
    return {
        "pelicula_id": convertir_a_objectid(datos.pelicula_id),
        "sala": datos.sala,
        "fecha_hora": a_datetime_utc(datos.fecha_hora),
        "precio": datos.precio,
        "total_asientos": datos.total_asientos,
        "estado": EstadoFuncion.ACTIVA.value,
        "asientos": generar_asientos(datos.total_asientos, datos.asientos_por_fila),
    }
