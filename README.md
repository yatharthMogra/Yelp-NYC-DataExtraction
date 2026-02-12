# Yelp Restaurant Data - Documentation

## Overview

This dataset contains **1,549 unique Manhattan restaurants** scraped from the Yelp Fusion API across 5 cuisine types. It was collected for a restaurant recommendation system as part of CC Spring 2026 Assignment 1.

## Data Source

- **API**: Yelp Fusion API (`/v3/businesses/search`)
- **Location**: Manhattan, New York
- **Collection Date**: February 12, 2026
- **Sub-locations queried** (to exceed Yelp's 240-result offset cap):
  - Manhattan, NY
  - Lower Manhattan, NY
  - Upper East Side, Manhattan, NY
  - Midtown, Manhattan, NY
  - East Village, Manhattan, NY

## Restaurant Counts

| Cuisine  | Count |
|----------|-------|
| Indian   | 324   |
| Chinese  | 316   |
| Mexican  | 309   |
| Italian  | 303   |
| Japanese | 297   |
| **Total (deduplicated)** | **1,549** |

30 restaurants appeared across multiple cuisine searches (e.g., a ramen spot in both Chinese and Japanese). These are stored once in the merged file; the `Cuisine` field reflects the first search they were found in. The `Categories` field from Yelp contains all granular tags regardless.

## File Structure

```
data/
  chinese.json          # 316 restaurants
  italian.json          # 303 restaurants
  mexican.json          # 316 restaurants
  japanese.json         # 311 restaurants
  indian.json           # 333 restaurants
  all_restaurants.json  # 1,549 unique (merged + deduplicated by BusinessID)
```

## Record Schema

Each restaurant record has the following fields:

| Field               | Type             | Description                                      | Example                        |
|---------------------|------------------|--------------------------------------------------|--------------------------------|
| `BusinessID`        | String           | Unique Yelp business ID (primary key for DynamoDB)| `"XsXLVWr1UZWVhKThNvNiaA"` |
| `Name`              | String           | Restaurant name                                  | `"Blue Willow"`                |
| `Address`           | String           | Full display address                             | `"40 W 56th St, New York, NY 10019"` |
| `Coordinates`       | Object           | `{ "latitude": 40.76, "longitude": -73.97 }`    | See example                    |
| `NumberOfReviews`   | Integer          | Total review count on Yelp                       | `1506`                         |
| `Rating`            | Float            | Yelp star rating (1.0 - 5.0)                     | `4.4`                          |
| `ZipCode`           | String           | ZIP code                                         | `"10019"`                      |
| `Cuisine`           | String           | Broad cuisine type (from our search term)        | `"Chinese"`                    |
| `insertedAtTimestamp` | String (ISO 8601) | When the record was scraped                    | `"2026-02-12T20:46:49.818117+00:00"` |
| `Url`               | String           | Yelp business page URL                           | `"https://www.yelp.com/biz/..."` |
| `ImageUrl`          | String           | Primary photo URL                                | `"https://s3-media0.fl.yelpcdn.com/..."` |
| `Phone`             | String           | Phone number                                     | `"+12122132299"`               |
| `Categories`        | List of Objects  | Granular Yelp category tags                      | `[{"alias": "szechuan", "title": "Szechuan"}]` |
| `Transactions`      | List of Strings  | Supported transaction types                      | `["delivery", "pickup"]`       |
| `Price`             | String           | Price level                                      | `"$$"`                         |

### Example Record

```json
{
  "BusinessID": "XsXLVWr1UZWVhKThNvNiaA",
  "Name": "Blue Willow",
  "Address": "40 W 56th St, New York, NY 10019",
  "Coordinates": {
    "latitude": 40.76292,
    "longitude": -73.976546
  },
  "NumberOfReviews": 1506,
  "Rating": 4.4,
  "ZipCode": "10019",
  "Cuisine": "Chinese",
  "insertedAtTimestamp": "2026-02-12T20:46:49.818117+00:00",
  "Url": "https://www.yelp.com/biz/blue-willow-...",
  "ImageUrl": "https://s3-media0.fl.yelpcdn.com/.../o.jpg",
  "Phone": "+12122132299",
  "Categories": [
    { "alias": "szechuan", "title": "Szechuan" }
  ],
  "Transactions": ["delivery", "pickup"],
  "Price": "$$"
}
```

## Data Granularity

There are two levels of cuisine/food-type information:

### Level 1: `Cuisine` (broad) - 5 values

Our search term label: `Chinese`, `Italian`, `Mexican`, `Japanese`, `Indian`.

### Level 2: `Categories` (granular) - 129 unique Yelp tags

Yelp assigns 1-3 specific category tags per restaurant. These are far more descriptive and useful for fine-grained recommendations. Top 20 most common:

| Category             | Count |
|----------------------|-------|
| Italian              | 277   |
| Indian               | 258   |
| Mexican              | 214   |
| Cocktail Bars        | 198   |
| Japanese             | 184   |
| Chinese              | 173   |
| Sushi Bars           | 165   |
| Noodles              | 111   |
| Seafood              | 98    |
| Bars                 | 82    |
| Wine Bars            | 76    |
| Breakfast & Brunch   | 73    |
| Dim Sum              | 67    |
| Ramen                | 59    |
| Halal                | 58    |
| Pizza                | 58    |
| Szechuan             | 51    |
| Asian Fusion         | 50    |
| Desserts             | 48    |
| Tacos                | 44    |

## Price Distribution

| Price Level | Count | Percentage |
|-------------|-------|------------|
| `$`         | 89    | 5.7%       |
| `$$`        | 618   | 39.9%      |
| `$$$`       | 195   | 12.6%      |
| `$$$$`      | 49    | 3.2%       |
| N/A         | 598   | 38.6%      |

## Deduplication

- Restaurants are deduplicated by `BusinessID` (Yelp's unique identifier).
- Within each cuisine file, no duplicates exist.
- Across cuisine files, 30 restaurants overlapped (e.g., a restaurant tagged as both Chinese and Japanese on Yelp).
- `all_restaurants.json` contains exactly one entry per restaurant.

## DynamoDB Compatibility

The data format is designed for direct upload to a DynamoDB table named `yelp-restaurants`:

- **Partition Key**: `BusinessID` (String)
- All fields map cleanly to DynamoDB types (Strings, Numbers, Lists, Maps).
- Floats (Rating, Coordinates) are converted to `Decimal` during upload.
- The `insertedAtTimestamp` field satisfies the assignment requirement for insertion tracking.

Use `upload_to_dynamodb.py` to create the table and batch-upload all records.
