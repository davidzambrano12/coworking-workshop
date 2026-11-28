import os
from typing import Optional
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel
from mongodb_client import (
    get_mongo_client,
    log_usage_event,
    log_metric,
    log_entry,
    get_space_usage_stats,
    get_popular_spaces,
    get_hourly_usage
)

app = FastAPI(title="Analytics Service")


# ========================
# Pydantic Schemas
# ========================
class UsageEvent(BaseModel):
    space_id: int
    event_type: str  # "booking", "checkin", "checkout", "cancellation"
    user_email: str
    details: Optional[dict] = None


class MetricEntry(BaseModel):
    metric_name: str
    value: float
    tags: Optional[dict] = None


class LogEntry(BaseModel):
    level: str  # "INFO", "WARNING", "ERROR"
    service: str
    message: str
    extra: Optional[dict] = None


# ========================
# Endpoints
# ========================
@app.get("/health")
def health_check():
    try:
        db = get_mongo_client()
        return {
            "status": "ok",
            "service": "analytics-service",
            "database": "MongoDB",
            "collections": db.list_collection_names()
        }
    except Exception as e:
        return {
            "status": "degraded",
            "service": "analytics-service",
            "error": str(e)
        }


# --- Registrar eventos ---

@app.post("/events", status_code=status.HTTP_201_CREATED)
def record_usage_event(event: UsageEvent):
    """Registrar un evento de uso de espacio en MongoDB."""
    event_id = log_usage_event(
        space_id=event.space_id,
        event_type=event.event_type,
        user_email=event.user_email,
        details=event.details
    )
    return {"event_id": event_id, "status": "recorded"}


@app.post("/metrics", status_code=status.HTTP_201_CREATED)
def record_metric(metric: MetricEntry):
    """Registrar una métrica del sistema en MongoDB."""
    metric_id = log_metric(
        metric_name=metric.metric_name,
        value=metric.value,
        tags=metric.tags
    )
    return {"metric_id": metric_id, "status": "recorded"}


@app.post("/logs", status_code=status.HTTP_201_CREATED)
def record_log(log: LogEntry):
    """Registrar un log de aplicación en MongoDB."""
    log_id = log_entry(
        level=log.level,
        service=log.service,
        message=log.message,
        extra=log.extra
    )
    return {"log_id": log_id, "status": "recorded"}


# --- Consultar analytics ---

@app.get("/analytics/space/{space_id}")
def get_space_analytics(space_id: int, days: int = 30):
    """Obtener estadísticas de uso de un espacio específico."""
    try:
        stats = get_space_usage_stats(space_id=space_id, days=days)
        return stats
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al obtener analytics: {str(e)}"
        )


@app.get("/analytics/popular")
def get_popular_spaces_endpoint(limit: int = 10, days: int = 30):
    """Obtener los espacios más populares."""
    try:
        popular = get_popular_spaces(limit=limit, days=days)
        return {"popular_spaces": popular, "period_days": days}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al obtener espacios populares: {str(e)}"
        )


@app.get("/analytics/hourly")
def get_hourly_usage_endpoint(days: int = 7):
    """Obtener la distribución de uso por hora del día."""
    try:
        hourly = get_hourly_usage(days=days)
        return {"hourly_distribution": hourly, "period_days": days}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error al obtener distribución horaria: {str(e)}"
        )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8003, reload=True)

