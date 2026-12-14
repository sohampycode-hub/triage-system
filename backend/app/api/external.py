from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.models.user import User
from app.security.rbac import require_roles
from app.services.external_apis import (
    ExternalApiError,
    fetch_environmental_risk,
    fetch_transit_eta,
)

router = APIRouter(prefix="/external", tags=["External Live Telemetry"])


class WeatherResponse(BaseModel):
    latitude: float
    longitude: float
    temperature_c: float
    wind_speed_kmh: float
    precipitation_mm: float
    weather_code: int
    environmental_risk_score: float


class TransitEtaResponse(BaseModel):
    origin_lat: float
    origin_lon: float
    dest_lat: float
    dest_lon: float
    distance_km: float
    transit_eta_minutes: float
    route_summary: str


@router.get("/weather", response_model=WeatherResponse)
async def get_live_weather(
    lat: float = Query(..., ge=-90.0, le=90.0),
    lon: float = Query(..., ge=-180.0, le=180.0),
    _: User = Depends(require_roles("ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION")),
) -> WeatherResponse:
    try:
        snap = await fetch_environmental_risk(lat=lat, lon=lon)
    except ExternalApiError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    return WeatherResponse(
        latitude=snap.latitude,
        longitude=snap.longitude,
        temperature_c=snap.temperature_c,
        wind_speed_kmh=snap.wind_speed_kmh,
        precipitation_mm=snap.precipitation_mm,
        weather_code=snap.weather_code,
        environmental_risk_score=snap.environmental_risk_score,
    )


@router.get("/transit-eta", response_model=TransitEtaResponse)
async def get_live_transit_eta(
    origin_lat: float = Query(..., ge=-90.0, le=90.0),
    origin_lon: float = Query(..., ge=-180.0, le=180.0),
    dest_lat: float = Query(..., ge=-90.0, le=90.0),
    dest_lon: float = Query(..., ge=-180.0, le=180.0),
    _: User = Depends(require_roles("ADMIN", "DOCTOR", "TRIAGE_NURSE", "RECEPTION")),
) -> TransitEtaResponse:
    try:
        snap = await fetch_transit_eta(
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            dest_lat=dest_lat,
            dest_lon=dest_lon,
        )
    except ExternalApiError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    return TransitEtaResponse(
        origin_lat=snap.origin_lat,
        origin_lon=snap.origin_lon,
        dest_lat=snap.dest_lat,
        dest_lon=snap.dest_lon,
        distance_km=snap.distance_km,
        transit_eta_minutes=snap.transit_eta_minutes,
        route_summary=snap.route_summary,
    )