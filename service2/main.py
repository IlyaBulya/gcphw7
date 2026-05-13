import base64
import json
import os
from datetime import datetime
from google.cloud import bigquery, storage
from google.api_core.exceptions import NotFound

PROJECT_ID = os.environ.get("PROJECT_ID")
DATASET_ID = os.environ.get("DATASET_ID")
TABLE_ID = os.environ.get("TABLE_ID")

if not PROJECT_ID or not DATASET_ID or not TABLE_ID:
    raise RuntimeError(
        "Environment variables PROJECT_ID, DATASET_ID, and TABLE_ID must all be set"
    )

bq_client = bigquery.Client(project=PROJECT_ID)
storage_client = storage.Client()

TABLE_SCHEMA = [
    bigquery.SchemaField("id", "INTEGER"),
    bigquery.SchemaField("value", "STRING"),
    bigquery.SchemaField("generated_at", "TIMESTAMP"),
]


def parse_event(payload):
    if not payload:
        return None
    if isinstance(payload, dict):
        if payload.get("bucket") and payload.get("name"):
            return payload
        if payload.get("data") and isinstance(payload["data"], dict):
            nested = payload["data"]
            if nested.get("bucket") and nested.get("name"):
                return nested
        if payload.get("message") and payload["message"].get("data"):
            try:
                decoded = base64.b64decode(payload["message"]["data"]).decode("utf-8")
                return parse_event(json.loads(decoded))
            except Exception:
                return None
    return None


def normalize_timestamp(value):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y%m%dT%H%M%SZ").strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return value


def ensure_table():
    dataset_ref = bigquery.DatasetReference(PROJECT_ID, DATASET_ID)
    table_ref = dataset_ref.table(TABLE_ID)

    try:
        bq_client.get_dataset(dataset_ref)
    except NotFound:
        dataset = bigquery.Dataset(dataset_ref)
        dataset.location = os.environ.get("BIGQUERY_LOCATION", "US")
        bq_client.create_dataset(dataset, exists_ok=True)

    try:
        table = bq_client.get_table(table_ref)
    except NotFound:
        table = bigquery.Table(table_ref, schema=TABLE_SCHEMA)
        table = bq_client.create_table(table)
    return table


def gcs_to_bigquery(event, context):
    event_data = parse_event(event)
    if event_data is None:
        raise ValueError("Unable to parse Cloud Storage event payload")

    bucket_name = event_data.get("bucket")
    object_name = event_data.get("name")
    if not bucket_name or not object_name:
        raise ValueError("Missing bucket or object name in event payload")

    blob = storage_client.bucket(bucket_name).blob(object_name)
    contents = blob.download_as_text()

    try:
        document = json.loads(contents)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Unable to decode JSON from GCS object: {exc}")

    rows = []
    if isinstance(document, dict) and "rows" in document and isinstance(document["rows"], list):
        generated_at = document.get("generated_at")
        for row in document["rows"]:
            if isinstance(row, dict):
                row_copy = dict(row)
                if generated_at:
                    row_copy["generated_at"] = normalize_timestamp(generated_at)
                rows.append(row_copy)
    elif isinstance(document, list):
        rows = document
    else:
        rows = [document]

    if not rows:
        raise ValueError("No rows were found in the incoming JSON payload")

    table = ensure_table()
    errors = bq_client.insert_rows_json(table, rows)
    if errors:
        raise RuntimeError(f"BigQuery insert errors: {errors}")

    return {
        "status": "success",
        "inserted_rows": len(rows),
        "table": f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}",
        "source_object": object_name,
    }
