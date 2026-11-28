import os
import enum
from datetime import datetime, timezone
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Enum as SQLEnum, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship

# Configuración de la URL de conexión de PostgreSQL (local Docker o AWS RDS)
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://coworking_user:coworking_pass@postgres-db:5432/orders_db"
)

# Configuración del motor (Engine) con Pool de Conexiones y Reintentos
engine_kwargs = {
    "pool_recycle": 1800,
    "pool_pre_ping": True
}
if "sqlite" not in DATABASE_URL:
    engine_kwargs.update({
        "pool_size": 10,
        "max_overflow": 20,
        "pool_timeout": 30
    })

engine = create_engine(DATABASE_URL, **engine_kwargs)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# Enums para los estados de las órdenes
class OrderStatus(enum.Enum):
    PENDING = "PENDING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


# Modelo de Usuario en PostgreSQL con soporte para Auth y RBAC
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(100), unique=True, nullable=False, index=True)
    full_name = Column(String(100), nullable=True)
    hashed_password = Column(String(255), nullable=True)
    role = Column(String(20), default="user", nullable=False)  # user, admin, superadmin
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # Relación con órdenes
    orders = relationship("OrderModel", back_populates="user")


# Modelo de Orden (tabla en PostgreSQL)
class OrderModel(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    space_id = Column(Integer, nullable=False)
    space_name = Column(String(100), nullable=False)
    hours = Column(Integer, default=1)
    total_price = Column(Float, nullable=False)
    status = Column(SQLEnum(OrderStatus), default=OrderStatus.PENDING, nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    # Relación con usuario
    user = relationship("User", back_populates="orders")


# Dependencia para obtener la sesión de BD en los endpoints (FastAPI)
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    """Crear todas las tablas si no existen."""
    Base.metadata.create_all(bind=engine)
