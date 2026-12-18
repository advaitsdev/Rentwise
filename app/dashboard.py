
"""RentWise — Interactive Rental Intelligence Dashboard."""
from __future__ import annotations

from pathlib import Path
import sys

# Ensure project root is importable
ROOT_DIR = Path(__file__).resolve().parent.parent

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pandas as pd
import plotly.express as px
import streamlit as st

from src.data_ingestion import build_landlord_listing, validate_schema
from src.data_cleaning import clean_listings
from src.feature_engineering import engineer_features
from src.scoring_engine import score_properties, DEFAULT_WEIGHTS
from src.database import load_all_listings, upsert_listings, DEFAULT_DB_PATH
from src.pipeline import run_pipeline, DEFAULT_RAW_CSV
from src.scrapers.scraper_pipeline import refresh_listings
from src.location_engine import resolve_location
from src.location_search import search_listings
from src.locality_comparison import compare_localities


# --------------------------------------------------
# PAGE CONFIGURATION
# --------------------------------------------------

st.set_page_config(
    page_title="RentWise — Rental Intelligence",
    page_icon="🏠",
    layout="wide",
)


# --------------------------------------------------
# DATA LOADING
# --------------------------------------------------

def load_scored_data() -> pd.DataFrame:
    """Load listings, clean them, engineer features and score properties."""

    db_df = load_all_listings(DEFAULT_DB_PATH)

    if db_df.empty:
        return run_pipeline(DEFAULT_RAW_CSV, sync_db=True)

    cleaned = clean_listings(db_df)
    featured = engineer_features(cleaned)

    return score_properties(featured)


# --------------------------------------------------
# AUTOMATIC SCRAPER REFRESH
# --------------------------------------------------

def refresh_on_session_start():
    """Refresh listings once per Streamlit user session."""

    if "scraper_refresh_done" not in st.session_state:

        st.session_state["scraper_refresh_done"] = True

        try:
            with st.spinner("Refreshing rental listings..."):
                result = refresh_listings()

            st.session_state["scraper_refresh_message"] = (
                result.get("message", "Listing refresh completed.")
            )

        except Exception as exc:
            st.session_state["scraper_refresh_message"] = (
                f"Automatic refresh failed. Existing listings will still be available. {exc}"
            )


# --------------------------------------------------
# LISTING DISPLAY
# --------------------------------------------------

def display_listings(listings: pd.DataFrame, section_title: str):
    """Display a collection of rental listings."""

    st.subheader(section_title)

    if listings.empty:
        st.info("No listings found in this section.")
        return

    st.caption(f"{len(listings)} properties found")

    for _, row in listings.iterrows():

        with st.container(border=True):

            left, mid, right = st.columns([3, 2, 1])

            with left:
                st.markdown(
                    f"**{row['bedrooms']} BHK "
                    f"{row['property_type']} — {row['locality']}**"
                )

                location_text = (
                    f"{row['city']}, {row['state']}"
                    if pd.notna(row.get("city"))
                    and pd.notna(row.get("state"))
                    else "Location not specified"
                )

                st.caption(
                    f"{location_text} · "
                    f"{row['listing_id']} · "
                    f"{row['furnishing']} · "
                    f"Source: {row['source']}"
                )

                if pd.notna(row.get("distance_km")):
                    st.caption(
                        f"📍 {row['distance_km']:.1f} km from searched locality"
                    )

            with mid:
                st.markdown(
                    f"**₹{row['monthly_rent']:,.0f}/month**"
                )

                st.caption(
                    f"{row['area_sqft']:,} sqft · "
                    f"₹{row['rent_per_sqft']:.1f}/sqft"
                )

            with right:
                st.metric(
                    "Value Score",
                    f"{row['value_score']:.1f}/10",
                    row["value_tier"],
                )

    display_cols = [
        "listing_id",
        "locality",
        "distance_km",
        "city",
        "state",
        "bedrooms",
        "property_type",
        "furnishing",
        "monthly_rent",
        "area_sqft",
        "rent_per_sqft",
        "deposit",
        "rent_vs_peer_pct",
        "value_score",
        "value_tier",
        "source",
    ]

    display_cols = [
        column for column in display_cols
        if column in listings.columns
    ]

    st.dataframe(
        listings[display_cols],
        use_container_width=True,
        hide_index=True,
    )


