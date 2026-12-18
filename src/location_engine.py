
"""Geographic location intelligence for RentWise."""

from __future__ import annotations

import time
import requests

from geopy.distance import geodesic
from src.database import get_location_cache, save_location_cache


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]

USER_AGENT = "RentWise/1.0 (rental-intelligence-project)"

_last_request_time = 0.0

# Shorter timeouts to prevent long dashboard waits.
NOMINATIM_TIMEOUT = (4, 10)
OVERPASS_TIMEOUT = (4, 12)
OVERPASS_QUERY_TIMEOUT = 10


# --------------------------------------------------
# GEOCODING
# --------------------------------------------------

def geocode_locality(
    locality: str,
    city: str,
    state: str,
    country: str = "India",
) -> dict | None:
    """Resolve a locality to geographic coordinates."""

    global _last_request_time

    query = f"{locality}, {city}, {state}, {country}"

    elapsed = time.monotonic() - _last_request_time

    if elapsed < 1.0:
        time.sleep(1.0 - elapsed)

    response = requests.get(
        NOMINATIM_URL,
        params={
            "q": query,
            "format": "jsonv2",
            "limit": 5,
            "addressdetails": 1,
            "countrycodes": "in",
        },
        headers={"User-Agent": USER_AGENT},
        timeout=NOMINATIM_TIMEOUT,
    )

    _last_request_time = time.monotonic()

    response.raise_for_status()

    results = response.json()

    if not results:
        return None

    requested_city = city.strip().casefold()
    requested_state = state.strip().casefold()

    for result in results:

        address = result.get("address", {})

        result_city = (
            address.get("city")
            or address.get("town")
            or address.get("municipality")
            or address.get("county")
            or ""
        )

        result_state = address.get("state") or ""

        city_matches = (
            requested_city in result_city.casefold()
            or result_city.casefold() in requested_city
        )

        state_matches = (
            result_state.casefold() == requested_state
        )

        if city_matches and state_matches:

            return {
                "latitude": float(result["lat"]),
                "longitude": float(result["lon"]),
                "display_name": result["display_name"],
                "address": address,
            }

    return None


# --------------------------------------------------
# DISTANCE CALCULATION
# --------------------------------------------------

