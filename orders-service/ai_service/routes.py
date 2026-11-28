
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from auth import get_current_user, require_role
from database import get_db, OrderModel, OrderStatus, User
from middleware import call_catalog
from ai_service.openai_client import recommend_space, generate_space_description, analyze_booking_pattern

router = APIRouter(prefix="/ai", tags=["AI"])


class Preferences(BaseModel):
    need: str = Field(min_length=1, max_length=500)
    hours: int = Field(default=2, ge=1, le=168)
    budget: float = Field(ge=0, allow_inf_nan=False)
    people: int = Field(default=1, ge=1, le=1000)
    notes: str = Field(default="", max_length=2000)


async def available_catalog():
    # Importar aquí evita la dependencia circular con main.
    from main import CATALOG_SERVICE_URL, SPACES_CACHE

    spaces = await call_catalog(f"{CATALOG_SERVICE_URL}/spaces")
    return [
        {
            **space,
            "price_per_hour": space.get("price_per_hour", space.get("hourly_rate")),
            "status": SPACES_CACHE.get(str(space["id"]), {}).get("status", space.get("status", "available")),
        }
        for space in spaces
    ]


@router.post("/recommend")
async def recommendation(preferences: Preferences, user: User = Depends(get_current_user)):
    spaces = await available_catalog()
    result = await recommend_space(preferences.model_dump(), spaces)
    selected = next((space for space in spaces if space["id"] == result["recommended_space_id"]), None)
    return {
        **result, "space": selected,
        "total_price": selected["price_per_hour"] * preferences.hours if selected else None,
        "confidence_note": "Estimación del modelo, no una probabilidad calibrada.",
    }


@router.post("/spaces/{space_id}/description")
async def description(space_id: int, user: User = Depends(require_role("admin"))):
    spaces = await available_catalog()
    space = next((space for space in spaces if space["id"] == space_id), None)
    if space is None:
        raise HTTPException(404, "Espacio no encontrado")
    return {"space_id": space_id, "description": await generate_space_description(space)}


@router.get("/booking-analysis")
async def booking_analysis(
    db: Session = Depends(get_db), user: User = Depends(require_role("admin")),
):
    # Agrupar en SQL evita enviar usuarios y procesar solo una muestra de reservas.
    from anyio import to_thread

    def aggregate():
        return db.query(
            OrderModel.space_id, func.count(OrderModel.id), func.sum(OrderModel.hours),
            func.min(OrderModel.created_at), func.max(OrderModel.created_at),
        ).filter(OrderModel.status != OrderStatus.CANCELLED).group_by(OrderModel.space_id).all()

    rows = await to_thread.run_sync(aggregate)
    usage = [
        {"space_id": row[0], "bookings": row[1], "reserved_hours": row[2],
         "first_booking": row[3].isoformat(), "last_booking": row[4].isoformat()}
        for row in rows
    ]
    return {"data": usage, "analysis": await analyze_booking_pattern(usage)}

class FeedbackRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    space_id: str | int | None = None


@router.post("/analyze-feedback")
def feedback_analysis(payload: FeedbackRequest, user: User = Depends(get_current_user)):
    from ai_service.azure_client import analyze_feedback
    if not payload.text.strip():
        raise HTTPException(422, "El comentario es obligatorio.")
    return {"space_id": payload.space_id, **analyze_feedback(payload.text)}


@router.get("/health")
def ai_health():
    return {"status": "ok", "service": "coworking-ai", "external_services_checked": False}