# --------------------------------------------------
# DASHBOARD START
# --------------------------------------------------

st.title("🏠 RentWise — Rental Intelligence Dashboard")

st.caption(
    "Search-driven rental discovery and peer-group normalized "
    "property evaluation across available Indian city listings."
)

refresh_on_session_start()

if "scraper_refresh_message" in st.session_state:
    st.info(st.session_state["scraper_refresh_message"])

df = load_scored_data()


# --------------------------------------------------
# SIDEBAR — SEARCH AND FILTERS
# --------------------------------------------------

st.sidebar.header("Find Your Rental")

with st.sidebar.form("location_search_form"):

    search_locality_input = st.text_input(
        "Locality",
        placeholder="e.g. Gachibowli",
        help="Enter the neighbourhood or locality you want to search.",
    )

    search_city_input = st.text_input(
        "City",
        placeholder="e.g. Hyderabad",
    )

    search_state_input = st.text_input(
        "State",
        placeholder="e.g. Telangana",
    )

    search_submitted = st.form_submit_button(
        "Search Locations",
        type="primary",
    )


if "location_search" not in st.session_state:
    st.session_state["location_search"] = None

if "location_result" not in st.session_state:
    st.session_state["location_result"] = None

if "location_search_error" not in st.session_state:
    st.session_state["location_search_error"] = None


if search_submitted:

    locality_value = search_locality_input.strip()
    city_value = search_city_input.strip()
    state_value = search_state_input.strip()

    if not all([locality_value, city_value, state_value]):

        st.session_state["location_search_error"] = (
            "Please enter locality, city and state."
        )

        st.session_state["location_search"] = None
        st.session_state["location_result"] = None

    else:

        try:
            with st.spinner(
                "Finding the locality and discovering nearby areas..."
            ):

                resolved = resolve_location(
                    locality_value,
                    city_value,
                    state_value,
                )

            st.session_state["location_search"] = {
                "locality": locality_value,
                "city": city_value,
                "state": state_value,
            }

            st.session_state["location_result"] = resolved
            st.session_state["location_search_error"] = None

        except Exception as exc:

            st.session_state["location_search_error"] = (
                f"Location discovery failed: {exc}"
            )

            st.session_state["location_search"] = None
            st.session_state["location_result"] = None


if st.session_state["location_search_error"]:
    st.sidebar.error(st.session_state["location_search_error"])


search_query = st.session_state["location_search"]
location_result = st.session_state["location_result"]

search_locality = search_query["locality"] if search_query else ""
search_city = search_query["city"] if search_query else ""
search_state = search_query["state"] if search_query else ""


if search_query and location_result:

    nearby_count = len(location_result.get("nearby", []))

    cache_label = (
        "cached result"
        if location_result.get("cached")
        else "fresh result"
    )

    st.sidebar.caption(
        f"Discovered {nearby_count} nearby localities ({cache_label})."
    )


st.sidebar.caption(
    "Results only include rental listings currently stored in RentWise."
)

st.sidebar.divider()

st.sidebar.header("Refine Your Search")

bhk_options = sorted(
    df["bedrooms"].dropna().unique().tolist()
)

selected_bhk = st.sidebar.multiselect(
    "BHK Configuration",
    options=bhk_options,
    default=bhk_options,
)

furnishing_options = sorted(
    df["furnishing"].dropna().unique().tolist()
)

selected_furnishing = st.sidebar.multiselect(
    "Furnishing",
    options=furnishing_options,
    default=furnishing_options,
)

min_rent = int(df["monthly_rent"].min())

non_outliers = df[~df["is_rent_outlier"]]

max_rent = (
    int(non_outliers["monthly_rent"].max())
    if not non_outliers.empty
    else int(df["monthly_rent"].max())
)

max_rent = max(max_rent, min_rent + 1000)

budget = st.sidebar.slider(
    "Maximum Monthly Rent (₹)",
    min_value=min_rent,
    max_value=max_rent,
    value=max_rent,
    step=1000,
)

hide_outliers = st.sidebar.checkbox(
    "Exclude flagged rent outliers",
    value=True,
)


# --------------------------------------------------
# APPLY COMMON FILTERS
# --------------------------------------------------

base_filtered = df.copy()

