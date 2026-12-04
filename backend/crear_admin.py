import getpass

import bcrypt

from config.database import get_db
from utils.validaciones import normalizar_correo, validar_nombre_completo, validar_password


def main():
    nombre = validar_nombre_completo(input("Nombre completo del administrador: "))
    correo = normalizar_correo(input("Correo: "))
    password = getpass.getpass("Contraseña: ")
    validar_password(password)

    usuarios = get_db()["usuarios"]
    if usuarios.find_one({"correo": correo}):
        print("Ya existe una cuenta con ese correo.")
        return

    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    resultado = usuarios.insert_one({
        "nombre_completo": nombre,
        "correo": correo,
        "password_hash": password_hash,
        "rol": "admin",
        "generos_preferidos": [],
        "activo": True,
        "fecha_registro": __import__("datetime").datetime.utcnow(),
    })
    print("Administrador creado:", resultado.inserted_id)


if __name__ == "__main__":
    main()
