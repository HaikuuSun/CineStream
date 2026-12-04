import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from bson import ObjectId

from config.database import get_db

security = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, AttributeError):
        return False


def crear_token(usuario: dict) -> str:
    minutos = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))
    ahora = datetime.now(timezone.utc)
    payload = {
        "sub": str(usuario["_id"]),
        "rol": usuario["rol"],
        "correo": usuario["correo"],
        "iat": ahora,
        "exp": ahora + timedelta(minutes=minutos),
    }
    return jwt.encode(
        payload,
        os.getenv("JWT_SECRET", "").strip(),
        algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
    )


def usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(security),
) -> dict:
    if credenciales is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Inicia sesión.")
    try:
        payload = jwt.decode(
            credenciales.credentials,
            os.getenv("JWT_SECRET", "").strip(),
            algorithms=[os.getenv("JWT_ALGORITHM", "HS256")],
        )
        usuario_id = ObjectId(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="La sesión no es válida o expiró.",
        ) from None

    usuario = get_db()["usuarios"].find_one({"_id": usuario_id})
    if not usuario or not usuario.get("activo", False):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="El usuario no existe o está inactivo.",
        )
    return usuario


def usuario_admin(usuario: dict = Depends(usuario_actual)) -> dict:
    if usuario.get("rol") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requieren permisos de administrador.",
        )
    return usuario
