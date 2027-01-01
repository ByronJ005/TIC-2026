import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from src.api.v1.auth_router import router as auth_router
from src.api.v1.buses_router import router as buses_router
from src.api.v1.catalogo_router import router as catalogo_router
from src.api.v1.cooperativas_router import router as cooperativas_router
from src.api.v1.frecuencias_router import router as frecuencias_router
from src.api.v1.localidades_router import router as localidades_router
from src.api.v1.notificaciones_router import router as notificaciones_router
from src.api.v1.parametros_router import router as parametros_router
from src.api.v1.precios_cooperativa_router import router as precios_cooperativa_router
from src.api.v1.precios_generales_router import router as precios_generales_router
from src.api.v1.profile_router import router as profile_router
from src.api.v1.reservas_router import router as reservas_router
from src.api.v1.rutas_cooperativa_router import router as rutas_cooperativa_router
from src.api.v1.rutas_generales_router import router as rutas_generales_router, shared_router as rutas_shared_router
from src.api.v1.tarifas_cooperativa_router import router as tarifas_cooperativa_router
from src.api.v1.turnos_router import router as turnos_router
from src.api.v1.users_router import router as users_router
from src.core.config import settings
from src.core.database import SessionLocal
from src.core.trips import EXPIRACION_PENDIENTES_INTERVALO_MINUTOS

logger = logging.getLogger(__name__)


async def _run_periodic_trip_expiration(interval_seconds: float) -> None:
    from src.services.trip_lifecycle_service import TripLifecycleService

    while True:
        try:
            db = SessionLocal()
            try:
                TripLifecycleService(db).expire_overdue_pending_trips()
            finally:
                db.close()
        except Exception as exc:  # pragma: no cover - background loop resilience
            logger.warning("Error en tarea periódica de expiración de turnos: %s", exc)
        await asyncio.sleep(interval_seconds)


async def _run_periodic_reservation_expiration(interval_seconds: float) -> None:
    from src.services.reservation_service import ReservationService

    while True:
        try:
            db = SessionLocal()
            try:
                ReservationService(db).expire_overdue_reservations()
            finally:
                db.close()
        except Exception as exc:  # pragma: no cover - background loop resilience
            logger.warning("Error en tarea periódica de expiración de reservas: %s", exc)
        await asyncio.sleep(interval_seconds)


@asynccontextmanager
async def lifespan(app_instance: FastAPI):
    expiration_task = None
    reservation_expiration_task = None
    if settings.TRIP_EXPIRATION_ENABLED:
        interval_sec = float(EXPIRACION_PENDIENTES_INTERVALO_MINUTOS * 60)
        expiration_task = asyncio.create_task(
            _run_periodic_trip_expiration(interval_sec)
        )
        app_instance.state.trip_expiration_task = expiration_task
    else:
        app_instance.state.trip_expiration_task = None

    if settings.RESERVATION_EXPIRATION_ENABLED:
        res_interval_sec = float(max(10, settings.RESERVATION_EXPIRATION_INTERVAL_SECONDS))
        reservation_expiration_task = asyncio.create_task(
            _run_periodic_reservation_expiration(res_interval_sec)
        )
        app_instance.state.reservation_expiration_task = reservation_expiration_task
    else:
        app_instance.state.reservation_expiration_task = None

    try:
        yield
    finally:
        if expiration_task is not None:
            expiration_task.cancel()
            with suppress(asyncio.CancelledError):
                await expiration_task
        app_instance.state.trip_expiration_task = None
        if reservation_expiration_task is not None:
            reservation_expiration_task.cancel()
            with suppress(asyncio.CancelledError):
                await reservation_expiration_task
        app_instance.state.reservation_expiration_task = None


app = FastAPI(
    title="BoletoYa API",
    description="API para la gestión y reserva de boletos de transporte terrestre",
    version="1.0.0",
    lifespan=lifespan,
)

# Static files for cooperative logos
os.makedirs(settings.LOGO_UPLOAD_DIR, exist_ok=True)
app.mount(
    "/static/logos",
    StaticFiles(directory=settings.LOGO_UPLOAD_DIR),
    name="static-logos",
)

# CORS configuration
origins = [
    settings.FRONTEND_URL,
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register v1 routes
app.include_router(auth_router, prefix="/api/v1")
app.include_router(users_router, prefix="/api/v1")
app.include_router(profile_router, prefix="/api/v1")
app.include_router(cooperativas_router, prefix="/api/v1")
app.include_router(localidades_router, prefix="/api/v1")
app.include_router(notificaciones_router, prefix="/api/v1")
app.include_router(rutas_generales_router, prefix="/api/v1")
app.include_router(rutas_cooperativa_router, prefix="/api/v1")
app.include_router(rutas_shared_router, prefix="/api/v1")
app.include_router(precios_generales_router, prefix="/api/v1")
app.include_router(precios_cooperativa_router, prefix="/api/v1")
app.include_router(tarifas_cooperativa_router, prefix="/api/v1")
app.include_router(parametros_router, prefix="/api/v1")
app.include_router(buses_router, prefix="/api/v1")
app.include_router(frecuencias_router, prefix="/api/v1")
app.include_router(turnos_router, prefix="/api/v1")
app.include_router(catalogo_router, prefix="/api/v1")
app.include_router(reservas_router, prefix="/api/v1")


@app.get("/api/v1/health", tags=["Salud"])
def health_check():
    return {"status": "ok", "service": "BoletoYa API"}
