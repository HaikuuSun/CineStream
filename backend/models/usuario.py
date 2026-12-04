"""Esquemas de usuario (colección ``usuarios``)."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from models.base import Rol
from utils.validaciones import (
    ahora_utc,
    normalizar_correo,
    normalizar_generos,
    validar_nombre_completo,
    validar_password,
)


class _UsuarioBase(BaseModel):
    # extra="forbid": un campo desconocido (p. ej. "rol" en el registro
    # público) devuelve 422 en lugar de ignorarse en silencio.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, use_enum_values=True)


# ------------------------------------------------------------- entrada
class UsuarioRegistro(_UsuarioBase):
    """Registro público. No admite ``rol``: todo registro público es cliente."""

    nombre_completo: str
    correo: str
    password: str
    generos_preferidos: list[str] = Field(default_factory=list)

    @field_validator("nombre_completo")
    @classmethod
    def _nombre(cls, v):
        return validar_nombre_completo(v)

    @field_validator("correo")
    @classmethod
    def _correo(cls, v):
        return normalizar_correo(v)

    @field_validator("password")
    @classmethod
    def _password(cls, v):
        return validar_password(v)

    @field_validator("generos_preferidos")
    @classmethod
    def _generos(cls, v):
        return normalizar_generos(v)


class UsuarioAdminCrear(UsuarioRegistro):
    """Creación desde el panel admin: sí permite elegir rol y estado."""

    rol: Rol = Rol.CLIENTE
    activo: bool = True


class LoginRequest(_UsuarioBase):
    correo: str
    password: str

    @field_validator("correo")
    @classmethod
    def _correo(cls, v):
        return normalizar_correo(v)

    @field_validator("password")
    @classmethod
    def _password(cls, v):
        # En login solo se exige que no esté vacía; la política de fortaleza
        # se aplica al crear o cambiar la contraseña, no al iniciar sesión.
        if not v:
            raise ValueError("La contraseña es obligatoria.")
        return v


class UsuarioActualizar(_UsuarioBase):
    """Lo que un usuario puede cambiar de sí mismo."""

    nombre_completo: str | None = None
    password: str | None = None
    generos_preferidos: list[str] | None = None

    @field_validator("nombre_completo")
    @classmethod
    def _nombre(cls, v):
        return validar_nombre_completo(v)

    @field_validator("password")
    @classmethod
    def _password(cls, v):
        return validar_password(v)

    @field_validator("generos_preferidos")
    @classmethod
    def _generos(cls, v):
        return normalizar_generos(v)

    @model_validator(mode="after")
    def _al_menos_un_campo(self):
        if not self.model_fields_set:
            raise ValueError("Envía al menos un campo para actualizar.")
        return self

    def campos_a_actualizar(self) -> dict:
        """Campos para ``$set``. La contraseña se excluye: el servicio de
        autenticación la hashea con bcrypt y agrega ``password_hash``."""
        return self.model_dump(exclude_unset=True, exclude={"password"})


class UsuarioActualizarAdmin(UsuarioActualizar):
    """Lo que un admin puede cambiar de cualquier usuario."""

    correo: str | None = None
    rol: Rol | None = None
    activo: bool | None = None

    @field_validator("correo")
    @classmethod
    def _correo(cls, v):
        return normalizar_correo(v)

    @field_validator("rol", "activo")
    @classmethod
    def _no_nulo(cls, v):
        if v is None:
            raise ValueError("El valor no puede ser nulo.")
        return v


# ------------------------------------------------------------- salida
class UsuarioRespuesta(BaseModel):
    """Usuario tal como se devuelve por la API (sin password_hash)."""

    id: str
    nombre_completo: str
    correo: str
    rol: Rol
    generos_preferidos: list[str]
    activo: bool
    fecha_registro: datetime


# ------------------------------------------------- conversión a BSON
def documento_usuario(
    datos: UsuarioRegistro,
    password_hash: str,
    rol: str = Rol.CLIENTE.value,
    activo: bool = True,
) -> dict:
    """Documento listo para ``insert_one`` en ``usuarios``.

    Recibe el hash ya calculado: el modelo nunca maneja la contraseña
    en claro más allá de validarla.
    """
    return {
        "nombre_completo": datos.nombre_completo,
        "correo": datos.correo,
        "password_hash": password_hash,
        "rol": rol,
        "generos_preferidos": list(datos.generos_preferidos),
        "activo": activo,
        "fecha_registro": ahora_utc(),
    }