if selected_bhk:
    base_filtered = base_filtered[
        base_filtered["bedrooms"].isin(selected_bhk)
    ]

if selected_furnishing:
    base_filtered = base_filtered[
        base_filtered["furnishing"].isin(selected_furnishing)
    ]

base_filtered = base_filtered[
    base_filtered["monthly_rent"] <= budget
]

if hide_outliers:
    base_filtered = base_filtered[
        ~base_filtered["is_rent_outlier"]
    ]


# --------------------------------------------------
# SEARCH RESULTS
# --------------------------------------------------

if search_query and location_result:

    exact_filtered, nearby_filtered = search_listings(
        base_filtered,
        search_locality,
        search_city,
        search_state,
        location_result.get("nearby", []),
    )

else:

    exact_filtered = base_filtered.iloc[0:0].copy()
    nearby_filtered = base_filtered.iloc[0:0].copy()


# Combined dataset for analytics
filtered = pd.concat(
    [exact_filtered, nearby_filtered]
).drop_duplicates(subset=["listing_id"])


# --------------------------------------------------
# TABS
# --------------------------------------------------

tab_explore, tab_analytics, tab_submit, tab_upload = st.tabs(
    [
        "🏆 Property Discovery",
        "📊 Market Analytics",
        "➕ Submit a Listing",
        "📤 Import CSV",
    ]
)


# --------------------------------------------------
# PROPERTY DISCOVERY
# --------------------------------------------------

