
import sqlite3

import src.location_engine as location_engine
from src.database import (
    init_db,
    get_location_cache,
    save_location_cache,
)


def test_location_cache(tmp_path, monkeypatch):
    """Test fresh location resolution followed by a SQLite cache hit."""

    # Create an isolated temporary database.
    test_db_path = tmp_path / "test_rentwise.db"
    init_db(test_db_path)

    # Redirect cache operations to the temporary database.
    def test_get_location_cache(locality, city, state):
        return get_location_cache(
            locality=locality,
            city=city,
            state=state,
            db_path=test_db_path,
        )

    def test_save_location_cache(
        locality, city, state, origin, nearby
    ):
        return save_location_cache(
            locality=locality,
            city=city,
            state=state,
            origin=origin,
            nearby=nearby,
            db_path=test_db_path,
        )

    monkeypatch.setattr(
        location_engine,
        "get_location_cache",
        test_get_location_cache,
    )

    monkeypatch.setattr(
        location_engine,
        "save_location_cache",
        test_save_location_cache,
    )

    # Mock external geocoding.
    origin = {
        "name": "Gachibowli",
        "latitude": 17.4401,
        "longitude": 78.3489,
    }

    nearby = [
        {
            "name": "Madhapur",
            "latitude": 17.4483,
            "longitude": 78.3915,
            "distance_km": 3.2,
        },
        {
            "name": "Kondapur",
            "latitude": 17.4610,
            "longitude": 78.3560,
            "distance_km": 2.5,
        },
    ]

    geocode_calls = {"count": 0}
    discovery_calls = {"count": 0}

    def mock_geocode_locality(locality, city, state):
        geocode_calls["count"] += 1
        return origin

    def mock_discover_nearby_localities(
        origin, radius_km=5.0
    ):
        discovery_calls["count"] += 1
        return nearby

    monkeypatch.setattr(
        location_engine,
        "geocode_locality",
        mock_geocode_locality,
    )

    monkeypatch.setattr(
        location_engine,
        "discover_nearby_localities",
        mock_discover_nearby_localities,
    )

    # First search: should resolve and save fresh results.
    first = location_engine.resolve_location(
        locality="Gachibowli",
        city="Hyderabad",
        state="Telangana",
    )

    assert first["cached"] is False
    assert first["origin"] == origin
    assert first["nearby"] == nearby

    # Second search: should retrieve results from SQLite.
    second = location_engine.resolve_location(
        locality="Gachibowli",
        city="Hyderabad",
        state="Telangana",
    )

    assert second["cached"] is True
    assert second["origin"] == first["origin"]
    assert second["nearby"] == first["nearby"]

    # External functions should only run once.
    assert geocode_calls["count"] == 1
    assert discovery_calls["count"] == 1

    # Verify the temporary database.
    with sqlite3.connect(test_db_path) as conn:
        rental_count = conn.execute(
            "SELECT COUNT(*) FROM rental_listings"
        ).fetchone()[0]

        cache_count = conn.execute(
            "SELECT COUNT(*) FROM location_cache"
        ).fetchone()[0]

    assert rental_count == 0
    assert cache_count == 1
