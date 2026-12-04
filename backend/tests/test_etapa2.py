"""Verificación de la Etapa 2: modelos Pydantic y utilidades de validación.

Uso (desde la carpeta backend/):
    python tests/test_etapa2.py            # solo lógica local, NO toca Atlas
    python tests/test_etapa2.py --atlas    # además prueba los documentos contra
                                           # los validadores $jsonSchema de Atlas
"""

import re
import sys
import traceback
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bson import ObjectId  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from models import (  # noqa: E402
    CompraRequest,
    FuncionActualizar,
    FuncionCrear,
    LoginRequest,
    PeliculaActualizar,
    PeliculaCrear,
    UsuarioActualizar,
    UsuarioActualizarAdmin,
    UsuarioAdminCrear,
    UsuarioRegistro,
    bson_a_json,
    documento_funcion,
    documento_pelicula,
    documento_transaccion,
    documento_usuario,
    generar_asientos,
    resumen_asientos,
)
from utils.validaciones import (  # noqa: E402
    ValidacionError,
    a_datetime_utc,
    ahora_utc,
    convertir_a_objectid,
    generar_codigo_compra,
    normalizar_correo,
    normalizar_generos,
    validar_lista_asientos,
    validar_password,
)


def rechaza(funcion, *args, **kwargs):
    """Devuelve True si la llamada falla por validación."""
    try:
        funcion(*args, **kwargs)
    except (ValidacionError, ValidationError):
        return True
    return False


def futuro(dias=3):
    return (ahora_utc() + timedelta(days=dias)).replace(microsecond=0)


USUARIO_OK = dict(
    nombre_completo="  Ana   María Gómez ",
    correo="  ANA@Correo.COM ",
    password="Clave1234",
    generos_preferidos=["acción", "ACCIÓN", "drama"],
)
PELICULA_OK = dict(
    titulo="Dune", genero="ciencia ficción", duracion_min=155,
    clasificacion="pg-13", descripcion="Épica espacial.", fecha_estreno="2021-10-22",
)
FUNCION_OK = dict(
    pelicula_id=str(ObjectId()), sala="Sala 1", fecha_hora=futuro(),
    precio=12000, total_asientos=25, asientos_por_fila=10,
)


# ------------------------------------------------------------ utilidades
def test_correo():
    assert normalizar_correo("  ANA@Correo.COM ") == "ana@correo.com"
    for malo in ["", "sin-arroba", "a@b", "a@@b.com", "a b@c.com", None, 5]:
        assert rechaza(normalizar_correo, malo), malo


def test_password():
    assert validar_password("Clave1234") == "Clave1234"
    for mala in ["corta1", "sololetrasaaa", "12345678", "a1" * 40, None]:
        assert rechaza(validar_password, mala), mala


def test_generos():
    assert normalizar_generos(["acción", "ACCIÓN", " drama "]) == ["Acción", "Drama"]
    assert rechaza(normalizar_generos, "drama")
    assert rechaza(normalizar_generos, ["x"] * 11)


def test_objectid():
    oid = ObjectId()
    assert convertir_a_objectid(str(oid)) == oid
    assert rechaza(convertir_a_objectid, "no-es-un-id")
    assert rechaza(convertir_a_objectid, 123)


def test_lista_asientos():
    assert validar_lista_asientos(["a1", " b12 "]) == ["A1", "B12"]
    assert rechaza(validar_lista_asientos, [])
    assert rechaza(validar_lista_asientos, ["A1", "a1"])
    assert rechaza(validar_lista_asientos, ["1A"])
    assert rechaza(validar_lista_asientos, ["A0"])
    assert rechaza(validar_lista_asientos, [f"A{i}" for i in range(1, 12)])


def test_fechas_y_codigo():
    aware = datetime.fromisoformat("2026-12-10T19:30:00-05:00")
    assert a_datetime_utc(aware) == datetime(2026, 12, 11, 0, 30)
    assert re.fullmatch(r"CIN-\d{8}-[0-9A-F]{6}", generar_codigo_compra())


