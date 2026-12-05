"""Vistas del portal sobre consultas fijas de Prometheus y Jaeger."""
import asyncio
import math
import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException

from auth import require_role

router = APIRouter(prefix="/observability", tags=["Observability"], dependencies=[Depends(require_role("admin"))])
PROMETHEUS_URL = os.getenv("PROMETHEUS_URL", "http://prometheus:9090").rstrip("/")
JAEGER_URL = os.getenv("JAEGER_URL", "http://jaeger:16686").rstrip("/")

CARD_QUERIES = {
    "requests_total": "sum(orders_requests_total)",
    "catalog_up": "catalog_service_up",
    "active_orders": "sum(orders_active)",
    "created_orders": "sum(orders_created_total)",
    "catalog_calls_total": "sum(catalog_api_calls_total)",
    "error_rate": '(sum(rate(orders_requests_total{status=~"5.."}[5m])) or vector(0)) / sum(rate(orders_requests_total[5m]))',
    "request_rate": "sum(rate(orders_requests_total[5m]))",
    "p95_seconds": "histogram_quantile(0.95, sum by (le) (rate(orders_request_duration_seconds_bucket[5m])))",
}
HISTORY_QUERIES = [
    ("requests", "Solicitudes", "req/s", "sum(rate(orders_requests_total[2m]))"),
    ("errors", "Errores del servidor", "req/s", '(sum(rate(orders_requests_total{status=~"5.."}[2m])) or vector(0))'),
    ("latency", "Latencia p95", "s", "histogram_quantile(0.95, sum by (le) (rate(orders_request_duration_seconds_bucket[2m])))"),
]


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


async def get_json(client, url, params=None):
    try:
        response = await client.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, dict) else None
    except (httpx.HTTPError, ValueError):
        return None


def prometheus_data(payload):
    if payload is None or payload.get("status") != "success":
        return None
    return payload.get("data")


@router.get("/summary")
async def summary():
    async with httpx.AsyncClient(timeout=4.0) as client:
        requests = [get_json(client, PROMETHEUS_URL + "/api/v1/query", {"query": query}) for query in CARD_QUERIES.values()]
        requests.extend([
            get_json(client, PROMETHEUS_URL + "/api/v1/targets"),
            get_json(client, PROMETHEUS_URL + "/api/v1/alerts"),
        ])
        results = await asyncio.gather(*requests)
    cards = {}
    warnings = []
    for key, payload in zip(CARD_QUERIES, results):
        data = prometheus_data(payload)
        values = data.get("result", []) if isinstance(data, dict) else []
        cards[key] = number(values[0].get("value", [None, None])[1]) if values else None
    targets_data = prometheus_data(results[-2])
    alerts_data = prometheus_data(results[-1])
    targets = []
    if isinstance(targets_data, dict):
        for target in targets_data.get("activeTargets", []):
            labels = target.get("labels", {})
            health = target.get("health", "unknown")
            targets.append({
                "name": labels.get("job", "Servicio"),
                "health": health,
                "last_error": "Prometheus no pudo obtener las métricas del servicio." if health == "down" else "",
            })
    else:
        warnings.append("No se pudo consultar el estado de los servicios en Prometheus.")
    if cards.get("catalog_up") is not None:
        targets.append({
            "name": "catalog-service",
            "health": "up" if cards["catalog_up"] == 1 else "down",
            "last_error": "" if cards["catalog_up"] == 1 else "El catálogo no responde a la comprobación HTTP.",
        })
    alerts = []
    if isinstance(alerts_data, dict):
        alerts = [{
            "name": item.get("labels", {}).get("alertname", "Alerta"),
            "state": item.get("state", "unknown"),
            "severity": item.get("labels", {}).get("severity", ""),
            "summary": item.get("annotations", {}).get("summary", ""),
        } for item in alerts_data.get("alerts", [])]
    else:
        warnings.append("No se pudieron consultar las alertas de Prometheus.")
    if any(prometheus_data(payload) is None for payload in results[:-2]):
        warnings.append("Algunas métricas de Prometheus no están disponibles.")
    return {"updated_at": datetime.now(timezone.utc).isoformat(), "cards": cards, "targets": targets, "alerts": alerts, "warnings": warnings}


@router.get("/history")
async def history(minutes: int = 15):
    if minutes not in (15, 60):
        raise HTTPException(422, "El período debe ser de 15 o 60 minutos.")
    end = int(time.time())
    async with httpx.AsyncClient(timeout=4.0) as client:
        results = await asyncio.gather(*[
            get_json(client, PROMETHEUS_URL + "/api/v1/query_range", {
                "query": query, "start": end - minutes * 60, "end": end, "step": 15 if minutes == 15 else 60,
            }) for _, _, _, query in HISTORY_QUERIES
        ])
    series = []
    warnings = []
    for (key, label, unit, _), payload in zip(HISTORY_QUERIES, results):
        data = prometheus_data(payload)
        values = data.get("result", []) if isinstance(data, dict) else []
        points = [{"time": pair[0], "value": number(pair[1])} for pair in values[0].get("values", [])] if values else []
        series.append({"key": key, "label": label, "unit": unit, "points": points})
        if data is None:
            warnings.append("No se pudo consultar " + label.lower() + ".")
    return {"minutes": minutes, "series": series, "warnings": warnings}


