from metrics import metrics_middleware, metrics_response, CREATED
from telemetry import setup_telemetry
from database import engine
from datetime import datetime
import os
from typing import Dict, List, Optional
from fastapi import FastAPI, HTTPException, status, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from anyio import from_thread
from middleware import call_catalog, rate_limit_middleware
from ai_service.routes import router as ai_router
from observability import router as observability_router
from lab_controls import router as lab_controls_router
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

from database import get_db, OrderModel, User, OrderStatus, init_db
from auth import (
    Token,
    UserRegister,
    UserResponse,
    LoginRequest,
    get_password_hash,
    verify_password,
    create_access_token,
    get_current_user,
    require_role
)

# Inicializar Rate Limiter (limita por IP remota)
limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="Orders Service",
    description="Servicio de órdenes de coworking con autenticación JWT, RBAC y Rate Limiting",
    version="2.0.0"
)
app.middleware('http')(rate_limit_middleware)
app.middleware('http')(metrics_middleware)
app.get('/metrics', include_in_schema=False)(metrics_response)
setup_telemetry(app, engine)
app.include_router(ai_router)
app.include_router(observability_router)
app.include_router(lab_controls_router)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

CATALOG_SERVICE_URL = os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8001")


# Servir archivos estáticos del portal visual
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

