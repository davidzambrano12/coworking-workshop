import time
import os
import httpx

from fastapi import Response
from prometheus_client import Counter, Gauge, Histogram, Summary, generate_latest, CONTENT_TYPE_LATEST

REQUESTS = Counter("orders_requests_total", "Solicitudes HTTP", ["method", "route", "status"])
DURATION = Histogram("orders_request_duration_seconds", "Duración HTTP", ["method", "route"])
LATENCY = Summary("orders_request_latency_seconds", "Duración acumulada HTTP")
CREATED = Counter("orders_created_total", "Órdenes creadas desde el inicio del proceso")
ACTIVE = Gauge("orders_active", "Órdenes pendientes en la base de datos")
CATALOG_UP = Gauge("catalog_service_up", "Disponibilidad HTTP del catálogo")
CATALOG_CALLS = Counter("catalog_api_calls_total", "Intentos HTTP al catálogo", ["outcome"])


async def metrics_middleware(request, call_next):
    if request.url.path == "/metrics" or request.url.path.startswith("/observability"):
        return await call_next(request)
    started = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        duration = time.perf_counter() - started
        REQUESTS.labels(request.method, path, str(status)).inc()
        DURATION.labels(request.method, path).observe(duration)
        LATENCY.observe(duration)


def metrics_response():
    from database import SessionLocal, OrderModel, OrderStatus
    with SessionLocal() as db:
        ACTIVE.set(db.query(OrderModel).filter(OrderModel.status == OrderStatus.PENDING).count())
    try:
        response = httpx.get(os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8001") + "/health", timeout=1.0)
        CATALOG_UP.set(1 if response.status_code == 200 else 0)
    except httpx.HTTPError:
        CATALOG_UP.set(0)
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
