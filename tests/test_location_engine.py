
from src.location_engine import geocode_locality

from src.location_engine import discover_nearby_localities



def test_nearby_locality_discovery():

    origin = geocode_locality(
        locality="Gachibowli",
        city="Hyderabad",
        state="Telangana",
    )

    assert origin is not None

    nearby = discover_nearby_localities(
        origin,
        radius_km=5,
    )

    print("\nNEARBY LOCALITIES:")
    for locality in nearby:
        print(
            locality["name"],
            locality["distance_km"],
            "km"
        )

    assert isinstance(nearby, list)

    for locality in nearby:
        assert locality["distance_km"] <= 5

def test_gachibowli_hyderabad():
    result = geocode_locality(
        locality="Gachibowli",
        city="Hyderabad",
        state="Telangana",
    )

    print("\nHYDERABAD RESULT:")
    print(result)

    assert result is not None
    assert result["latitude"] is not None
    assert result["longitude"] is not None


def test_whitefield_bengaluru():
    result = geocode_locality(
        locality="Whitefield",
        city="Bengaluru",
        state="Karnataka",
    )

    print("\nBENGALURU RESULT:")
    print(result)

    assert result is not None
    assert result["latitude"] is not None
    assert result["longitude"] is not None


if __name__ == "__main__":
    test_gachibowli_hyderabad()
    test_whitefield_bengaluru()
    test_nearby_locality_discovery()

    print("\nAll location tests passed!")
