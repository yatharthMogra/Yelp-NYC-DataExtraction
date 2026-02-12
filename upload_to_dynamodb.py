#!/usr/bin/env python3
"""
Upload scraped Yelp restaurants to DynamoDB.

Reads data/all_restaurants.json (or a specific cuisine file) and writes
every record into the "yelp-restaurants" DynamoDB table.

Usage:
    python upload_to_dynamodb.py                       # Upload all_restaurants.json
    python upload_to_dynamodb.py --file data/chinese.json  # Upload a specific file
    python upload_to_dynamodb.py --create-table-only   # Just create the table
"""

import argparse
import json
import os
import sys
import time
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

TABLE_NAME = "yelp-restaurants"
REGION = "us-east-1"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DEFAULT_FILE = os.path.join(DATA_DIR, "all_restaurants.json")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def get_dynamodb_resource(region=REGION):
    """Return a DynamoDB resource handle."""
    return boto3.resource("dynamodb", region_name=region)


def create_table(dynamodb):
    """
    Create the yelp-restaurants DynamoDB table if it doesn't already exist.
    Partition key: BusinessID (String)
    """
    try:
        table = dynamodb.create_table(
            TableName=TABLE_NAME,
            KeySchema=[
                {"AttributeName": "BusinessID", "KeyType": "HASH"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "BusinessID", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",  # On-demand pricing
        )
        print(f"Creating table '{TABLE_NAME}'...")
        table.wait_until_exists()
        print(f"Table '{TABLE_NAME}' created successfully.")
        return table
    except ClientError as e:
        if e.response["Error"]["Code"] == "ResourceInUseException":
            print(f"Table '{TABLE_NAME}' already exists.")
            return dynamodb.Table(TABLE_NAME)
        raise


def convert_floats(obj):
    """
    Recursively convert floats to Decimal for DynamoDB compatibility.
    DynamoDB does not accept Python float — it requires Decimal.
    Also strips empty strings (DynamoDB doesn't allow them).
    """
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: convert_floats(v) for k, v in obj.items() if v != ""}
    if isinstance(obj, list):
        return [convert_floats(i) for i in obj]
    return obj


def load_restaurants(filepath):
    """Load restaurants from a JSON file."""
    if not os.path.exists(filepath):
        print(f"ERROR: File not found: {filepath}")
        sys.exit(1)
    with open(filepath, "r") as f:
        data = json.load(f)
    print(f"Loaded {len(data)} restaurants from {filepath}")
    return data


def batch_upload(table, restaurants):
    """
    Upload restaurants to DynamoDB using batch_writer (handles batching
    of up to 25 items automatically).
    """
    success = 0
    errors = 0

    with table.batch_writer() as batch:
        for i, restaurant in enumerate(restaurants):
            try:
                item = convert_floats(restaurant)
                batch.put_item(Item=item)
                success += 1
            except Exception as e:
                errors += 1
                print(f"  Error writing item {restaurant.get('BusinessID', '?')}: {e}")

            # Progress log every 100 items
            if (i + 1) % 100 == 0:
                print(f"  Progress: {i + 1}/{len(restaurants)} items processed")

    print(f"\nUpload complete: {success} succeeded, {errors} errors")
    return success, errors


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args():
    parser = argparse.ArgumentParser(
        description="Upload scraped restaurants to DynamoDB"
    )
    parser.add_argument(
        "--file", default=DEFAULT_FILE,
        help=f"Path to JSON file to upload (default: {DEFAULT_FILE})"
    )
    parser.add_argument(
        "--create-table-only", action="store_true",
        help="Only create the DynamoDB table, don't upload data"
    )
    parser.add_argument(
        "--region", default=REGION,
        help=f"AWS region (default: {REGION})"
    )
    return parser.parse_args()


def main():
    args = parse_args()

    dynamodb = get_dynamodb_resource(region=args.region)

    # Create table (idempotent)
    table = create_table(dynamodb)

    if args.create_table_only:
        return

    # Load and upload
    restaurants = load_restaurants(args.file)
    if not restaurants:
        print("No restaurants to upload.")
        return

    print(f"\nUploading {len(restaurants)} restaurants to '{TABLE_NAME}'...")
    batch_upload(table, restaurants)
    print("Done!")


if __name__ == "__main__":
    main()
