import datetime
import json
import os
from flask import Flask, jsonify
from google.cloud import storage

app = Flask(__name__)

GCS_BUCKET = os.environ.get("GCS_BUCKET")
if not GCS_BUCKET:
    raise RuntimeError("Environment variable GCS_BUCKET must be set")

@app.route("/", methods=["GET", "POST"])
def extract_to_gcs():
    timestamp = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    filename = f"extract/extracted_data_{timestamp}.json"
    payload = {
        "generated_at": timestamp,
        "rows": [
            {"id": i, "value": f"value_{i}"}
            for i in range(1, 6)
        ],
    }

    storage_client = storage.Client()
    bucket = storage_client.bucket(GCS_BUCKET)
    blob = bucket.blob(filename)
    blob.upload_from_string(
        json.dumps(payload, indent=2), content_type="application/json"
    )

    return jsonify({
        "status": "success",
        "bucket": GCS_BUCKET,
        "object": filename,
        "generated_at": timestamp,
    })
