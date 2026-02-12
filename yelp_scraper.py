#!/usr/bin/env python3
"""
Yelp Manhattan Restaurant Scraper

Collects 1,500+ unique restaurants from Manhattan across 5 cuisine types
using the Yelp Fusion API. Designed for phased execution to stay within
the 300 API calls/day rate limit.

Usage:
    python yelp_scraper.py --all                    # Scrape all 5 cuisines
    python yelp_scraper.py --cuisines chinese italian  # Scrape specific cuisines
    python yelp_scraper.py --merge-only             # Merge existing JSONs only
    python yelp_scraper.py --all --force             # Re-scrape even if JSON exists
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

load_dotenv()

YELP_API_KEY = os.getenv("YELP_API_KEY")
SEARCH_URL = "https://api.yelp.com/v3/businesses/search"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

# Cuisines to scrape
CUISINES = ["chinese", "italian", "mexican", "japanese", "indian"]

# Manhattan sub-locations to exceed the 240-offset cap per search query
MANHATTAN_LOCATIONS = [
    "Manhattan, NY",
    "Lower Manhattan, NY",
    "Upper East Side, Manhattan, NY",
    "Midtown, Manhattan, NY",
    "East Village, Manhattan, NY",
]

# Manhattan bounding box (approximate) for coordinate filtering
MANHATTAN_BOUNDS = {
    "lat_min": 40.700,
    "lat_max": 40.882,
    "lon_min": -74.020,
    "lon_max": -73.907,
}

# Yelp API pagination limits
MAX_LIMIT = 50       # Max results per API call
MAX_OFFSET = 240     # Yelp hard cap on offset
TARGET_PER_CUISINE = 300
API_CALL_WARNING = 250  # Warn when this many calls have been made

# ---------------------------------------------------------------------------
# Globals
# ---------------------------------------------------------------------------

api_call_count = 0


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def search_yelp(term, location, offset=0, limit=MAX_LIMIT):
    """Make a single Yelp Business Search API call."""
    global api_call_count

    if not YELP_API_KEY or YELP_API_KEY == "your_api_key_here":
        print("ERROR: Set your YELP_API_KEY in the .env file.")
        sys.exit(1)

    headers = {"Authorization": f"Bearer {YELP_API_KEY}"}
    params = {
        "term": f"{term} restaurants",
        "location": location,
        "limit": limit,
        "offset": offset,
        "categories": "restaurants",
    }

    api_call_count += 1
    if api_call_count >= API_CALL_WARNING:
        print(f"  WARNING: {api_call_count} API calls made — approaching 300/day limit!")

    try:
        resp = requests.get(SEARCH_URL, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.HTTPError as e:
        if resp.status_code == 429:
            print("  RATE LIMITED — daily quota exhausted. Try again tomorrow.")
            sys.exit(1)
        print(f"  HTTP error {resp.status_code}: {e}")
        return {"businesses": []}
    except requests.exceptions.RequestException as e:
        print(f"  Request error: {e}")
        return {"businesses": []}


def is_in_manhattan(business):
    """Check if a business falls within the Manhattan bounding box."""
    coords = business.get("coordinates", {})
    lat = coords.get("latitude")
    lon = coords.get("longitude")
    if lat is None or lon is None:
        return False
    return (
        MANHATTAN_BOUNDS["lat_min"] <= lat <= MANHATTAN_BOUNDS["lat_max"]
        and MANHATTAN_BOUNDS["lon_min"] <= lon <= MANHATTAN_BOUNDS["lon_max"]
    )


def format_restaurant(business, cuisine):
    """
    Transform a Yelp API business object into our DynamoDB-compatible format.
    """
    location = business.get("location", {})
    display_address = ", ".join(location.get("display_address", []))
    zip_code = location.get("zip_code", "")
    coords = business.get("coordinates", {})

    return {
        "BusinessID": business["id"],
        "Name": business.get("name", ""),
        "Address": display_address,
        "Coordinates": {
            "latitude": coords.get("latitude"),
            "longitude": coords.get("longitude"),
        },
        "NumberOfReviews": business.get("review_count", 0),
        "Rating": business.get("rating", 0),
        "ZipCode": zip_code,
        "Cuisine": cuisine.capitalize(),
        "insertedAtTimestamp": datetime.now(timezone.utc).isoformat(),
        # Additional useful fields
        "Url": business.get("url", ""),
        "ImageUrl": business.get("image_url", ""),
        "Phone": business.get("phone", ""),
        "Categories": business.get("categories", []),
        "Transactions": business.get("transactions", []),
        "Price": business.get("price", ""),
    }


def scrape_cuisine(cuisine):
    """
    Scrape restaurants for a single cuisine type across multiple
    Manhattan sub-locations. Returns a dict keyed by BusinessID.
    """
    unique = {}  # BusinessID -> restaurant record
    skipped = 0

    print(f"\n{'='*60}")
    print(f"  Scraping: {cuisine.upper()} restaurants")
    print(f"{'='*60}")

    for loc in MANHATTAN_LOCATIONS:
        if len(unique) >= TARGET_PER_CUISINE:
            break

        print(f"\n  Location: {loc}")
        for offset in range(0, MAX_OFFSET, MAX_LIMIT):
            data = search_yelp(cuisine, loc, offset=offset, limit=MAX_LIMIT)
            businesses = data.get("businesses", [])

            if not businesses:
                print(f"    offset={offset}: 0 results — moving on")
                break

            new_count = 0
            for biz in businesses:
                biz_id = biz.get("id")
                if not biz_id or biz_id in unique:
                    continue
                if not is_in_manhattan(biz):
                    skipped += 1
                    continue
                unique[biz_id] = format_restaurant(biz, cuisine)
                new_count += 1

            print(
                f"    offset={offset}: {len(businesses)} returned, "
                f"{new_count} new  (total unique: {len(unique)})"
            )

            # Brief pause to be polite to the API
            time.sleep(0.3)

            if len(unique) >= TARGET_PER_CUISINE:
                break

    print(f"\n  DONE — {cuisine}: {len(unique)} unique restaurants "
          f"({skipped} skipped as outside Manhattan)")
    return unique


def save_cuisine(cuisine, restaurants):
    """Save a cuisine's restaurants to its JSON file."""
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, f"{cuisine}.json")
    with open(path, "w") as f:
        json.dump(list(restaurants.values()), f, indent=2)
    print(f"  Saved {len(restaurants)} restaurants to {path}")


