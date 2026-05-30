from datetime import datetime
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field, field_validator

app = FastAPI(
    title="Dify Custom Tool Demo",
    version="1.0.0",
    description="A custom tool service that Dify can import via OpenAPI.",
)


class WeatherToolInput(BaseModel):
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


def _verify_api_key(x_api_key: str | None) -> None:
    expected = "demo-key-123"
    if x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid X-API-Key")


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.post(
    "/dify/tools/get_weather",
    operation_id="get_weather",
    summary="Get weather by city and date",
    description="Dify custom tool endpoint. Requires header: X-API-Key.",
)
def get_weather_tool(
    payload: WeatherToolInput,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> dict[str, Any]:
    _verify_api_key(x_api_key)
    return {
        "ok": True,
        "tool": "get_weather",
        "data": {
            "city": payload.city,
            "date": payload.date,
            "weather": "sunny",
            "temperature_c": 27,
            "humidity": 62,
        },
        "message": f"{payload.date} {payload.city} 晴，27摄氏度，湿度62%。",
    }
