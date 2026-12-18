
import pandas as pd
from src.location_search import search_listings



def test_city_aware_search():

    df = pd.DataFrame([
        {
            "locality": "Gachibowli",
            "city": "Hyderabad",
            "state": "Telangana",
            "monthly_rent": 25000,
        },
        {
            "locality": "Kondapur",
            "city": "Hyderabad",
            "state": "Telangana",
            "monthly_rent": 28000,
        },
        {
            "locality": "Whitefield",
            "city": "Bengaluru",
            "state": "Karnataka",
            "monthly_rent": 30000,
        },
    ])

    nearby = [
        {"name": "Kondapur", "distance_km": 2.8}
    ]

    exact, alternatives = search_listings(
        df,
        "Gachibowli",
        "Hyderabad",
        "Telangana",
        nearby,
    )

    assert len(exact) == 1
    assert exact.iloc[0]["locality"] == "Gachibowli"

    assert len(alternatives) == 1
    assert alternatives.iloc[0]["locality"] == "Kondapur"
    assert alternatives.iloc[0]["distance_km"] == 2.8

    print("City-aware location search test passed!")


if __name__ == "__main__":
    test_city_aware_search()
