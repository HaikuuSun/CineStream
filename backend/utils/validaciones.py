"""Validaciones reutilizables del sistema de cine.

Todas las funciones lanzan ``ValidacionError`` (subclase de ``ValueError``),
de modo que dentro de un validador de Pydantic se convierten automáticamente
en un error 422 con mensaje claro, y fuera de Pydantic pueden capturarse
de forma explícita.
"""

import math
import re
import secrets
from datetime import date, datetime, timezone
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId

# Reglas de negocio centralizadas (un solo lugar para cambiarlas)
MAX_ASIENTOS_POR_COMPRA = 10
MAX_FILAS_SALA = 26  # letras A-Z
MAX_ASIENTOS_POR_FILA = 30
MAX_ASIENTOS_FUNCION = MAX_FILAS_SALA * MAX_ASIENTOS_POR_FILA
PASSWORD_MIN = 8
PASSWORD_MAX_BYTES = 72  # límite real de bcrypt

_RE_CORREO = re.compile(r"^[a-z0-9._%+\-]+@[a-z0-9\-]+(\.[a-z0-9\-]+)*\.[a-z]{2,}$")
_RE_NOMBRE = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ'.\- ]+$")
_RE_CLASIFICACION = re.compile(r"^[A-Z0-9+\- ]{1,10}$")
_RE_ASIENTO = re.compile(r"^[A-Z][1-9][0-9]?$")


class ValidacionError(ValueError):
    """Error de validación de datos de entrada."""


def _texto(valor: Any, campo: str) -> str:
    if not isinstance(valor, str):
        raise ValidacionError(f"{campo} debe ser texto.")
    return valor


def validar_texto(valor: Any, campo: str, minimo: int, maximo: int) -> str:
    """Texto sin espacios sobrantes y con longitud entre minimo y maximo."""
    texto = " ".join(_texto(valor, campo).split())
    if not minimo <= len(texto) <= maximo:
        raise ValidacionError(
            f"{campo} debe tener entre {minimo} y {maximo} caracteres."
        )
    return texto


# ---------------------------------------------------------------- usuarios
def normalizar_correo(correo: Any) -> str:
    """Devuelve el correo en minúsculas (así se guarda y se busca)."""
    correo = _texto(correo, "El correo").strip().lower()
    if len(correo) > 254 or not _RE_CORREO.match(correo):
        raise ValidacionError("El correo no tiene un formato válido.")
    return correo


def validar_nombre_completo(nombre: Any) -> str:
    nombre = validar_texto(nombre, "El nombre completo", 3, 100)
    if not _RE_NOMBRE.match(nombre):
        raise ValidacionError("El nombre completo solo admite letras y espacios.")
    if len(nombre.split()) < 2:
        raise ValidacionError("Ingresa nombre y apellido.")
    return nombre


def validar_password(password: Any) -> str:
    """Mínimo 8 caracteres, al menos una letra y un número.

    Máximo 72 bytes UTF-8: bcrypt ignora (o rechaza, según la versión) lo
    que exceda ese límite, por eso se valida antes de hashear.
    """
    password = _texto(password, "La contraseña")
    if len(password) < PASSWORD_MIN:
        raise ValidacionError(
            f"La contraseña debe tener al menos {PASSWORD_MIN} caracteres."
        )
    if len(password.encode("utf-8")) > PASSWORD_MAX_BYTES:
        raise ValidacionError(
            f"La contraseña no puede superar {PASSWORD_MAX_BYTES} bytes."
        )
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise ValidacionError("La contraseña debe incluir letras y números.")
    return password


def normalizar_generos(generos: Any) -> list[str]:
    """Limpia la lista de géneros: sin duplicados (sin distinguir mayúsculas)."""
    if not isinstance(generos, (list, tuple)):
        raise ValidacionError("Los géneros deben enviarse como lista.")
    if len(generos) > 10:
        raise ValidacionError("Máximo 10 géneros preferidos.")
    resultado: list[str] = []
    vistos: set[str] = set()
    for g in generos:
        g = validar_texto(g, "Cada género", 2, 30)
        g = g[0].upper() + g[1:].lower()
        if g.lower() not in vistos:
            vistos.add(g.lower())
            resultado.append(g)
    return resultado


