
from src.location_engine import resolve_location
from src.database import DEFAULT_DB_PATH
import sqlite3


def test_location_cache():

    print("\nFIRST SEARCH")

    first = resolve_location(
        locality="Gachibowli",
        city="Hyderabad",
        state="Telangana",
    )

    print("Cached:", first["cached"])
    print("Nearby localities:", len(first["nearby"]))

    assert first["cached"] is False

    print("\nSECOND SEARCH")

    second = resolve_location(
        locality="Gachibowli",
        city="Hyderabad",
        state="Telangana",
    )

    print("Cached:", second["cached"])
    print("Nearby localities:", len(second["nearby"]))

    assert second["cached"] is True
    assert first["origin"] == second["origin"]
    assert first["nearby"] == second["nearby"]

    with sqlite3.connect(DEFAULT_DB_PATH) as conn:
        count = conn.execute(
            "SELECT COUNT(*) FROM rental_listings"
        ).fetchone()[0]

        cache_count = conn.execute(
            "SELECT COUNT(*) FROM location_cache"
        ).fetchone()[0]

    print("\nRental listings:", count)
    print("Cached locations:", cache_count)

    assert count == 123


if __name__ == "__main__":
    test_location_cache()
    print("\nLocation cache test passed!")
