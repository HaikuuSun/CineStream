import json
import sys
import uuid
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config.database import get_db


BASE = "http://127.0.0.1:8000"


def request(method, path, data=None, token=None):
    headers = {}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = json.dumps(data).encode() if data is not None else None
    respuesta = urllib.request.urlopen(
        urllib.request.Request(
            BASE + path,
            data=body,
            headers=headers,
            method=method,
        )
    )
    contenido = respuesta.read()
    return respuesta.status, (json.loads(contenido) if contenido else None)


def request_recibo(compra_id, token):
    respuesta = urllib.request.urlopen(
        urllib.request.Request(
            BASE + f"/api/compras/{compra_id}/recibo",
            headers={"Authorization": f"Bearer {token}"},
        )
    )
    return respuesta.status, respuesta.read()


def main():
    db = get_db()
    correo = f"flujo-{uuid.uuid4().hex}@example.com"
    estado, registro = request("POST", "/api/usuarios/registro", {
        "nombre_completo": "Usuario Flujo Completo",
        "correo": correo,
        "password": "Prueba123",
        "generos_preferidos": ["Acción"],
    })
    assert estado == 201

    db["usuarios"].update_one({"correo": correo}, {"$set": {"rol": "admin"}})
    estado, login = request("POST", "/api/usuarios/login", {
        "correo": correo,
        "password": "Prueba123",
    })
    assert estado == 200
    token = login["token"]

    pelicula = db["peliculas"].find_one({"titulo": "Dune: Parte Dos"})
    estado, funcion = request("POST", "/api/funciones", {
        "pelicula_id": str(pelicula["_id"]),
        "sala": "Sala Flujo",
        "fecha_hora": "2027-01-15T20:00:00",
        "precio": 12000,
        "total_asientos": 20,
        "asientos_por_fila": 10,
    }, token)
    assert estado == 201

    estado, compra = request("POST", "/api/compras", {
        "funcion_id": funcion["id"],
        "asientos": ["A1", "A2"],
    }, token)
    assert estado == 201
    assert compra["total"] == 24000

    estado, contenido = request_recibo(compra["id"], token)
    assert estado == 200
    assert contenido.startswith(b"%PDF")

    db["transacciones"].delete_one({"_id": __import__("bson").ObjectId(compra["id"])})
    db["funciones"].delete_one({"_id": __import__("bson").ObjectId(funcion["id"])})
    db["usuarios"].delete_one({"correo": correo})
    print("flujo completo OK: registro, login, función, compra y precio")


if __name__ == "__main__":
    main()
