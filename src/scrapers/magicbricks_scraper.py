import asyncio
import json
import re
from difflib import SequenceMatcher
from collections import defaultdict
from pathlib import Path

from playwright.async_api import async_playwright

OUTPUT_FILE = (
    Path(__file__).resolve().parents[2]
    / "magicbricks_extracted_listings.json"
)

HOMEPAGE_URL = "https://www.magicbricks.com/"
MAX_SCROLL_ROUNDS = 12
STABLE_ROUNDS_LIMIT = 3
SCROLL_WAIT_MS = 1500
MAX_REVIEW_RENT = 1_000_000
MAX_REVIEW_AREA = 5_000


def get_user_input():
    print("\n========== RENTWISE MAGICBRICKS SCRAPER ==========")
    city = input("\nEnter city: ").strip()
    locality = input("Enter locality: ").strip()

    while True:
        bhk_input = input(
            "Enter BHK preference (e.g. 1 or 2 or 1,2,3): "
        ).strip()

        try:
            bhk = sorted(
                set(
                    int(value.strip())
                    for value in bhk_input.split(",")
                )
            )

            if not bhk:
                raise ValueError

            if any(value not in range(1, 6) for value in bhk):
                raise ValueError

            break

        except ValueError:
            print("Enter valid BHK values: 1, 2, 3, 4 or 5.")

    if not city or not locality:
        raise ValueError("City and locality cannot be empty.")

    print("\nSearch configuration:")
    print("City:", city)
    print("Locality:", locality)
    print("BHK:", bhk)

    return city, locality, bhk


def normalize_text(value):
    if not value:
        return ""

    return re.sub(r"\s+", " ", str(value)).strip().lower()


def clean_text(value):
    if not value:
        return None

    return re.sub(r"\s+", " ", str(value)).strip()


async def select_rent_tab(page):
    rent_tab = page.locator("#tabRENT")

    if await rent_tab.count() != 1:
        raise ValueError("Rent tab #tabRENT not found.")

    for attempt in range(1, 4):
        class_name = await rent_tab.get_attribute("class") or ""

        if "active" in class_name.lower():
            print("Rent tab already selected.")
            break

        print(f"Selecting Rent: attempt {attempt}/3")
        await rent_tab.scroll_into_view_if_needed()

        box = await rent_tab.bounding_box()

        if not box:
            raise ValueError("Could not locate Rent tab.")

        await page.mouse.click(
            box["x"] + box["width"] / 2,
            box["y"] + box["height"] / 2
        )

        try:
            await page.wait_for_function(
                """() => {
                    const tab = document.querySelector('#tabRENT');
                    return !!tab &&
                        (tab.className || '')
                        .toLowerCase()
                        .includes('active');
                }""",
                timeout=5000
            )
        except Exception:
            pass

        class_name = await rent_tab.get_attribute("class") or ""

        if "active" in class_name.lower():
            print("Rent successfully selected.")
            break

    else:
        raise ValueError("Could not activate Rent tab.")

    try:
        await page.locator("#keyword").wait_for(
            state="visible",
            timeout=10000
        )
    except Exception as error:
        raise ValueError(
            "Rent tab is active, but the location field did not load."
        ) from error


