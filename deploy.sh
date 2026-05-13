#!/usr/bin/env bash
set -euo pipefail

PROJECT=${PROJECT:-}
REGION=${REGION:-us-central1}
BUCKET=${BUCKET:-}
DATASET=${DATASET:-etl_dataset}
TABLE=${TABLE:-extracted_data}
EXTRACTOR_SERVICE=etl-extractor
LOADER_SERVICE=etl-loader
TRIGGER_NAME=etl-loader-trigger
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
gcloud services enable run.googleapis.com eventarc.googleapis.com cloudscheduler.googleapis.com storage.googleapis.com bigquery.googleapis.com --project="$PROJECT"

echo "Creating GCS bucket if needed..."
if ! gsutil ls -b "gs://$BUCKET" >/dev/null 2>&1; then
  gsutil mb -p "$PROJECT" -l "$REGION" "gs://$BUCKET"
fi

echo "Creating BigQuery dataset if needed..."
if ! bq --location="$REGION" show --dataset "$PROJECT:$DATASET" >/dev/null 2>&1; then
  bq --location="$REGION" mk --dataset "$PROJECT:$DATASET"
fi

echo "Deploying extractor service to Cloud Run..."
gcloud run deploy "$EXTRACTOR_SERVICE" \
  --project="$PROJECT" \
  --region="$REGION" \
  --source=service1 \
  --allow-unauthenticated \
  --set-env-vars=GCS_BUCKET="$BUCKET"

echo "Deploying loader service to Cloud Run..."
gcloud run deploy "$LOADER_SERVICE" \
  --project="$PROJECT" \
  --region="$REGION" \
  --source=service2 \
  --allow-unauthenticated \
  --set-env-vars=BIGQUERY_PROJECT="$PROJECT",BIGQUERY_DATASET="$DATASET",BIGQUERY_TABLE="$TABLE"

echo "Creating Eventarc trigger for GCS object finalize events..."
if ! gcloud eventarc triggers describe "$TRIGGER_NAME" --project="$PROJECT" --location="$REGION" >/dev/null 2>&1; then
  gcloud eventarc triggers create "$TRIGGER_NAME" \
    --project="$PROJECT" \
    --location="$REGION" \
    --destination-run-service="$LOADER_SERVICE" \
    --destination-run-region="$REGION" \
    --event-filters="type=google.cloud.storage.object.v1.finalized" \
    --event-filters="bucket=$BUCKET"
else
  echo "Eventarc trigger $TRIGGER_NAME already exists"
fi

SERVICE_URL=$(gcloud run services describe "$EXTRACTOR_SERVICE" --project="$PROJECT" --region="$REGION" --format='value(status.url)')

if ! gcloud scheduler jobs describe "$SCHEDULER_JOB" --project="$PROJECT" --location="$REGION" >/dev/null 2>&1; then
  echo "Creating Cloud Scheduler job to invoke extractor service every hour..."
  gcloud scheduler jobs create http "$SCHEDULER_JOB" \
    --project="$PROJECT" \
    --location="$REGION" \
    --schedule="0 * * * *" \
    --uri="$SERVICE_URL" \
    --http-method=GET
else
  echo "Cloud Scheduler job $SCHEDULER_JOB already exists"
fi

printf "\nDeployment complete.\nExtractor URL: %s\n" "$SERVICE_URL"
