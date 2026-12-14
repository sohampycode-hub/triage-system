from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import settings


class ExternalApiError(Exception):
    """Raised when an upstream live weather or routing service fails."""


@dataclass(frozen=True)
class WeatherRiskSnapshot:
    latitude: float
    longitude: float
    temperature_c: float
    wind_speed_kmh: float
    precipitation_mm: float
    weather_code: int
    environmental_risk_score: float


@dataclass(frozen=True)
class TransitEtaSnapshot:
    origin_lat: float
    origin_lon: float
    dest_lat: float
    dest_lon: float
    distance_km: float
    transit_eta_minutes: float
    route_summary: str


def compute_environmental_risk_score(
    *,
    temperature_c: float,
    wind_speed_kmh: float,
    precipitation_mm: float,
    weather_code: int,
) -> float:
    """Derive a 0.0-100.0 environmental stress score from live weather metrics."""
    temp_risk = 0.0
    if temperature_c >= 40.0:
        temp_risk = min(40.0, 20.0 + (temperature_c - 40.0) * 4.0)
    elif temperature_c >= 35.0:
        temp_risk = (temperature_c - 35.0) * 4.0
    elif temperature_c <= 5.0:
        temp_risk = min(40.0, 20.0 + (5.0 - temperature_c) * 2.0)
    elif temperature_c < 12.0:
        temp_risk = (12.0 - temperature_c) * 2.8

    wind_risk = min(30.0, max(0.0, wind_speed_kmh - 20.0) * 0.6) if wind_speed_kmh > 20.0 else 0.0
    precip_risk = min(30.0, max(0.0, precipitation_mm) * 3.0)

    severe_code_bonus = 0.0
    if weather_code >= 95:
        severe_code_bonus = 25.0
    elif weather_code in (65, 67, 75, 82, 86):
        severe_code_bonus = 18.0
    elif weather_code in (55, 61, 63, 71, 73, 80, 81):
        severe_code_bonus = 8.0

    total = temp_risk + wind_risk + precip_risk + severe_code_bonus
    return round(max(0.0, min(100.0, total)), 2)


async def fetch_environmental_risk(*, lat: float, lon: float) -> WeatherRiskSnapshot:
    """Fetch live current weather from Open-Meteo and compute environmental risk."""
    params: dict[str, Any] = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,precipitation,weather_code,wind_speed_10m",
    }
    try:
        async with httpx.AsyncClient(timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS) as client:
            resp = await client.get(settings.OPEN_METEO_BASE_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise ExternalApiError(f"Open-Meteo request failed: {exc}") from exc
    except ValueError as exc:
        raise ExternalApiError("Invalid JSON payload from Open-Meteo.") from exc

    current = data.get("current")
    if not isinstance(current, dict):
        raise ExternalApiError("Open-Meteo response missing 'current' telemetry block.")

    try:
        temp_c = float(current["temperature_2m"])
        wind_kmh = float(current.get("wind_speed_10m", 0.0))
        precip_mm = float(current.get("precipitation", 0.0))
        w_code = int(current.get("weather_code", 0))
    except (KeyError, TypeError, ValueError) as exc:
        raise ExternalApiError("Incomplete weather fields in Open-Meteo response.") from exc

    risk_score = compute_environmental_risk_score(
        temperature_c=temp_c,
        wind_speed_kmh=wind_kmh,
        precipitation_mm=precip_mm,
        weather_code=w_code,
    )
    return WeatherRiskSnapshot(
        latitude=lat,
        longitude=lon,
        temperature_c=temp_c,
        wind_speed_kmh=wind_kmh,
        precipitation_mm=precip_mm,
        weather_code=w_code,
        environmental_risk_score=risk_score,
    )


async def fetch_transit_eta(
    *,
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
) -> TransitEtaSnapshot:
    """Fetch live driving distance and ETA from OSRM."""
    coords_path = f"{origin_lon},{origin_lat};{dest_lon},{dest_lat}"
    url = f"{settings.OSRM_BASE_URL}/{coords_path}"
    params: dict[str, Any] = {"overview": "false"}

    try:
        async with httpx.AsyncClient(timeout=settings.EXTERNAL_API_TIMEOUT_SECONDS) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
    except httpx.HTTPError as exc:
        raise ExternalApiError(f"OSRM route request failed: {exc}") from exc
    except ValueError as exc:
        raise ExternalApiError("Invalid JSON payload from OSRM.") from exc

    routes = data.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ExternalApiError("OSRM returned no valid driving route.")

    route0 = routes[0]
    try:
        distance_meters = float(route0["distance"])
        duration_seconds = float(route0["duration"])
        summary = str(route0.get("summary") or "Direct Route")
    except (KeyError, TypeError, ValueError) as exc:
        raise ExternalApiError("Malformed route metrics in OSRM response.") from exc

    return TransitEtaSnapshot(
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        dest_lat=dest_lat,
        dest_lon=dest_lon,
        distance_km=round(distance_meters / 1000.0, 2),
        transit_eta_minutes=round(duration_seconds / 60.0, 2),
        route_summary=summary,
    )