async def click_existing_city_chip(page):
    """Poll for and clear a preselected city chip, if one exists."""

    print("\n========== EXISTING CITY CHIP ==========")

    rent_tab = page.locator("#tabRENT")

    if await rent_tab.count() != 1:
        raise ValueError(
            "Cannot verify Rent tab: #tabRENT not found."
        )

    class_name = await rent_tab.get_attribute("class") or ""

    if "active" not in class_name.lower():
        raise ValueError(
            "Rent tab is not active; refusing to inspect city selection."
        )

    keyword = page.locator("#keyword")

    try:
        await keyword.wait_for(
            state="visible",
            timeout=10000
        )

        await page.wait_for_function(
            """() => {
                const input = document.querySelector('#keyword');

                return (
                    !!input &&
                    !input.disabled &&
                    input.getClientRects().length > 0
                );
            }""",
            timeout=10000
        )

    except Exception as error:
        raise ValueError(
            "Location search field did not become ready."
        ) from error

    chips = page.locator(
        'div.mb-search__tag-close[data-text][data-id]'
    )

    timeout_ms = 10000
    interval_ms = 500
    elapsed_ms = 0
    count = 0

    print("Polling for a selected city chip...")

    while elapsed_ms <= timeout_ms:
        count = await chips.count()

        if count:
            break

        await page.wait_for_timeout(interval_ms)
        elapsed_ms += interval_ms

    print("City chip elements found:", count)
    print(
        "Chip detection wait (ms):",
        min(elapsed_ms, timeout_ms)
    )

    if count == 0:
        diagnostic = await page.evaluate(
            """() => ({
                url: location.href,

                rentTabClass:
                    document.querySelector('#tabRENT')?.className ?? null,

                activeTabText:
                    document.querySelector(
                        '.mb-search__tab__item.active'
                    )?.innerText?.trim() ?? null,

                closeElements: Array.from(
                    document.querySelectorAll('.mb-search__tag-close')
                ).map(el => ({
                    html: el.outerHTML,
                    visible: !!el.getClientRects().length
                })),

                keyword: (() => {
                    const el = document.querySelector('#keyword');

                    return el ? {
                        html: el.outerHTML,
                        visible: !!el.getClientRects().length,
                        disabled: el.disabled,
                        value: el.value
                    } : null;
                })(),

                selectedCity:
                    document.querySelector('#homeSearchTxt')?.value ?? null,

                selectedCityId:
                    document.querySelector('#homeSearchValues')?.value ?? null,

                frames: Array.from(
                    document.querySelectorAll('iframe')
                ).map(frame => ({
                    src: frame.src,
                    title: frame.title
                }))
            })"""
        )

        print(
            "DOM diagnostic:",
            json.dumps(diagnostic, indent=2)
        )

        await page.screenshot(
            path="city_chip_not_found.png",
            full_page=True
        )

        selected_city = normalize_text(
            diagnostic.get("selectedCity")
        )

        selected_city_id = normalize_text(
            diagnostic.get("selectedCityId")
        )

        if selected_city or selected_city_id:
            raise ValueError(
                "No city chip appeared within 10 seconds, but hidden "
                "selected-city fields are populated. Refusing to "
                "continue with an unverified city."
            )

        print(
            "No preselected city detected. "
            "Continuing with a fresh city search."
        )

        return False

    selected = []

    for index in range(count):
        chip = chips.nth(index)

        selected.append({
            "locator": chip,
            "name": await chip.get_attribute("data-text"),
            "id": await chip.get_attribute("data-id")
        })

    print(
        "Detected selected city chips:",
        [
            (item["name"], item["id"])
            for item in selected
        ]
    )

    city_chip = next(
        (item for item in selected if item["name"]),
        selected[0]
    )

    chip = city_chip["locator"]
    city_name = city_chip["name"]

    await chip.scroll_into_view_if_needed()

    await chip.click(
        force=True,
        timeout=10000
    )

    try:
        await page.wait_for_function(
            """(oldName) => !Array.from(
                document.querySelectorAll(
                    'div.mb-search__tag-close[data-text][data-id]'
                )
            ).some(
                el => (el.getAttribute('data-text') || '') === oldName
            )""",
            arg=city_name,
            timeout=5000
        )
    except Exception:
        pass

    remaining = page.locator(
        'div.mb-search__tag-close[data-text][data-id]'
    )

    remaining_names = [
        await remaining.nth(index).get_attribute("data-text")
        for index in range(await remaining.count())
    ]

    print("City chips remaining after click:", remaining_names)

    if city_name in remaining_names:
        await page.screenshot(
            path="city_chip_click_unverified.png",
            full_page=True
        )

        raise ValueError(
            f"Click did not remove preselected city chip '{city_name}'."
        )

    print("Successfully cleared preselected city:", city_name)

    return True