def calculate_distance_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Calculate geographic distance in kilometres."""

    return round(
        geodesic(
            (lat1, lon1),
            (lat2, lon2),
        ).km,
        2,
    )


# --------------------------------------------------
# DISTANCE-BASED LOCALITY FILTERING
# --------------------------------------------------

def find_nearby_locations(
    origin: dict,
    locations: list[dict],
    radius_km: float = 5.0,
) -> list[dict]:
    """Find locations within a specified geographic radius."""

    nearby = []

    for location in locations:

        distance = calculate_distance_km(
            origin["latitude"],
            origin["longitude"],
            location["latitude"],
            location["longitude"],
        )

        if distance <= radius_km:

            nearby.append({
                **location,
                "distance_km": distance,
            })

    return sorted(
        nearby,
        key=lambda item: item["distance_km"],
    )


# --------------------------------------------------
# NEARBY LOCALITY DISCOVERY
# --------------------------------------------------

def discover_nearby_localities(
    origin: dict,
    radius_km: float = 5.0,
) -> list[dict]:
    """
    Discover nearby localities using OpenStreetMap Overpass.

    Returns an empty list if all endpoints are unavailable.
    """

    if radius_km <= 0:
        raise ValueError("Radius must be greater than zero.")

    latitude = float(origin["latitude"])
    longitude = float(origin["longitude"])
    radius_m = int(radius_km * 1000)

    query = f"""
    [out:json][timeout:{OVERPASS_QUERY_TIMEOUT}];
    nwr["place"~"^(suburb|neighbourhood|quarter|locality)$"]
    (around:{radius_m},{latitude},{longitude});
    out center tags;
    """

    payload = None

    for endpoint in OVERPASS_ENDPOINTS:

        try:

            response = requests.post(
                endpoint,
                data={"data": query},
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "application/json",
                },
                timeout=OVERPASS_TIMEOUT,
            )

            response.raise_for_status()

            try:
                candidate = response.json()
            except ValueError as exc:
                raise ValueError(
                    f"Expected JSON but received: "
                    f"{response.text[:120]!r}"
                ) from exc

            if (
                not isinstance(candidate, dict)
                or not isinstance(candidate.get("elements"), list)
            ):
                raise ValueError(
                    "Invalid Overpass response structure."
                )

            payload = candidate
            break

        except (requests.RequestException, ValueError) as exc:

            print(
                f"Overpass endpoint failed: {endpoint} — {exc}"
            )

    if payload is None:

        print(
            "Nearby locality discovery is temporarily unavailable. "
            "Exact-locality rental results can still be shown."
        )

        return []

    origin_address = origin.get("address", {})

    origin_name = (
        origin_address.get("suburb")
        or origin_address.get("neighbourhood")
        or origin_address.get("quarter")
        or ""
    ).strip().casefold()

    discovered = {}

    for element in payload["elements"]:

        tags = element.get("tags", {})
        name = tags.get("name")

        if not name:
            continue

        if tags.get("place") not in {
            "suburb",
            "neighbourhood",
            "quarter",
            "locality",
        }:
            continue

        if "lat" in element and "lon" in element:

            lat = float(element["lat"])
            lon = float(element["lon"])

        elif "center" in element:

            lat = float(element["center"]["lat"])
            lon = float(element["center"]["lon"])

        else:
            continue

        distance = calculate_distance_km(
            latitude,
            longitude,
            lat,
            lon,
        )

        if distance > radius_km:
            continue

        clean_name = name.strip()
        key = clean_name.casefold()

        if key == origin_name:
            continue

        locality = {
            "name": clean_name,
            "latitude": lat,
            "longitude": lon,
            "distance_km": distance,
            "place_type": tags.get("place"),
            "osm_type": element.get("type"),
            "osm_id": element.get("id"),
        }

        if (
            key not in discovered
            or distance < discovered[key]["distance_km"]
        ):
            discovered[key] = locality

    return sorted(
        discovered.values(),
        key=lambda item: item["distance_km"],
    )


# --------------------------------------------------
# LOCATION RESOLUTION AND CACHE
# --------------------------------------------------

def resolve_location(
    locality: str,
    city: str,
    state: str,
    radius_km: float = 5.0,
) -> dict:
    """
    Resolve a locality and discover nearby localities.

    Use SQLite cache before making external API requests.
    """

    if not all([
        locality.strip(),
        city.strip(),
        state.strip(),
    ]):
        raise ValueError(
            "Locality, city and state are required."
        )

    if radius_km <= 0:
        raise ValueError(
            "Radius must be greater than zero."
        )

    # The existing cache key supports the default 5 km radius.
    if radius_km == 5.0:

        cached = get_location_cache(
            locality=locality,
            city=city,
            state=state,
        )

        if cached is not None:

            return {
                "origin": cached["origin"],
                "nearby": cached["nearby"],
                "cached": True,
                "fetched_at": cached["fetched_at"],
            }

    origin = geocode_locality(
        locality=locality,
        city=city,
        state=state,
    )

    if origin is None:

        raise ValueError(
            f"Could not resolve {locality}, {city}, {state}. "
            "Check the spelling and try again."
        )

    nearby = discover_nearby_localities(
        origin=origin,
        radius_km=radius_km,
    )

    # Cache only successful, non-empty discoveries.
    # Failed discovery can be retried on the next search.
    if nearby and radius_km == 5.0:

        save_location_cache(
            locality=locality,
            city=city,
            state=state,
            origin=origin,
            nearby=nearby,
        )

    return {
        "origin": origin,
        "nearby": nearby,
        "cached": False,
        "fetched_at": None,
    }