def tags(span):
    return {tag["key"]: tag.get("value") for tag in span.get("tags", []) if isinstance(tag, dict) and "key" in tag}


def is_api_span(span):
    attributes = tags(span)
    operation = span.get("operationName", "")
    route = str(attributes.get("http.route", operation))
    return (
        attributes.get("span.kind") == "server"
        and not any(path in route for path in ("/metrics", "/observability", "/static/"))
    )


def status_code(attributes):
    value = number(attributes.get("http.response.status_code", attributes.get("http.status_code")))
    return int(value) if value is not None else None


def trace_summary(trace):
    spans = trace.get("spans", [])
    servers = [span for span in spans if is_api_span(span)]
    if not servers:
        return None
    root = min(servers, key=lambda span: span.get("startTime", 0))
    attributes = tags(root)
    status = status_code(attributes)
    return {
        "trace_id": trace.get("traceID"), "operation": root.get("operationName", "Petición"),
        "start_time": root.get("startTime", 0) / 1_000_000,
        "duration_ms": root.get("duration", 0) / 1000,
        "status_code": status,
        "error": status is not None and status >= 500 or any(tags(span).get("error") is True for span in spans),
        "span_count": len(spans),
    }


@router.get("/traces")
async def traces(minutes: int = 15):
    if minutes not in (15, 60):
        raise HTTPException(422, "El período debe ser de 15 o 60 minutos.")
    async with httpx.AsyncClient(timeout=4.0) as client:
        payload = await get_json(client, JAEGER_URL + "/api/traces", {
            "service": "orders-service", "start": int((time.time() - minutes * 60) * 1_000_000), "end": int(time.time() * 1_000_000), "limit": 100,
            "tags": '{"span.kind":"server"}',
        })
    if payload is None:
        return {"traces": [], "warnings": ["Jaeger no está disponible. No se pudieron consultar las peticiones."]}
    items = [result for trace in (payload.get("data") or []) if isinstance(trace, dict) and (result := trace_summary(trace)) is not None]
    cutoff = time.time() - minutes * 60
    items = [item for item in items if item["start_time"] >= cutoff]
    items.sort(key=lambda trace: trace["start_time"], reverse=True)
    return {"traces": items[:30], "warnings": []}


def safe_target(attributes):
    address = attributes.get("url.full", attributes.get("http.url"))
    if not isinstance(address, str):
        return None
    try:
        url = urlsplit(address)
        host = url.hostname
        if not host:
            return None
        port = ":" + str(url.port) if url.port else ""
        return host + port + url.path
    except ValueError:
        return None


def safe_error_type(span, attributes):
    value = attributes.get("error.type", attributes.get("error.kind"))
    for log in span.get("logs", []):
        fields = {field.get("key"): field.get("value") for field in log.get("fields", [])}
        value = value or fields.get("exception.type") or fields.get("error.kind")
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{0,100}", value) else None


@router.get("/traces/{trace_id}")
async def trace_detail(trace_id: str):
    if not re.fullmatch(r"[0-9a-fA-F]{16,32}", trace_id):
        raise HTTPException(422, "El identificador de traza no es válido.")
    async with httpx.AsyncClient(timeout=4.0) as client:
        payload = await get_json(client, JAEGER_URL + "/api/traces/" + trace_id)
    if payload is None:
        raise HTTPException(503, "No se pudo consultar la traza en Jaeger.")
    items = payload.get("data") or []
    if not items:
        raise HTTPException(404, "La traza ya no está disponible.")
    trace = items[0]
    result = trace_summary(trace)
    if result is None:
        raise HTTPException(404, "La traza no corresponde a una petición de la API.")
    start = result["start_time"] * 1_000_000
    processes = trace.get("processes", {})
    spans = []
    for span in sorted(trace.get("spans", []), key=lambda item: item.get("startTime", 0)):
        attributes = tags(span)
        references = [reference for reference in span.get("references", []) if reference.get("refType") == "CHILD_OF"]
        code = status_code(attributes)
        spans.append({
            "span_id": span.get("spanID"), "parent_id": references[0].get("spanID") if references else None,
            "operation": span.get("operationName", "Operación"),
            "service": processes.get(span.get("processID"), {}).get("serviceName", "orders-service"),
            "start_ms": max(0, (span.get("startTime", start) - start) / 1000),
            "duration_ms": span.get("duration", 0) / 1000,
            "error": attributes.get("error") is True or code is not None and code >= 500,
            "status_code": code, "kind": attributes.get("span.kind"),
            "target": safe_target(attributes), "error_type": safe_error_type(span, attributes),
        })
    return {**result, "spans": spans, "warnings": []}
