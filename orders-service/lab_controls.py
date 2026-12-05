"""Acciones de laboratorio sobre un único contenedor autorizado."""
import asyncio
import os

import httpx
from fastapi import APIRouter, Depends, HTTPException

from auth import require_role
from middleware import catalog_breaker, CircuitState

router = APIRouter(
    prefix="/observability/lab/catalog", tags=["Laboratory"],
    dependencies=[Depends(require_role("admin"))],
)
CONTROL_URL = os.getenv("LAB_CONTROL_URL", "http://lab-control:8090").rstrip("/")
CONTROL_TOKEN = os.getenv("LAB_CONTROL_TOKEN", "lab-local")
CONTROL_LOCK = asyncio.Lock()
CATALOG_URL = os.getenv("CATALOG_SERVICE_URL", "http://catalog-service:8001").rstrip("/")


async def call_controller(action=None):
    path = "/catalog" + ("/" + action if action else "")
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.request(
                "POST" if action else "GET", CONTROL_URL + path,
                headers={"X-Lab-Token": CONTROL_TOKEN},
            )
        response.raise_for_status()
        result = response.json()
        if result.get("service") != "catalog-service" or result.get("state") not in {"running", "stopped", "restarting"}:
            raise ValueError("Invalid controller response")
        return result
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(503, "El controlador de laboratorio no está disponible. Inicia Docker Compose con el archivo de observabilidad.") from exc


@router.get("")
async def catalog_status():
    try:
        return await call_controller()
    except HTTPException as exc:
        return {"service": "catalog-service", "state": "unavailable", "can_control": False, "detail": exc.detail}


@router.post("/stop")
async def stop_catalog():
    async with CONTROL_LOCK:
        return await call_controller("stop")


@router.post("/start")
async def start_catalog():
    async with CONTROL_LOCK:
        result = await call_controller("start")
        if result["state"] == "running":
            # Invalida resultados de llamadas anteriores que todavía estén en vuelo.
            catalog_breaker.generation += 1
            catalog_breaker.failure_count = 0
            catalog_breaker.last_failure = None
            catalog_breaker.state = CircuitState.CLOSED
            result["circuit_reset"] = True
            result["api_ready"] = False
            async with httpx.AsyncClient(timeout=1.0) as client:
                for attempt in range(10):
                    try:
                        response = await client.get(CATALOG_URL + "/health")
                        if response.is_success:
                            result["api_ready"] = True
                            break
                    except httpx.HTTPError:
                        pass
                    if attempt < 9:
                        await asyncio.sleep(0.3)
        return result