async def type_location(page, value):
    """Type and verify a city/locality, clearing and retrying on mismatch."""

    location_input = page.locator("#keyword")

    if await location_input.count() != 1:
        raise ValueError("Location input #keyword not found.")

    max_attempts = 3

    for attempt in range(1, max_attempts + 1):

        print(
            f"\nTyping location: {value} "
            f"(attempt {attempt}/{max_attempts})"
        )

        await location_input.click()
        await location_input.press("Control+A")
        await location_input.press("Backspace")

        await page.wait_for_timeout(500)

        for character in value:
            await location_input.press(character)
            await page.wait_for_timeout(250)

        await page.wait_for_timeout(2000)

        actual_value = await location_input.input_value()

        print("Expected:", value)
        print("Actually typed:", actual_value)

        if normalize_text(actual_value) == normalize_text(value):
            print("Location input verified successfully.")
            return

        print(
            "WARNING: Input mismatch detected. "
            "Clearing and retrying..."
        )

        await location_input.click()
        await location_input.press("Control+A")
        await location_input.press("Backspace")

        await page.wait_for_timeout(1000)

    raise ValueError(
        f"Could not correctly enter '{value}' "
        f"after {max_attempts} attempts."
    )


async def get_autocomplete_suggestions(page):
    suggestions = page.locator(
        "#serachSuggest .mb-search__auto-suggest__item"
    )

    await page.wait_for_timeout(1000)

    count = await suggestions.count()
    results = []

    for index in range(count):
        item = suggestions.nth(index)

        text = (await item.inner_text()).strip()
        onclick = await item.get_attribute("onclick") or ""

        results.append({
            "index": index,
            "text": text,
            "onclick": onclick
        })

    return results


def normalize_location(value):
    """Normalize punctuation, whitespace and case."""

    if not value:
        return ""

    return re.sub(
        r"[^a-z0-9]",
        "",
        str(value).lower()
    )


def similarity_score(first, second):
    return SequenceMatcher(
        None,
        normalize_location(first),
        normalize_location(second)
    ).ratio()


def choose_autocomplete_match(
    suggestions,
    requested_value,
    location_type
):
    """
    Matching priority:
    1. Exact match.
    2. Normalized match.
    3. Fuzzy suggestions requiring manual confirmation.

    Fuzzy matches are never automatically selected.
    """

    candidates = [
        item
        for item in suggestions
        if re.search(
            rf"\b{re.escape(location_type)}\b",
            item["onclick"],
            re.IGNORECASE
        )
    ]

    if not candidates:
        raise ValueError(
            f"No {location_type} autocomplete results found."
        )

    # LEVEL 1: Exact match.
    exact = [
        item
        for item in candidates
        if item["text"].strip().casefold()
        == requested_value.strip().casefold()
    ]

    if len(exact) == 1:
        print("Exact autocomplete match:", exact[0]["text"])
        return exact[0]

    if len(exact) > 1:
        raise ValueError(
            "Multiple exact autocomplete matches found. "
            "Refusing automatic selection."
        )

    # LEVEL 2: Normalized match.
    normalized = [
        item
        for item in candidates
        if normalize_location(item["text"])
        == normalize_location(requested_value)
    ]

    if len(normalized) == 1:
        print(
            "Normalized autocomplete match:",
            normalized[0]["text"]
        )
        return normalized[0]

    if len(normalized) > 1:
        raise ValueError(
            "Multiple normalized autocomplete matches found. "
            "Refusing automatic selection."
        )

    # LEVEL 3: Fuzzy candidates.
    ranked = []

    for item in candidates:
        score = similarity_score(
            requested_value,
            item["text"]
        )

        if score >= 0.60:
            ranked.append({
                "item": item,
                "score": score
            })

    ranked.sort(
        key=lambda candidate: candidate["score"],
        reverse=True
    )

    if not ranked:
        raise ValueError(
            f"No sufficiently similar {location_type} result "
            f"found for '{requested_value}'."
        )

    print("\nNo exact or normalized match found.")
    print("Review these autocomplete candidates:")

    for index, candidate in enumerate(ranked[:5], start=1):
        print(
            f"{index}. {candidate['item']['text']} "
            f"({candidate['score'] * 100:.1f}% similarity)"
        )

    print("0. Cancel")

    while True:
        choice = input(
            "Select the correct location number: "
        ).strip()

        if choice == "0":
            raise ValueError(
                "Autocomplete selection cancelled by user."
            )

        if choice.isdigit():
            selected_index = int(choice)

            if 1 <= selected_index <= min(len(ranked), 5):
                selected = ranked[selected_index - 1]["item"]

                print(
                    "Manually confirmed:",
                    selected["text"]
                )

                return selected

        print("Invalid choice. Select one of the displayed numbers.")


