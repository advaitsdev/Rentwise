
import pandas as pd


def search_listings(
    df: pd.DataFrame,
    search_term: str,
    city: str,
    state: str,
    nearby_localities: list[dict],
):
    """
    Separate exact locality matches from geographically discovered
    nearby alternatives within the requested city and state.
    """

    empty = df.iloc[0:0].copy()

    if not all([search_term.strip(), city.strip(), state.strip()]):
        return empty, empty

    # Restrict listings to the requested city and state.
    city_mask = (
        df["city"].fillna("").str.strip().str.casefold()
        == city.strip().casefold()
    )

    state_mask = (
        df["state"].fillna("").str.strip().str.casefold()
        == state.strip().casefold()
    )

    location_df = df[city_mask & state_mask].copy()

    # Find exact locality matches.
    exact = location_df[
        location_df["locality"].fillna("").str.strip().str.casefold()
        == search_term.strip().casefold()
    ].copy()

    # Map discovered nearby localities to their distances.
    nearby_distances = {
        item["name"].strip().casefold(): item["distance_km"]
        for item in nearby_localities
        if item.get("name")
    }

    # Find rental listings in those nearby localities.
    nearby = location_df[
        location_df["locality"].fillna("").str.strip().str.casefold().isin(
            nearby_distances.keys()
        )
    ].copy()

    # Attach geographic distance to each listing.
    nearby["distance_km"] = (
        nearby["locality"]
        .str.strip()
        .str.casefold()
        .map(nearby_distances)
    )

    nearby = nearby.sort_values("distance_km")

    return exact, nearby