# --------------------------------------------------------------- películas
def validar_clasificacion(valor: Any) -> str:
    valor = validar_texto(valor, "La clasificación", 1, 10).upper()
    if not _RE_CLASIFICACION.match(valor):
        raise ValidacionError("La clasificación contiene caracteres no válidos.")
    return valor


# ------------------------------------------------------------------ dinero
def validar_precio(valor: Any) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValidacionError("El precio debe ser numérico.")
    if math.isnan(valor) or math.isinf(valor):
        raise ValidacionError("El precio no es válido.")
    if valor < 0 or valor > 1_000_000:
        raise ValidacionError("El precio debe estar entre 0 y 1.000.000.")
    return round(float(valor), 2)


# ------------------------------------------------------------------ fechas
def a_datetime_utc(valor: Any) -> datetime:
    """Convierte date/datetime a datetime sin zona, expresado en UTC.

    MongoDB guarda fechas en UTC; con datetime sin zona PyMongo asume UTC.
    Un ``date`` (sin hora) se guarda a medianoche.
    """
    if isinstance(valor, datetime):
        if valor.tzinfo is not None:
            valor = valor.astimezone(timezone.utc).replace(tzinfo=None)
        return valor
    if isinstance(valor, date):
        return datetime(valor.year, valor.month, valor.day)
    raise ValidacionError("La fecha no es válida.")


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def validar_fecha_futura(valor: Any, campo: str = "La fecha y hora") -> datetime:
    valor = a_datetime_utc(valor)
    if valor <= ahora_utc():
        raise ValidacionError(f"{campo} debe ser posterior al momento actual.")
    return valor


# --------------------------------------------------------------- ObjectId
def convertir_a_objectid(valor: Any, campo: str = "El identificador") -> ObjectId:
    if isinstance(valor, ObjectId):
        return valor
    if not isinstance(valor, str):
        raise ValidacionError(f"{campo} no es válido.")
    try:
        return ObjectId(valor.strip())
    except (InvalidId, TypeError):
        raise ValidacionError(f"{campo} no es un identificador válido.") from None


def validar_objectid_str(valor: Any, campo: str = "El identificador") -> str:
    """Valida y devuelve el id como string (el formato que viaja por la API)."""
    return str(convertir_a_objectid(valor, campo))


# ---------------------------------------------------------------- asientos
def validar_etiqueta_asiento(etiqueta: Any) -> str:
    etiqueta = _texto(etiqueta, "El asiento").strip().upper()
    if not _RE_ASIENTO.match(etiqueta):
        raise ValidacionError(f"Asiento '{etiqueta}' no válido (ejemplo: A1, C12).")
    return etiqueta


def validar_lista_asientos(asientos: Any) -> list[str]:
    if not isinstance(asientos, (list, tuple)) or not asientos:
        raise ValidacionError("Debes seleccionar al menos un asiento.")
    if len(asientos) > MAX_ASIENTOS_POR_COMPRA:
        raise ValidacionError(
            f"Máximo {MAX_ASIENTOS_POR_COMPRA} asientos por compra."
        )
    limpios = [validar_etiqueta_asiento(a) for a in asientos]
    if len(set(limpios)) != len(limpios):
        raise ValidacionError("Hay asientos repetidos en la selección.")
    return limpios


def validar_distribucion_sala(total_asientos: int, asientos_por_fila: int) -> None:
    if math.ceil(total_asientos / asientos_por_fila) > MAX_FILAS_SALA:
        raise ValidacionError(
            f"Con {asientos_por_fila} asientos por fila se superan las "
            f"{MAX_FILAS_SALA} filas permitidas (A-Z)."
        )


# ----------------------------------------------------------- transacciones
def generar_codigo_compra() -> str:
    """Código legible, p. ej. CIN-20261203-9F3A1C.

    La unicidad real la garantiza el índice único de MongoDB; si alguna vez
    hubiera colisión, la Etapa 6 reintenta con un código nuevo.
    """
    return f"CIN-{ahora_utc():%Y%m%d}-{secrets.token_hex(3).upper()}"