async def select_city(page, city):
    print("\n========== CITY SELECTION ==========")

    await click_existing_city_chip(page)
    await type_location(page, city)

    suggestions = await get_autocomplete_suggestions(page)

    print("\nCity autocomplete suggestions:")

    for item in suggestions:
        print(item["text"], "|", item["onclick"])

    selected = choose_autocomplete_match(
        suggestions,
        city,
        "city"
    )

    suggestion = page.locator(
        "#serachSuggest .mb-search__auto-suggest__item"
    ).nth(selected["index"])

    print("Selecting city:", selected["text"])

    await suggestion.click()
    await page.wait_for_timeout(1500)

    city_field = page.locator("#homeSearchTxt")

    if await city_field.count() != 1:
        raise ValueError("City verification field not found.")

    actual_city = await city_field.get_attribute("value")

    print("Requested city:", city)
    print("Selected autocomplete city:", selected["text"])
    print("Actual selected city:", actual_city)

    if normalize_location(actual_city) != normalize_location(
        selected["text"]
    ):
        raise ValueError(
            f"City selection verification failed. "
            f"Expected '{selected['text']}', received '{actual_city}'."
        )

    if selected["text"].strip().casefold() != city.strip().casefold():
        print(
            "Confirmed alternative city selected:",
            selected["text"]
        )

    print("City successfully selected and verified.")


async def select_locality(page, city, locality):
    print("\n========== LOCALITY SELECTION ==========")

    await type_location(page, locality)

    suggestions = await get_autocomplete_suggestions(page)

    print("\nLocality autocomplete suggestions:")

    for item in suggestions:
        print(item["text"], "|", item["onclick"])

    expected = f"{locality}, {city}"

    selected = choose_autocomplete_match(
        suggestions,
        expected,
        "locality"
    )

    selected_parts = [
        part.strip()
        for part in selected["text"].split(",")
    ]

    if (
        len(selected_parts) < 2
        or normalize_location(selected_parts[-1])
        != normalize_location(city)
    ):
        raise ValueError(
            f"Selected locality '{selected['text']}' does not "
            f"explicitly identify requested city '{city}'. "
            "Refusing selection."
        )

    suggestion = page.locator(
        "#serachSuggest .mb-search__auto-suggest__item"
    ).nth(selected["index"])

    print("Selecting locality:", selected["text"])

    await suggestion.click()
    await page.wait_for_timeout(1500)

    actual_city = await page.locator(
        "#homeSearchTxt"
    ).get_attribute("value")

    actual_locality = await page.locator(
        "#homeSearchLocTxt"
    ).get_attribute("value")

    print("\nLocation verification:")
    print("City:", actual_city)
    print("Requested locality:", locality)
    print("Selected autocomplete locality:", selected["text"])
    print("Actual locality:", actual_locality)

    if normalize_location(actual_city) != normalize_location(city):
        raise ValueError(
            f"Wrong city selected. Expected '{city}', "
            f"received '{actual_city}'."
        )

    selected_locality_name = selected_parts[0]

    if normalize_location(actual_locality) != normalize_location(
        selected_locality_name
    ):
        raise ValueError(
            f"Locality selection verification failed. "
            f"Expected '{selected_locality_name}', "
            f"received '{actual_locality}'."
        )

    print("City and locality verified.")


