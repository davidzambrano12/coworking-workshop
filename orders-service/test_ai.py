"""Ejecutar desde orders-service con python test_ai.py."""
import asyncio
import json

from ai_service.openai_client import (
    recommend_space, generate_space_description, analyze_booking_pattern,
)


async def main():
    preferences = {"need": "Sala de reuniones", "hours": 3, "budget": 150, "people": 5, "notes": "Espacio tranquilo"}
    spaces = [
        {"id": 1, "name": "Sala Ejecutiva", "capacity": 6, "price_per_hour": 40},
        {"id": 2, "name": "Oficina Privada", "capacity": 2, "price_per_hour": 25},
    ]
    print("RECOMENDACIÓN")
    print(json.dumps(await recommend_space(preferences, spaces), ensure_ascii=False, indent=2))
    print("DESCRIPCIÓN")
    print(await generate_space_description(spaces[0]))
    print("ANÁLISIS")
    usage = [{"space_id": 1, "hour": 10, "bookings": 8}, {"space_id": 2, "hour": 14, "bookings": 2}]
    print(json.dumps(await analyze_booking_pattern(usage), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
