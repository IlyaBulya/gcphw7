import datetime
import json
import os
from google.cloud import storage

GCS_BUCKET = os.environ.get("GCS_BUCKET")
if not GCS_BUCKET:
    raise RuntimeError("Environment variable GCS_BUCKET must be set")


def extract_to_gcs(request):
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

    response_body = {
        "status": "success",
        "bucket": GCS_BUCKET,
        "object": filename,
        "generated_at": timestamp,
    }
    return json.dumps(response_body), 200, {"Content-Type": "application/json"}