async def click_search(page):
    active_tab = page.locator(
        "div.mb-search__tab__item.active"
    )

    active_text = normalize_text(
        await active_tab.inner_text()
    )

    if active_text != "rent":
        raise ValueError("Rent tab is not active.")

    city_value = await page.locator(
        "#homeSearchTxt"
    ).get_attribute("value")

    if not city_value:
        raise ValueError("City selection is missing.")

    print("\nClicking Search...")

    await page.locator("div.mb-search__btn").click()

    try:
        await page.wait_for_load_state(
            "domcontentloaded",
            timeout=30000
        )
    except Exception:
        pass

    await page.wait_for_timeout(7000)

    print("Results URL:", page.url)
    print("Page title:", await page.title())


async def select_bhk_filters(page, requested_bhk):
    requested_bhk = sorted(
        set(int(value) for value in requested_bhk)
    )

    if not requested_bhk:
        raise ValueError("No BHK preference supplied.")

    if any(value not in range(1, 6) for value in requested_bhk):
        raise ValueError("BHK must be between 1 and 5.")

    print("\nRequested BHK:", requested_bhk)

    component = page.locator(
        ".filter__component.topBhk"
    )

    if await component.count() != 1:
        raise ValueError("BHK filter component not found.")

    await component.locator(
        ".filter__component__title"
    ).click()

    await page.wait_for_timeout(700)

    checkboxes = component.locator(
        "input[name='bhk'][type='checkbox']"
    )

    discovered = {}

    for index in range(await checkboxes.count()):
        checkbox = checkboxes.nth(index)

        checkbox_id = await checkbox.get_attribute("id")

        if not checkbox_id:
            continue

        label = component.locator(
            f"label[for='{checkbox_id}']"
        )

        if await label.count() == 0:
            continue

        label_text = (await label.inner_text()).strip()

        match = re.fullmatch(
            r"(\d+)\s*BHK",
            label_text,
            re.IGNORECASE
        )

        if match:
            bedroom = int(match.group(1))

            discovered[bedroom] = {
                "checkbox": checkbox,
                "label": label
            }

    missing = [
        bedroom
        for bedroom in requested_bhk
        if bedroom not in discovered
    ]

    if missing:
        raise ValueError(f"BHK options unavailable: {missing}")

    for bedroom, details in discovered.items():
        checkbox = details["checkbox"]
        label = details["label"]

        should_be_checked = bedroom in requested_bhk
        currently_checked = await checkbox.is_checked()

        if currently_checked != should_be_checked:
            await label.click()
            await page.wait_for_timeout(400)

        actual = await checkbox.is_checked()

        if actual != should_be_checked:
            raise ValueError(f"Failed to select {bedroom} BHK.")

    print("\nFinal BHK selection:")

    for bedroom, details in discovered.items():
        print(
            f"{bedroom} BHK:",
            await details["checkbox"].is_checked()
        )

    done_button = component.locator(
        ".filter__component__cta-done"
    )

    if await done_button.count() != 1:
        raise ValueError("BHK Done button not found.")

    await done_button.click()
    await page.wait_for_timeout(5000)

    print("BHK filters applied.")


def extract_price(text):
    if not text:
        return None

    match = re.search(
        r"₹\s*([\d,]+(?:\.\d+)?)\s*(Lac|Lakh|Lakhs|Cr|Crore)?",
        text,
        re.IGNORECASE
    )

    if not match:
        return None

    amount = float(match.group(1).replace(",", ""))
    unit = (match.group(2) or "").lower()

    if unit in ("lac", "lakh", "lakhs"):
        amount *= 100000

    elif unit in ("cr", "crore"):
        amount *= 10000000

    return int(amount)


def extract_title_location(title, city):
    if not title:
        return {
            "title_location_raw": None,
            "actual_locality": None,
            "locality_parse_status": "unparsed"
        }

    pattern = (
        r"\bfor\s+Rent\s+in\s+(.+?)\s+"
        + re.escape(city)
        + r"\s*$"
    )

    match = re.search(
        pattern,
        title,
        re.IGNORECASE
    )

    if not match:
        return {
            "title_location_raw": None,
            "actual_locality": None,
            "locality_parse_status": "unparsed"
        }

    raw_location = clean_text(match.group(1))

    if not raw_location:
        return {
            "title_location_raw": None,
            "actual_locality": None,
            "locality_parse_status": "unparsed"
        }

    if "," not in raw_location:
        return {
            "title_location_raw": raw_location,
            "actual_locality": raw_location,
            "locality_parse_status": "single_label_unverified"
        }

    return {
        "title_location_raw": raw_location,
        "actual_locality": None,
        "locality_parse_status": "compound_location_unverified"
    }


