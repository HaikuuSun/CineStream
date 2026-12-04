from datetime import datetime

from config.database import get_db

db = get_db()
coleccion = db["peliculas"]


def ingresar_pelicula():

    titulo = input("ingrese el titulo: ").strip()
    genero = input("ingrese el genero: ").strip()
    duracion_min = int(input("ingrese la duracion en minutos: "))
    clasificacion = input("ingrese la clasificacion (ej: PG-13): ").strip()
    descripcion = input("ingrese la descripcion: ").strip()
    fecha_estreno = datetime.strptime(
        input("ingrese la fecha de estreno (AAAA-MM-DD): "), "%Y-%m-%d"
    )

    documento = {
        "titulo": titulo,
        "genero": genero,
        "duracion_min": duracion_min,
        "clasificacion": clasificacion,
        "descripcion": descripcion,
        "fecha_estreno": fecha_estreno,
        "disponible": True,
    }
    resultado = coleccion.insert_one(documento)
    print("datos guardados. id:", resultado.inserted_id)


if __name__ == "__main__":
    ingresar_pelicula()