def load_cuisine(cuisine):
    """Load previously scraped cuisine data from JSON."""
    path = os.path.join(DATA_DIR, f"{cuisine}.json")
    if not os.path.exists(path):
        return {}
    with open(path, "r") as f:
        items = json.load(f)
    return {item["BusinessID"]: item for item in items}


def merge_all():
    """Merge all per-cuisine JSONs into a single deduplicated file."""
    all_restaurants = {}
    for cuisine in CUISINES:
        data = load_cuisine(cuisine)
        for biz_id, record in data.items():
            if biz_id not in all_restaurants:
                all_restaurants[biz_id] = record
    path = os.path.join(DATA_DIR, "all_restaurants.json")
    with open(path, "w") as f:
        json.dump(list(all_restaurants.values()), f, indent=2)
    print(f"\nMerged {len(all_restaurants)} unique restaurants across all "
          f"cuisines into {path}")
    return all_restaurants


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Scrape Manhattan restaurants from Yelp Fusion API"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--all", action="store_true",
        help="Scrape all 5 cuisines"
    )
    group.add_argument(
        "--cuisines", nargs="+", choices=CUISINES,
        help="Scrape specific cuisine(s)"
    )
    group.add_argument(
        "--merge-only", action="store_true",
        help="Only merge existing per-cuisine JSONs into all_restaurants.json"
    )
    parser.add_argument(
        "--force", action="store_true",
        help="Re-scrape even if the cuisine JSON already exists"
    )
    return parser.parse_args()


def main():
    args = parse_args()

    if args.merge_only:
        merge_all()
        return

    cuisines_to_scrape = CUISINES if args.all else args.cuisines

    print(f"Cuisines to scrape: {', '.join(c.upper() for c in cuisines_to_scrape)}")
    print(f"Target per cuisine: {TARGET_PER_CUISINE}")
    print(f"Data directory: {DATA_DIR}")

    for cuisine in cuisines_to_scrape:
        existing = load_cuisine(cuisine)
        if existing and not args.force:
            print(f"\n  SKIP {cuisine} — already have {len(existing)} restaurants "
                  f"(use --force to re-scrape)")
            continue

        restaurants = scrape_cuisine(cuisine)
        save_cuisine(cuisine, restaurants)

    print(f"\nTotal API calls this session: {api_call_count}")

    # Auto-merge after scraping
    merge_all()


if __name__ == "__main__":
    main()