def apply_locality_comparison(records, search_locality):
    for record in records:
        raw_location = record.get("title_location_raw")

        if not raw_location:
            record["locality_match_status"] = "unknown"
            record["locality_scope"] = "needs_location_resolution"

        elif normalize_text(raw_location) == normalize_text(search_locality):
            record["locality_match_status"] = "exact_text_match"
            record["locality_scope"] = "exact_text_match"

        elif (
            record.get("locality_parse_status")
            == "single_label_unverified"
        ):
            record["locality_match_status"] = (
                "different_from_search_locality"
            )
            record["locality_scope"] = (
                "needs_geographic_resolution"
            )

        else:
            record["locality_match_status"] = (
                "compound_location_unresolved"
            )
            record["locality_scope"] = (
                "needs_geographic_resolution"
            )

    return records


def build_duplicate_key(record):
    return (
        normalize_text(record.get("title")),
        record.get("rent"),
        record.get("area_sqft"),
        normalize_text(record.get("society_name"))
    )


def validate_records(records):
    duplicate_groups = defaultdict(list)

    for index, record in enumerate(records):
        key = build_duplicate_key(record)

        if key[0] and key[1] is not None and key[2] is not None:
            duplicate_groups[key].append(index)

    duplicate_indexes = set()

    for indexes in duplicate_groups.values():
        if len(indexes) > 1:
            duplicate_indexes.update(indexes)

    for index, record in enumerate(records):
        flags = []

        rent = record.get("rent")
        area = record.get("area_sqft")

        if rent is None:
            flags.append("missing_rent")

        elif rent <= 0:
            flags.append("invalid_rent")

        elif rent > MAX_REVIEW_RENT:
            flags.append("extreme_rent_review")

        if area is None:
            flags.append("missing_area")

        elif area <= 0:
            flags.append("invalid_area")

        elif area > MAX_REVIEW_AREA:
            flags.append("extreme_area_review")

        if record.get("bedrooms") is None:
            flags.append("missing_bedrooms")

        if not record.get("title_location_raw"):
            flags.append("title_location_unavailable")

        if (
            record.get("locality_parse_status")
            == "compound_location_unverified"
        ):
            flags.append("compound_location_needs_resolution")

        if (
            record.get("locality_match_status")
            == "different_from_search_locality"
        ):
            flags.append("location_differs_from_search")

        if index in duplicate_indexes:
            flags.append("possible_duplicate")

        record["validation_flags"] = flags

        record["validation_status"] = (
            "review" if flags else "valid"
        )

    return records