with tab_explore:

    if not search_query:

        st.title("Find a Rental That Fits Your Needs")

        st.write(
            "Enter a locality, city and state in the sidebar to discover "
            "available properties and geographically nearby alternatives."
        )

        st.info(
            "RentWise discovers nearby localities geographically. "
            "Rental results depend on the listings currently in its database."
        )

    else:

        st.title(
            f"Rental Results — {search_locality}, {search_city}"
        )

        st.caption(search_state)

        city_inventory = df[
            df["city"].fillna("").str.strip().str.casefold().eq(
                search_city.casefold()
            )
            & df["state"].fillna("").str.strip().str.casefold().eq(
                search_state.casefold()
            )
        ]

        if city_inventory.empty:

            st.warning(
                f"RentWise currently has no rental listings for {search_city}, "
                f"{search_state}. Nearby geography was still discovered, "
                "but no rental inventory is available to display for this city."
            )

        # --------------------------------------------------
        # EXACT MATCHES
        # --------------------------------------------------

        st.subheader(f"Exact Matches — {search_locality}")

        if exact_filtered.empty:

            st.warning(
                f"No exact listings currently available for "
                f"{search_locality} matching your filters."
            )

        else:

            c1, c2, c3 = st.columns(3)

            c1.metric(
                "Properties Found",
                len(exact_filtered),
            )

            c2.metric(
                "Average Monthly Rent",
                f"₹{exact_filtered['monthly_rent'].mean():,.0f}",
            )

            c3.metric(
                "Best Value Score",
                f"{exact_filtered['value_score'].max():.1f}/10",
            )

            display_listings(
                exact_filtered,
                "Available Properties",
            )

        # --------------------------------------------------
        # NEARBY ALTERNATIVES
        # --------------------------------------------------

        st.divider()

        st.subheader("Nearby Alternatives")

        if nearby_filtered.empty:

            st.info(
                "No rental listings were found in the geographically discovered "
                "nearby localities for this city with the current filters."
            )

        else:

            display_listings(
                nearby_filtered,
                "Properties in Nearby Localities",
            )

        # --------------------------------------------------
        # LOCALITY MARKET COMPARISON
        # --------------------------------------------------

        st.divider()

        st.subheader("📊 Locality Market Comparison")

        st.caption(
            "Compare rental prices across the searched locality "
            "and its geographically discovered nearby areas."
        )

        if city_inventory.empty:

            st.info(
                "Locality comparison is unavailable because "
                "RentWise has no rental inventory in this city."
            )

        else:

            comparison_bhk_options = sorted(
                city_inventory["bedrooms"]
                .dropna()
                .astype(int)
                .unique()
                .tolist()
            )

            if comparison_bhk_options:

                comparison_bhk = st.selectbox(
                    "Compare BHK Configuration",
                    options=comparison_bhk_options,
                    key="locality_comparison_bhk",
                )

                nearby_names = {
                    item["name"].strip().casefold()
                    for item in location_result.get("nearby", [])
                    if item.get("name")
                }

                relevant_localities = nearby_names | {
                    search_locality.strip().casefold()
                }

                comparison_df = compare_localities(
                    df=df,
                    city=search_city,
                    state=search_state,
                    bedrooms=int(comparison_bhk),
                    min_listings=3,
                    exclude_outliers=True,
                )

                # Only show searched locality and geographically
                # discovered nearby localities.
                comparison_df = comparison_df[
                    comparison_df["locality"]
                    .fillna("")
                    .str.strip()
                    .str.casefold()
                    .isin(relevant_localities)
                ].copy()

                if comparison_df.empty:

                    st.info(
                        f"No rental records found for {comparison_bhk} BHK "
                        "properties in the searched locality or its "
                        "discovered nearby areas."
                    )

                else:

                    comparison_df["Data Reliability"] = (
                        comparison_df["sufficient_data"].map(
                            {
                                True: "Sufficient",
                                False: "Limited",
                            }
                        )
                    )

                    st.caption(
                        "Market statistics exclude flagged rent outliers. "
                        "Localities with fewer than 3 listings are marked "
                        "as having limited data."
                    )

                    fig_locality = px.bar(
                        comparison_df.sort_values(
                            "median_rent",
                            ascending=True,
                        ),
                        x="locality",
                        y="median_rent",
                        color="Data Reliability",
                        hover_data=[
                            "listing_count",
                            "median_rent_per_sqft",
                            "median_deposit",
                            "median_value_score",
                        ],
                        title=(
                            f"Median Monthly Rent by Locality "
                            f"({comparison_bhk} BHK)"
                        ),
                        labels={
                            "locality": "Locality",
                            "median_rent": "Median Monthly Rent (₹)",
                            "Data Reliability": "Sample Size",
                        },
                    )

                    st.plotly_chart(
                        fig_locality,
                        use_container_width=True,
                    )

                    st.subheader("Locality Comparison Details")

                    display_comparison = comparison_df[
                        [
                            "locality",
                            "listing_count",
                            "median_rent",
                            "average_rent",
                            "median_rent_per_sqft",
                            "median_deposit",
                            "median_value_score",
                            "Data Reliability",
                        ]
                    ].rename(
                        columns={
                            "locality": "Locality",
                            "listing_count": "Listings",
                            "median_rent": "Median Rent (₹)",
                            "average_rent": "Average Rent (₹)",
                            "median_rent_per_sqft": "Median Rent/Sqft (₹)",
                            "median_deposit": "Median Deposit (₹)",
                            "median_value_score": "Median Value Score",
                        }
                    )

                    st.dataframe(
                        display_comparison,
                        use_container_width=True,
                        hide_index=True,
                    )

            else:

                st.info(
                    "No BHK configurations are available for comparison."
                )


# --------------------------------------------------
# MARKET ANALYTICS
# --------------------------------------------------

with tab_analytics:

    if not search_query:

        st.info(
            "Search for a locality, city and state first to view rental market analytics."
        )

    elif filtered.empty:

        st.info(
            "No matching properties available for market analysis."
        )

    else:

        st.subheader(
            f"Market Analytics — {search_locality}, {search_city}"
        )

        col_a, col_b = st.columns(2)

        with col_a:

            fig_hist = px.histogram(
                filtered,
                x="monthly_rent",
                color="bedrooms",
                nbins=20,
                title="Monthly Rent Distribution by BHK",
                labels={
                    "monthly_rent": "Monthly Rent (₹)",
                    "bedrooms": "BHK",
                },
            )

            st.plotly_chart(
                fig_hist,
                use_container_width=True,
            )

        with col_b:

            fig_scatter = px.scatter(
                filtered,
                x="area_sqft",
                y="monthly_rent",
                color="value_score",
                size="bedrooms",
                hover_data=[
                    "listing_id",
                    "locality",
                    "furnishing",
                    "rent_per_sqft",
                ],
                color_continuous_scale="Tealgrn",
                title="Rent vs. Area",
                labels={
                    "area_sqft": "Area (sq.ft.)",
                    "monthly_rent": "Monthly Rent (₹)",
                    "value_score": "Score",
                },
            )

            st.plotly_chart(
                fig_scatter,
                use_container_width=True,
            )

        st.subheader("Scoring Weights")

        weights_df = pd.DataFrame(
            [
                {
                    "Feature": key.replace("_", " ").title(),
                    "Weight (%)": int(value * 100),
                }
                for key, value in DEFAULT_WEIGHTS.items()
            ]
        )

        st.table(weights_df)