@app.get("/", tags=["UI"], include_in_schema=False)
def serve_ui():
    """Servir la interfaz gráfica de Login y RBAC."""
    index_file = os.path.join(static_dir, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return {"message": "Portal UI no encontrado"}

# ========================
# Pydantic Schemas
# ========================
class OrderCreate(BaseModel):
    space_id: int
    hours: int = Field(ge=1, le=168)


class OrderResponse(BaseModel):
    created_at: datetime | None = None
    id: int
    user_email: str
    space_id: int
    space_name: str
    hours: int
    total_price: float
    status: str

    class Config:
        from_attributes = True


class CatalogSyncPayload(BaseModel):
    source_event: Optional[str] = "SpaceChanged"
    data: dict
    processed_at: Optional[str] = None


# ========================
# Cache local de espacios (alimentada por eventos)
# ========================
SPACES_CACHE: Dict[str, dict] = {
    "1": {"id": 1, "name": "Hot Desk A", "price_per_hour": 15.0, "status": "available"},
    "2": {"id": 2, "name": "Sala de Reuniones B", "price_per_hour": 35.0, "status": "available"}
}


# ========================
# Evento de inicio: crear tablas y usuarios semilla si no existen
# ========================
@app.on_event("startup")
def on_startup():
    init_db()


# ==========================================================
# RUTAS DE AUTENTICACIÓN (LAB 10)
# ==========================================================
@app.post("/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED, tags=["Auth"])
def register(user_data: UserRegister, db: Session = Depends(get_db)):
    """
    Registrar usuario pidiendo únicamente correo y contraseña.
    El rol se infiere automáticamente a partir del correo:
    - Contiene 'superadmin': rol 'superadmin'
    - Contiene 'admin': rol 'admin'
    - Cualquier otro correo: rol 'user'
    """
    clean_email = user_data.email.strip().lower()

    existing_user = db.query(User).filter(User.email == clean_email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El correo electrónico ya está registrado"
        )

    # Deducir rol automáticamente del correo
    if "superadmin" in clean_email:
        assigned_role = "superadmin"
    elif "admin" in clean_email:
        assigned_role = "admin"
    else:
        assigned_role = "user"

    # Username por defecto a partir del correo (antes del @)
    generated_username = clean_email.split("@")[0]

    new_user = User(
        username=generated_username,
        email=clean_email,
        full_name=generated_username.replace(".", " ").title(),
        hashed_password=get_password_hash(user_data.password),
        role=assigned_role
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user


@app.post("/auth/login", response_model=Token, tags=["Auth"])
@limiter.limit("5/minute")
def login(request: Request, login_data: LoginRequest, db: Session = Depends(get_db)):
    """
    Inicio de sesión limpio con JSON (solo pide email y password).
    Protegido con Rate Limiting (máx 5 intentos/minuto).
    """
    clean_email = login_data.email.strip().lower()
    user = db.query(User).filter(
        (User.email == clean_email) | (User.username == clean_email)
    ).first()

    if not user or not user.hashed_password or not verify_password(login_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # El token incluye email y rol
    token_payload = {
        "sub": user.email,
        "email": user.email,
        "role": user.role
    }
    access_token = create_access_token(data=token_payload)

    return {"access_token": access_token, "token_type": "bearer"}


@app.get("/auth/me", response_model=UserResponse, tags=["Auth"])
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    """Obtener el perfil del usuario autenticado."""
    return current_user


# ==========================================================
# RUTAS DE ADMINISTRACIÓN PROTEGIDAS POR ROL (RBAC)
# ==========================================================
@app.get("/admin", tags=["Admin"])
def panel_admin(current_user: User = Depends(require_role("admin"))):
    """Panel accesible solo por usuarios con rol admin o superadmin."""
    return {
        "mensaje": "Acceso autorizado",
        "usuario": current_user.email,
        "rol": current_user.role,
        "nivel": "Administrador"
    }


@app.get("/superadmin", tags=["Admin"])
def panel_superadmin(current_user: User = Depends(require_role("superadmin"))):
    """Panel de máxima seguridad, accesible únicamente por superadmin."""
    return {
        "mensaje": "Acceso concedido a operaciones críticas",
        "usuario": current_user.email,
        "rol": current_user.role,
        "nivel": "Superadministrador"
    }


# ==========================================================
# RUTAS GENERALES Y DE ÓRDENES
# ==========================================================
@app.get("/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "service": "orders-service",
        "database": "PostgreSQL",
        "auth": "JWT + RBAC enabled",
        "cached_spaces": len(SPACES_CACHE)
    }


@app.get("/catalog/spaces/{space_id}", tags=["Catalog"])
async def check_catalog_space(space_id: int, current_user: User = Depends(get_current_user)):
    """Consultar el catálogo a través del mismo circuito que usa el servicio de órdenes."""
    return await call_catalog(f"{CATALOG_SERVICE_URL}/spaces/{space_id}")


@app.get("/orders", response_model=List[OrderResponse], tags=["Orders"])
def get_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Obtener órdenes desde PostgreSQL.
    Si es admin o superadmin, ve todas las órdenes.
    Si es usuario normal (user), solo ve sus propias órdenes.
    """
    if current_user.role in ["admin", "superadmin"]:
        orders = db.query(OrderModel).all()
    else:
        orders = db.query(OrderModel).filter(OrderModel.user_id == current_user.id).all()

    result = []
    for o in orders:
        user = db.query(User).filter(User.id == o.user_id).first()
        result.append(OrderResponse(
            created_at=o.created_at,
            id=o.id,
            user_email=user.email if user else "unknown",
            space_id=o.space_id,
            space_name=o.space_name,
            hours=o.hours,
            total_price=o.total_price,
            status=o.status.value
        ))
    return result


@app.delete("/orders/{order_id}", status_code=204, tags=["Orders"])
def delete_order(order_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    order = db.query(OrderModel).filter(OrderModel.id == order_id).first()
    if order is None:
        raise HTTPException(404, "Orden no encontrada")
    if current_user.role not in ["admin", "superadmin"] and order.user_id != current_user.id:
        raise HTTPException(403, "No tienes permiso para borrar esta orden")
    db.delete(order)
    db.commit()


@app.post("/orders", status_code=status.HTTP_201_CREATED, response_model=OrderResponse, tags=["Orders"])
@limiter.limit("10/minute")
def create_order(
    request: Request,
    order_data: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Crear una orden protegida con JWT y Rate Limiting (máx 10 peticiones/minuto por cliente).
    """
    space_key = str(order_data.space_id)
    space_data = None

    # 1. Estrategia Event-Driven: Buscar primero en la cache local
    if space_key in SPACES_CACHE:
        space_data = SPACES_CACHE[space_key]
        if space_data.get("status") in ["reserved", "maintenance", "unavailable"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El espacio {order_data.space_id} no está disponible actualmente (estado: {space_data.get('status')})"
            )
    else:
        # 2. Consultar el catálogo cuando el espacio no está en caché
        space_data = from_thread.run(
            call_catalog, f"{CATALOG_SERVICE_URL}/spaces/{order_data.space_id}"
        )

    # Validación de campos del contrato
    try:
        unit_price = space_data.get("price_per_hour", space_data.get("hourly_rate"))
        space_name = space_data["name"]
    except KeyError as err:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Incompatibilidad de contrato con catalog-service: falta el campo {err}"
        )

    total_price = unit_price * order_data.hours

    # Crear la orden en PostgreSQL vinculada al usuario autenticado
    db_order = OrderModel(
        user_id=current_user.id,
        space_id=order_data.space_id,
        space_name=space_name,
        hours=order_data.hours,
        total_price=total_price,
        status=OrderStatus.PENDING
    )
    db.add(db_order)
    db.commit()
    db.refresh(db_order)
    CREATED.inc()

    return OrderResponse(
        created_at=db_order.created_at,
        id=db_order.id,
        user_email=current_user.email,
        space_id=db_order.space_id,
        space_name=db_order.space_name,
        hours=db_order.hours,
        total_price=db_order.total_price,
        status=db_order.status.value
    )


# ==========================================================
# Endpoint receptor para la Lambda Consumidora (LAB 7)
# ==========================================================
@app.post("/api/v1/sync-catalog", status_code=status.HTTP_200_OK, tags=["Sync"])
def sync_catalog(payload: CatalogSyncPayload):
    event_data = payload.data
    space_id = str(event_data.get("space_id", ""))
    new_status = event_data.get("status", "available")

    if not space_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Falta el campo 'space_id' en los datos del evento"
        )

    if space_id in SPACES_CACHE:
        SPACES_CACHE[space_id]["status"] = new_status
    else:
        SPACES_CACHE[space_id] = {
            "id": int(space_id) if space_id.isdigit() else space_id,
            "name": event_data.get("name", f"Espacio {space_id}"),
            "price_per_hour": float(event_data.get("price_per_hour", 20.0)),
            "status": new_status
        }

    return {
        "status": "synchronized",
        "space_id": space_id,
        "current_status": new_status
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8002, reload=True)