def extract_listing_data(card_data, city, locality, index):
    text = re.sub(
        r"\s+",
        " ",
        card_data["text"]
    ).strip()

    title = card_data.get("title")

    if not title:
        title_match = re.search(
            r"(\d+)\s*BHK\s+(.+?)\s+for Rent in\s+([^|]+)",
            text,
            re.IGNORECASE
        )

        title = (
            title_match.group(0).strip()
            if title_match else None
        )

    bedrooms = None
    property_type = None

    if title:
        title_match = re.search(
            r"(\d+)\s*BHK\s+(.+?)\s+for Rent",
            title,
            re.IGNORECASE
        )

        if title_match:
            bedrooms = int(title_match.group(1))
            property_type = title_match.group(2).strip()

    location_data = extract_title_location(title, city)

    area_match = re.search(
        r"(CARPET AREA|SUPER AREA|BUILT.?UP AREA)\s+"
        r"([\d,]+)\s*sqft",
        text,
        re.IGNORECASE
    )

    area_type = None
    area_sqft = None

    if area_match:
        area_type = area_match.group(1).upper()

        area_sqft = int(
            area_match.group(2).replace(",", "")
        )

    furnishing_match = re.search(
        r"FURNISHING\s+([A-Za-z-]+)",
        text,
        re.IGNORECASE
    )

    bathroom_match = re.search(
        r"BATHROOM\s+(\d+)",
        text,
        re.IGNORECASE
    )

    tenant_match = re.search(
        r"TENANT PREFERRED\s+(.+?)\s+AVAILABILITY",
        text,
        re.IGNORECASE
    )

    availability_match = re.search(
        r"AVAILABILITY\s+(.+?)(?=\s+(?:CARPET AREA|SUPER AREA|"
        r"BUILT.?UP AREA|FLOOR|FACING|BATHROOM|BALCONY|"
        r"OWNERSHIP|DIMENSIONS)|$)",
        text,
        re.IGNORECASE
    )

    posted_match = re.search(
        r"Posted:\s*(Today|Yesterday|\d+\s+days?\s+ago)",
        text,
        re.IGNORECASE
    )

    return {
        "source_card_number": index,
        "title": title,
        "bedrooms": bedrooms,
        "property_type": property_type,
        "city": city,
        "search_locality": locality,
        "title_location_raw": location_data["title_location_raw"],
        "actual_locality": location_data["actual_locality"],
        "locality_parse_status": location_data["locality_parse_status"],
        "locality_match_status": None,
        "locality_scope": None,
        "rent": extract_price(card_data["estimate"]),
        "area_sqft": area_sqft,
        "area_type": area_type,
        "furnishing": (
            furnishing_match.group(1)
            if furnishing_match else None
        ),
        "bathrooms": (
            int(bathroom_match.group(1))
            if bathroom_match else None
        ),
        "tenant_preference": (
            tenant_match.group(1).strip()
            if tenant_match else None
        ),
        "availability": (
            availability_match.group(1).strip()
            if availability_match else None
        ),
        "posted_date": (
            posted_match.group(1)
            if posted_match else None
        ),
        "society_name": card_data["society_name"],
        "listing_url": None,
        "security_deposit": None,
        "source": "MagicBricks",
        "validation_status": None,
        "validation_flags": []
    }


async def extract_card(card, city, locality, index):
    text = (await card.inner_text()).strip()

    title_element = card.locator(
        "h2.mb-srp__card--title"
    )

    title = None

    if await title_element.count() > 0:
        title = (
            await title_element.first.inner_text()
        ).strip()

    estimate_element = card.locator(
        ".mb-srp__card__estimate"
    )

    estimate = ""

    if await estimate_element.count() > 0:
        estimate = (
            await estimate_element.first.inner_text()
        ).strip()

    society_element = card.locator(
        "a.mb-srp__card__society--name"
    )

    society_name = None

    if await society_element.count() > 0:
        society_name = (
            await society_element.first.inner_text()
        ).strip()

    return extract_listing_data(
        {
            "text": text,
            "title": title,
            "estimate": estimate,
            "society_name": society_name
        },
        city,
        locality,
        index
    )


async def scroll_to_load_listings(page):
    cards = page.locator(
        ".mb-srp__list .mb-srp__card"
    )

    await cards.first.wait_for(
        state="visible",
        timeout=30000
    )

    previous_count = await cards.count()
    stable_rounds = 0

    print("\nStarting controlled scrolling...")
    print("Initial cards:", previous_count)

    for round_number in range(1, MAX_SCROLL_ROUNDS + 1):
        await page.evaluate(
            """() => {
                window.scrollBy({
                    top: Math.floor(window.innerHeight * 0.8),
                    behavior: "instant"
                });
            }"""
        )

        await page.wait_for_timeout(SCROLL_WAIT_MS)

        current_count = await cards.count()
        new_cards = current_count - previous_count

        print(
            f"Round {round_number}/{MAX_SCROLL_ROUNDS} | "
            f"Cards: {current_count} | "
            f"New cards: {max(new_cards, 0)}"
        )

        if current_count <= previous_count:
            stable_rounds += 1
        else:
            stable_rounds = 0

        previous_count = current_count

        if stable_rounds >= STABLE_ROUNDS_LIMIT:
            print("Stopping: no new cards loaded.")
            break

    await page.wait_for_timeout(1000)

    final_count = await cards.count()

    print("Scrolling completed. Total cards:", final_count)

    await page.evaluate(
        "() => window.scrollTo(0, 0)"
    )

    return final_count


