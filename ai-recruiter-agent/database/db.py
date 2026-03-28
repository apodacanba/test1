"""
Conexion y sesion de base de datos (SQLAlchemy async)
"""
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import Session
from sqlalchemy import create_engine

from config import settings
from database.models import Base


# Motor asíncrono (para FastAPI)
async_engine = create_async_engine(
    settings.database_url,
    echo=False,
    connect_args={"check_same_thread": False},
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# Motor síncrono (para scripts de seed)
sync_engine = create_engine(
    settings.database_url.replace("+aiosqlite", ""),
    connect_args={"check_same_thread": False},
)


async def init_db():
    """Crea todas las tablas si no existen"""
    async with async_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db() -> AsyncSession:
    """Dependency para FastAPI"""
    async with AsyncSessionLocal() as session:
        yield session
