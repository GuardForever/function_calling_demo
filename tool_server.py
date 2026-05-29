from datetime import datetime

from fastapi import FastAPI
from pydantic import BaseModel, Field, field_validator

app = FastAPI(title="Local Tool Server")


class WeatherInput(BaseModel):
    city: str = Field(..., min_length=1, max_length=80, description="City name")
    date: str = Field(..., description="Date in YYYY-MM-DD format")

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("city cannot be empty")
        return value

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: str) -> str:
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("date must be YYYY-MM-DD") from exc
        return value


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/tools/get_weather")
def get_weather(payload: WeatherInput):
    # Demo data. Replace with real weather API integration if needed.
    return {
        "ok": True,
        "data": {
            "city": payload.city,
            "date": payload.date,
            "weather": "sunny",
            "temperature_c": 27,
            "humidity": 62,
        },
    }
