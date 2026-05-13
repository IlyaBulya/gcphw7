#!/usr/bin/env bash
set -euo pipefail

PROJECT=${PROJECT:-}
REGION=${REGION:-us-central1}
BUCKET=${BUCKET:-}
DATASET=${DATASET:-etl_dataset}
TABLE=${TABLE:-extracted_data}
EXTRACTOR_FUNCTION=extract-to-gcs
LOADER_FUNCTION=gcs-to-bigquery
SCHEDULER_JOB=etl-extract-job

if [[ -z "$PROJECT" || -z "$BUCKET" ]]; then
  echo "ERROR: PROJECT and BUCKET environment variables are required."
  echo "Example: PROJECT=my-project BUCKET=my-unique-bucket ./deploy.sh"
  exit 1
fi

if ! command -v gcloud >/dev/null 2>&1; then
  echo "ERROR: gcloud CLI is required."
  exit 1
fi

echo "Enabling required APIs..."
gcloud services enable cloudfunctions.googleapis.com cloudbuild.googleapis.com cloudscheduler.googleapis.com storage.googleapis.com bigquery.googleapis.com --project="$PROJECT"

echo "Creating GCS bucket if needed..."
if ! gsutil ls -b "gs://$BUCKET" >/dev/null 2>&1; then
  gsutil mb -p "$PROJECT" -l "$REGION" "gs://$BUCKET"
fi

echo "Creating BigQuery dataset if needed..."
if ! bq --location="$REGION" show --dataset "$PROJECT:$DATASET" >/dev/null 2>&1; then
  bq --location="$REGION" mk --dataset "$PROJECT:$DATASET"
fi

echo "Deploying extractor function..."
gcloud functions deploy "$EXTRACTOR_FUNCTION" \
  --gen2 \
  --runtime=python312 \
  --region="$REGION" \
  --source=service1 \
  --entry-point=extract_to_gcs \
  --trigger-http \
  --allow-unauthenticated \
  --set-env-vars=GCS_BUCKET="$BUCKET"

echo "Deploying loader function..."
gcloud functions deploy "$LOADER_FUNCTION" \
  --gen2 \
  --runtime=python312 \
  --region="$REGION" \
  --source=service2 \
  --entry-point=gcs_to_bigquery \
  --trigger-event-filters="type=google.cloud.storage.object.v1.finalized" \
  --trigger-event-filters="bucket=$BUCKET" \
  --set-env-vars=PROJECT_ID="$PROJECT",DATASET_ID="$DATASET",TABLE_ID="$TABLE"

EXTRACTOR_URL=$(gcloud functions describe "$EXTRACTOR_FUNCTION" --region="$REGION" --format='value(serviceConfig.uri)')

if ! gcloud scheduler jobs describe "$SCHEDULER_JOB" --project="$PROJECT" --location="$REGION" >/dev/null 2>&1; then
  echo "Creating Cloud Scheduler job to invoke extractor function every hour..."
  gcloud scheduler jobs create http "$SCHEDULER_JOB" \
    --project="$PROJECT" \
    --location="$REGION" \
    --schedule="0 * * * *" \
    --uri="$EXTRACTOR_URL" \
    --http-method=GET
else
  echo "Cloud Scheduler job $SCHEDULER_JOB already exists"
fi

printf "\nDeployment complete.\nExtractor URL: %s\n" "$EXTRACTOR_URL"