async def inspect_listing_cards(
    page,
    city,
    locality,
    requested_bhk
):
    await scroll_to_load_listings(page)

    cards = page.locator(
        ".mb-srp__list .mb-srp__card"
    )

    card_count = await cards.count()

    print(f"\nExtracting {card_count} cards...")

    records = []
    seen_cards = set()

    for index in range(card_count):
        card = cards.nth(index)

        card_text = normalize_text(
            await card.inner_text()
        )

        if card_text in seen_cards:
            continue

        seen_cards.add(card_text)

        record = await extract_card(
            card,
            city,
            locality,
            index + 1
        )

        if record["bedrooms"] not in requested_bhk:
            print("Skipping non-matching BHK:", record["title"])
            continue

        records.append(record)

        print(
            f"Extracted {len(records)}: "
            f"{record['title']} | Rent: {record['rent']}"
        )

    records = apply_locality_comparison(
        records,
        locality
    )

    records = validate_records(records)

    with open(
        OUTPUT_FILE,
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(
            records,
            file,
            indent=4,
            ensure_ascii=False
        )

    print("\n========== EXTRACTION SUMMARY ==========")
    print("City:", city)
    print("Locality:", locality)
    print("Requested BHK:", requested_bhk)
    print("Total extracted:", len(records))

    for bedroom in requested_bhk:
        count = sum(
            record["bedrooms"] == bedroom
            for record in records
        )

        print(f"{bedroom} BHK listings: {count}")

    print(
        "Records requiring review:",
        sum(
            record["validation_status"] == "review"
            for record in records
        )
    )

    print("\nJSON saved to:")
    print(OUTPUT_FILE.resolve())

    return records


async def inspect_magicbricks(city, locality, bhk):
    playwright = None
    browser = None

    requested_bhk = sorted(
        set(int(value) for value in bhk)
    )

    if not city.strip() or not locality.strip():
        raise ValueError("City and locality are required.")

    if not requested_bhk:
        raise ValueError("At least one BHK preference is required.")

    if any(value not in range(1, 6) for value in requested_bhk):
        raise ValueError("BHK values must be between 1 and 5.")

    try:
        playwright = await async_playwright().start()

        browser = await playwright.chromium.launch(
            headless=False
        )

        page = await browser.new_page(
            viewport={
                "width": 1440,
                "height": 1000
            }
        )

        print("\nOpening MagicBricks...")

        await page.goto(
            HOMEPAGE_URL,
            wait_until="domcontentloaded",
            timeout=60000
        )

        await page.wait_for_timeout(3000)

        # 1. Select Rent.
        await select_rent_tab(page)

        # 2. Clear preselected city and select requested city.
        await select_city(page, city)

        # 3. Select locality.
        await select_locality(
            page,
            city,
            locality
        )

        # 4. Search.
        await click_search(page)

        # 5. Apply requested BHK filters.
        await select_bhk_filters(
            page,
            requested_bhk
        )

        # 6. Extract listings.
        records = await inspect_listing_cards(
            page,
            city,
            locality,
            requested_bhk
        )

        print("\nSCRAPING COMPLETED")
        print("City:", city)
        print("Locality:", locality)
        print("BHK:", requested_bhk)
        print("Listings extracted:", len(records))

        await page.pause()

        return records

    except Exception as error:
        print("\nSCRAPER ERROR:")
        print(error)
        raise

    finally:
        if browser:
            await browser.close()

        if playwright:
            await playwright.stop()


if __name__ == "__main__":
    city, locality, bhk = get_user_input()

    asyncio.run(
        inspect_magicbricks(
            city=city,
            locality=locality,
            bhk=bhk
        )
    )