# --------------------------------------------------
# LANDLORD SUBMISSION
# --------------------------------------------------

with tab_submit:

    st.subheader("Submit a Rental Listing")

    with st.form("landlord_submission_form", clear_on_submit=True):

        col1, col2 = st.columns(2)

        with col1:

            sub_locality = st.text_input(
                "Locality",
                value="",
                placeholder="Enter locality",
            )

            sub_city = st.text_input(
                "City",
                value="",
                placeholder="e.g. Bengaluru, Hyderabad, Chennai",
            )

            sub_state = st.text_input(
                "State",
                value="",
                placeholder="e.g. Karnataka, Telangana, Tamil Nadu",
            )

            sub_rent = st.number_input(
                "Monthly Rent (₹)",
                min_value=3000,
                max_value=500000,
                value=24000,
                step=500,
            )

            sub_area = st.number_input(
                "Area (sq.ft.)",
                min_value=200,
                max_value=10000,
                value=1100,
                step=50,
            )

            sub_bhk = st.selectbox(
                "Bedrooms (BHK)",
                options=[1, 2, 3, 4],
                index=1,
            )

        with col2:

            sub_furn = st.selectbox(
                "Furnishing",
                options=[
                    "Fully Furnished",
                    "Semi-Furnished",
                    "Unfurnished",
                ],
            )

            sub_deposit = st.number_input(
                "Security Deposit (₹)",
                min_value=0,
                max_value=2000000,
                value=100000,
                step=5000,
            )

            sub_type = st.selectbox(
                "Property Type",
                options=[
                    "Apartment",
                    "Gated Community Flat",
                    "Independent House",
                    "Studio",
                ],
            )

            sub_url = st.text_input(
                "Listing URL (optional)",
                value="",
            )

        submitted = st.form_submit_button(
            "Save & Score Listing",
            type="primary",
        )

        if submitted:

            if not sub_locality.strip():

                st.error("Please enter a locality.")

            elif not sub_city.strip() or not sub_state.strip():

                st.error("Please enter both city and state.")

            else:

                try:

                    record = build_landlord_listing(
                        locality=sub_locality,
                        city=sub_city,
                        state=sub_state,
                        monthly_rent=sub_rent,
                        area_sqft=int(sub_area),
                        bedrooms=int(sub_bhk),
                        furnishing=sub_furn,
                        deposit=sub_deposit,
                        property_type=sub_type,
                        listing_url=sub_url,
                    )

                    upsert_listings(
                        pd.DataFrame([record]),
                        DEFAULT_DB_PATH,
                    )

                    st.success(
                        f"Saved listing `{record['listing_id']}` to SQLite!"
                    )

                    st.rerun()

                except Exception as exc:

                    st.error(f"Could not save listing: {exc}")


# --------------------------------------------------
# CSV IMPORT
# --------------------------------------------------

with tab_upload:

    st.subheader("Import Authorized CSV Dataset")

    st.write(
        "Upload a CSV containing columns: "
        "`listing_id`, `source`, `locality`, `city`, `state`, "
        "`monthly_rent`, `area_sqft`, `bedrooms`, `furnishing`, "
        "`deposit`, `property_type`, `listing_url`, `posted_date`."
    )

    st.caption(
        "City and state are mandatory. Latitude and longitude are optional."
    )

    uploaded = st.file_uploader(
        "Choose a CSV file",
        type=["csv"],
    )

    if uploaded is not None:

        try:

            incoming = pd.read_csv(uploaded)

            validate_schema(incoming, require_location=True)

            cleaned_in = clean_listings(incoming)

            written = upsert_listings(
                cleaned_in,
                DEFAULT_DB_PATH,
            )

            st.success(
                f"Imported and persisted {written} listings into SQLite."
            )

            st.rerun()

        except Exception as exc:

            st.error(f"Could not import CSV: {exc}")