# --------------------------------------------------------------- asientos
def test_generar_asientos():
    mapa = generar_asientos(25, 10)
    assert len(mapa) == 25
    assert "A1" in mapa and "A10" in mapa and "C5" in mapa and "C6" not in mapa
    assert all(a == {"estado": "disponible"} for a in mapa.values())
    assert resumen_asientos(mapa) == {"disponible": 25, "reservado": 0, "ocupado": 0}
    assert rechaza(generar_asientos, 300, 10)  # 30 filas > 26


# ---------------------------------------------------------------- usuarios
def test_usuario_registro_y_documento():
    u = UsuarioRegistro(**USUARIO_OK)
    assert u.nombre_completo == "Ana María Gómez"
    assert u.correo == "ana@correo.com"
    assert u.generos_preferidos == ["Acción", "Drama"]
    doc = documento_usuario(u, password_hash="hash-de-prueba")
    assert set(doc) == {
        "nombre_completo", "correo", "password_hash", "rol",
        "generos_preferidos", "activo", "fecha_registro",
    }
    assert doc["rol"] == "cliente" and doc["activo"] is True
    assert isinstance(doc["fecha_registro"], datetime)
    assert "password" not in doc


def test_registro_publico_no_admite_rol():
    assert rechaza(UsuarioRegistro, **USUARIO_OK, rol="admin")
    admin = UsuarioAdminCrear(**USUARIO_OK, rol="admin")
    assert admin.rol == "admin"
    assert rechaza(UsuarioAdminCrear, **USUARIO_OK, rol="superusuario")


def test_login():
    assert LoginRequest(correo=" X@y.com ", password="lo-que-sea").correo == "x@y.com"
    assert rechaza(LoginRequest, correo="x@y.com", password="")


def test_usuario_actualizar():
    assert rechaza(UsuarioActualizar)
    assert rechaza(UsuarioActualizar, rol="admin")  # un usuario no se auto-asciende
    a = UsuarioActualizar(nombre_completo="Luis Pérez", password="Nueva1234")
    assert a.campos_a_actualizar() == {"nombre_completo": "Luis Pérez"}  # sin password
    adm = UsuarioActualizarAdmin(rol="admin", activo=False)
    assert adm.campos_a_actualizar() == {"rol": "admin", "activo": False}
    assert rechaza(UsuarioActualizarAdmin, activo=None)


# --------------------------------------------------------------- películas
def test_pelicula():
    p = PeliculaCrear(**PELICULA_OK)
    assert p.genero == "Ciencia ficción" and p.clasificacion == "PG-13"
    doc = documento_pelicula(p)
    assert set(doc) == {
        "titulo", "genero", "duracion_min", "clasificacion",
        "descripcion", "fecha_estreno", "disponible",
    }
    assert isinstance(doc["fecha_estreno"], datetime)  # BSON no admite date
    assert doc["disponible"] is True
    assert rechaza(PeliculaCrear, **{**PELICULA_OK, "duracion_min": 0})
    assert rechaza(PeliculaCrear, **{**PELICULA_OK, "fecha_estreno": "31-02-2021"})
    assert rechaza(PeliculaCrear, **{**PELICULA_OK, "titulo": "   "})


def test_pelicula_actualizar():
    assert rechaza(PeliculaActualizar)
    assert rechaza(PeliculaActualizar, titulo=None)
    campos = PeliculaActualizar(fecha_estreno="2022-01-05", disponible=False).campos_a_actualizar()
    assert campos == {"fecha_estreno": datetime(2022, 1, 5), "disponible": False}


# ---------------------------------------------------------------- funciones
def test_funcion():
    f = FuncionCrear(**FUNCION_OK)
    doc = documento_funcion(f)
    assert set(doc) == {
        "pelicula_id", "sala", "fecha_hora", "precio",
        "total_asientos", "estado", "asientos",
    }
    assert isinstance(doc["pelicula_id"], ObjectId)
    assert doc["estado"] == "activa"
    assert len(doc["asientos"]) == doc["total_asientos"] == 25
    assert "asientos_por_fila" not in doc
    assert rechaza(FuncionCrear, **{**FUNCION_OK, "fecha_hora": datetime(2020, 1, 1)})
    assert rechaza(FuncionCrear, **{**FUNCION_OK, "precio": -1})
    assert rechaza(FuncionCrear, **{**FUNCION_OK, "pelicula_id": "abc"})
    assert rechaza(FuncionCrear, **{**FUNCION_OK, "total_asientos": 0})
    assert rechaza(FuncionCrear, **{**FUNCION_OK, "total_asientos": 300, "asientos_por_fila": 10})
    # 99 asientos en filas de 10 es una sala válida (última fila parcial)
    grande = documento_funcion(FuncionCrear(**{**FUNCION_OK, "total_asientos": 99}))
    assert len(grande["asientos"]) == 99 and "J9" in grande["asientos"]


