from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List

app = FastAPI(title="Catalog Service")

# Se renombra el campo 'price_per_hour' a 'hourly_rate'
class Space(BaseModel):
    id: int
    name: str
    capacity: int
    hourly_rate: float

# Base de datos simulada con el nuevo contrato de datos
SPACES_DB = [
    {"id": 1, "name": "Sala Creativa A", "capacity": 6, "hourly_rate": 25.0},
    {"id": 2, "name": "Hot Desk Central", "capacity": 1, "hourly_rate": 5.0},
    {"id": 3, "name": "Oficina Privada B", "capacity": 4, "hourly_rate": 40.0},
]

@app.get("/health")
def health_check():
    return {"status": "ok", "service": "catalog-service"}

@app.get("/spaces", response_model=List[Space])
def get_spaces():
    return SPACES_DB

@app.get("/spaces/{space_id}", response_model=Space)
def get_space(space_id: int):
    for space in SPACES_DB:
        if space["id"] == space_id:
            return space
    raise HTTPException(status_code=404, detail="Espacio no encontrado")

if __name__ == "__main__":
    # pyrefly: ignore[missing-import]
    import uvicorn
    uvicorn.run("main:app", host="[IP_ADDRESS]", port=8001, reload=True)