from datetime import datetime, timedelta, timezone
from typing import Optional
from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy.orm import Session
import os

from database import get_db, User

# ==============================================================================
# 2. Configuración de Seguridad
# ==============================================================================
SECRET_KEY = os.getenv("JWT_SECRET", "change-me-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

# ==============================================================================
# 3. Cifrado de Contraseñas y Esquema HTTPBearer (solo pide el token en Swagger)
# ==============================================================================
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security_bearer = HTTPBearer(auto_error=True)

# Jerarquía de roles (RBAC)
ROLE_HIERARCHY = {
    "user": 1,
    "admin": 2,
    "superadmin": 3
}

# ==============================================================================
# 4. Modelos de Datos (Pydantic)
# ==============================================================================
class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    email: Optional[str] = None
    role: Optional[str] = "user"


class UserInDB(BaseModel):
    id: Optional[int] = None
    email: str
    username: str
    full_name: Optional[str] = None
    role: str = "user"
    hashed_password: str

    class Config:
        from_attributes = True


class UserRegister(BaseModel):
    email: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


class UserResponse(BaseModel):
    id: int
    email: str
    username: str
    full_name: Optional[str] = None
    role: str

    class Config:
        from_attributes = True


# ==============================================================================
# 5 & 6. Funciones de Cifrado y Verificación de Contraseñas
# ==============================================================================
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


# ==============================================================================
# 7. Creación de Token de Acceso JWT
# ==============================================================================
def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


# ==============================================================================
# 8. Identificar al Usuario Autenticado (get_current_user)
# ==============================================================================
async def get_current_user(
    auth_credentials: HTTPAuthorizationCredentials = Depends(security_bearer),
    db: Session = Depends(get_db)
) -> User:
    token = auth_credentials.credentials
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="No se pudieron validar las credenciales o token inválido",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub") or payload.get("email")
        role: str = payload.get("role", "user")
        if email is None:
            raise credentials_exception
        token_data = TokenData(email=email, role=role)
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.email == token_data.email).first()
    if user is None:
        raise credentials_exception
    return user


# ==============================================================================
# 9. Controlar Permisos según el Rol (require_role)
# ==============================================================================
def require_role(required_role: str):
    """
    Retorna una dependencia que comprueba la jerarquía de roles:
    user (1) <= admin (2) <= superadmin (3)
    """
    async def role_checker(current_user: User = Depends(get_current_user)) -> User:
        user_level = ROLE_HIERARCHY.get(current_user.role, 1)
        required_level = ROLE_HIERARCHY.get(required_role, 1)

        if user_level < required_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permisos insuficientes. Se requiere rol '{required_role}' o superior"
            )
        return current_user

    return role_checker