def test_funcion_actualizar():
    assert rechaza(FuncionActualizar)
    assert rechaza(FuncionActualizar, total_asientos=100)  # no editable
    assert rechaza(FuncionActualizar, estado="cancelada")  # tiene endpoint propio
    assert FuncionActualizar(precio=15000).campos_a_actualizar() == {"precio": 15000.0}


# ------------------------------------------------------------ transacciones
def test_compra_y_transaccion():
    c = CompraRequest(funcion_id=str(ObjectId()), asientos=["a1", "a2"])
    assert c.asientos == ["A1", "A2"]
    assert rechaza(CompraRequest, funcion_id="x", asientos=["A1"])
    assert rechaza(CompraRequest, funcion_id=str(ObjectId()), asientos=[])
    assert rechaza(CompraRequest, funcion_id=str(ObjectId()), asientos=["A1"], total=1)
    doc = documento_transaccion(ObjectId(), ObjectId(), ObjectId(), ["A1", "A2", "A3"], 12500.5)
    assert set(doc) == {
        "codigo_compra", "usuario_id", "funcion_id", "pelicula_id", "asientos",
        "cantidad", "precio_unitario", "total", "estado", "fecha",
    }
    assert doc["cantidad"] == 3 and doc["total"] == 37501.5 and doc["estado"] == "pagada"


# ------------------------------------------------------------------- BSON
def test_bson_a_json():
    oid = ObjectId()
    salida = bson_a_json({
        "_id": oid, "password_hash": "secreto", "pelicula_id": ObjectId(),
        "fecha": datetime(2026, 12, 3, 10, 0), "asientos": [{"x": ObjectId()}],
    })
    assert salida["id"] == str(oid) and "_id" not in salida
    assert "password_hash" not in salida
    assert salida["fecha"] == "2026-12-03T10:00:00Z"
    assert isinstance(salida["pelicula_id"], str)


# ------------------------------------------------- opcional: contra Atlas
def prueba_atlas():
    """Inserta un documento de cada tipo, comprueba que el validador
    $jsonSchema de Atlas lo acepta y lo elimina al terminar."""
    from config.database import get_db

    db = get_db()
    insertados = []
    try:
        docs = {
            "usuarios": documento_usuario(
                UsuarioRegistro(**{**USUARIO_OK, "correo": "prueba.etapa2@example.com"}),
                password_hash="$2b$12$" + "x" * 53,
            ),
            "peliculas": documento_pelicula(PeliculaCrear(**{**PELICULA_OK, "titulo": "PRUEBA_ETAPA2"})),
            "funciones": documento_funcion(FuncionCrear(**FUNCION_OK)),
            "transacciones": documento_transaccion(
                ObjectId(), ObjectId(), ObjectId(), ["A1", "A2"], 12000
            ),
        }
        for coleccion, doc in docs.items():
            r = db[coleccion].insert_one(doc)  # falla si el validador la rechaza
            insertados.append((coleccion, r.inserted_id))
            print(f"    · {coleccion}: aceptado por el validador de Atlas")
    finally:
        for coleccion, _id in insertados:
            db[coleccion].delete_one({"_id": _id})


def main():
    pruebas = [(n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)]
    if "--atlas" in sys.argv:
        pruebas.append(("prueba_documentos_contra_atlas", prueba_atlas))
    fallidas = 0
    for nombre, funcion in pruebas:
        try:
            funcion()
            print(f"  OK   {nombre}")
        except Exception:
            fallidas += 1
            print(f"  FALLÓ {nombre}")
            traceback.print_exc()
    print(f"\n{len(pruebas) - fallidas}/{len(pruebas)} pruebas correctas")
    sys.exit(1 if fallidas else 0)


if __name__ == "__main__":
    print("Etapa 2 — modelos y validaciones")
    main()
