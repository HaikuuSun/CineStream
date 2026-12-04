"""Esquemas de película (colección ``peliculas``)."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from utils.validaciones import a_datetime_utc, validar_clasificacion, validar_texto


class _PeliculaBase(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class PeliculaCrear(_PeliculaBase):
    titulo: str
    genero: str
    duracion_min: int = Field(ge=1, le=600)
    clasificacion: str
    descripcion: str
    fecha_estreno: date
    disponible: bool = True

    @field_validator("titulo")
    @classmethod
    def _titulo(cls, v):
        return validar_texto(v, "El título", 1, 150)

    @field_validator("genero")
    @classmethod
    def _genero(cls, v):
        v = validar_texto(v, "El género", 2, 30)
        return v[0].upper() + v[1:].lower()

    @field_validator("clasificacion")
    @classmethod
    def _clasificacion(cls, v):
        return validar_clasificacion(v)

    @field_validator("descripcion")
    @classmethod
    def _descripcion(cls, v):
        return validar_texto(v, "La descripción", 1, 2000)


class PeliculaActualizar(_PeliculaBase):
    """Actualización parcial: solo se modifican los campos enviados."""

    titulo: str | None = None
    genero: str | None = None
    duracion_min: int | None = Field(default=None, ge=1, le=600)
    clasificacion: str | None = None
    descripcion: str | None = None
    fecha_estreno: date | None = None
    disponible: bool | None = None

    @field_validator("titulo")
    @classmethod
    def _titulo(cls, v):
        return validar_texto(v, "El título", 1, 150)

    @field_validator("genero")
    @classmethod
    def _genero(cls, v):
        v = validar_texto(v, "El género", 2, 30)
        return v[0].upper() + v[1:].lower()

    @field_validator("clasificacion")
    @classmethod
    def _clasificacion(cls, v):
        return validar_clasificacion(v)

    @field_validator("descripcion")
    @classmethod
    def _descripcion(cls, v):
        return validar_texto(v, "La descripción", 1, 2000)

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
        if "fecha_estreno" in campos:
            campos["fecha_estreno"] = a_datetime_utc(campos["fecha_estreno"])
        return campos


class PeliculaRespuesta(BaseModel):
    id: str
    titulo: str
    genero: str
    duracion_min: int
    clasificacion: str
    descripcion: str
    fecha_estreno: datetime
    disponible: bool


def documento_pelicula(datos: PeliculaCrear) -> dict:
    """Documento listo para ``insert_one`` en ``peliculas``.

    BSON no tiene tipo ``date`` (solo datetime), por eso se convierte.
    """
    return {
        "titulo": datos.titulo,
        "genero": datos.genero,
        "duracion_min": datos.duracion_min,
        "clasificacion": datos.clasificacion,
        "descripcion": datos.descripcion,
        "fecha_estreno": a_datetime_utc(datos.fecha_estreno),
        "disponible": datos.disponible,
    }
