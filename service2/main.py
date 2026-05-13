import json
import os
from flask import Flask, request, jsonify
from google.cloud import bigquery, storage
from google.api_core.exceptions import NotFound

app = Flask(__name__)

BIGQUERY_PROJECT = os.environ.get("BIGQUERY_PROJECT")
BIGQUERY_DATASET = os.environ.get("BIGQUERY_DATASET")
BIGQUERY_TABLE = os.environ.get("BIGQUERY_TABLE")

if not BIGQUERY_PROJECT or not BIGQUERY_DATASET or not BIGQUERY_TABLE:
    raise RuntimeError(
        "Environment variables BIGQUERY_PROJECT, BIGQUERY_DATASET, and BIGQUERY_TABLE must all be set"
    )

bq_client = bigquery.Client(project=BIGQUERY_PROJECT)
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
        if payload.get("data") and isinstance(payload["data"], dict):
            nested = payload["data"]
            if nested.get("bucket") and nested.get("name"):
                return nested
        if payload.get("bucket") and payload.get("name"):
            return payload
        if payload.get("message") and payload["message"].get("data"):
            try:
                import base64

                decoded = base64.b64decode(payload["message"]["data"]).decode("utf-8")
                return parse_event(json.loads(decoded))
            except Exception:
                return None
    return None


def ensure_table():
    dataset_ref = bigquery.DatasetReference(BIGQUERY_PROJECT, BIGQUERY_DATASET)
    table_ref = dataset_ref.table(BIGQUERY_TABLE)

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


@app.route("/", methods=["POST"])
def load_to_bigquery():
    payload = request.get_json(silent=True)
    event = parse_event(payload)
    if event is None:
        return jsonify({"error": "Unable to parse Cloud Storage event payload"}), 400

    bucket_name = event.get("bucket")
    object_name = event.get("name")
    if not bucket_name or not object_name:
        return jsonify({"error": "Missing bucket or object name in event payload"}), 400

    blob = storage_client.bucket(bucket_name).blob(object_name)
    contents = blob.download_as_text()

    try:
        document = json.loads(contents)
    except json.JSONDecodeError as exc:
        return jsonify({"error": "Unable to decode JSON from GCS object", "detail": str(exc)}), 400

    rows = []
    if isinstance(document, dict) and "rows" in document and isinstance(document["rows"], list):
        generated_at = document.get("generated_at")
        for row in document["rows"]:
            if isinstance(row, dict):
                row_copy = dict(row)
                if generated_at:
                    row_copy["generated_at"] = generated_at
                rows.append(row_copy)
    elif isinstance(document, list):
        rows = document
    else:
        rows = [document]

    if not rows:
        return jsonify({"error": "No rows were found in the incoming JSON payload"}), 400

    table = ensure_table()
    errors = bq_client.insert_rows_json(table, rows)
    if errors:
        return jsonify({"error": "BigQuery insert errors", "details": errors}), 500

    return jsonify({"status": "success", "inserted_rows": len(rows), "table": f"{BIGQUERY_PROJECT}.{BIGQUERY_DATASET}.{BIGQUERY_TABLE}", "source_object": object_name})
