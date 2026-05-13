# Cloud Functions ETL Pipeline

This repository contains a simple ETL pipeline implemented as two Cloud Functions Gen2 services.

## Architecture

1. **Extractor function** (`service1/`)
   - An HTTP-triggered Cloud Function.
   - Generates sample JSON payload data.
   - Saves the payload to a configured Google Cloud Storage bucket.

2. **Loader function** (`service2/`)
   - A Cloud Function triggered by GCS `object.finalize` events.
   - Reads the uploaded JSON file from GCS.
   - Inserts the parsed rows into BigQuery.

3. **Cloud Scheduler**
   - Calls the extractor function on a regular schedule.
   - Each run produces a new object in GCS.
   - The uploaded object triggers the loader function.

## Repository Contents

- `service1/` - extractor function source
- `service2/` - loader function source
- `deploy.sh` - deploy and resource-creation helper script
- `.github/workflows/deploy.yml` - GitHub Actions deployment workflow template

## Prerequisites

- Google Cloud project with billing enabled
- `gcloud` CLI installed and authenticated
- `bq`, `gsutil`, and `gcloud` components available
- Permissions to create Cloud Functions, Cloud Scheduler jobs, GCS buckets, and BigQuery datasets

## Required APIs

```bash
gcloud services enable cloudfunctions.googleapis.com cloudbuild.googleapis.com cloudscheduler.googleapis.com storage.googleapis.com bigquery.googleapis.com
```

## Deployment

1. Set environment variables:

```bash
export PROJECT="your-gcp-project"
export REGION="us-central1"
export BUCKET="your-unique-etl-bucket-name"
export DATASET="etl_dataset"
export TABLE="extracted_data"
```

2. Run the deploy helper:

```bash
cd /path/to/this/repo
chmod +x deploy.sh
./deploy.sh
```

3. Confirm the extractor function is reachable and the scheduler job exists.

## GCS-triggered loader

The loader function is wired to Cloud Storage object finalization events. When `service1` uploads a JSON object to the configured bucket, Cloud Functions Gen2 invokes `service2` with the event payload.

## Cloud Scheduler

The scheduler job runs hourly by default (`0 * * * *`) and invokes the extractor function.

## Manual Testing

1. Call the extractor function manually:

```bash
EXTRACTOR_URL=$(gcloud functions describe extract-to-gcs --region="$REGION" --format='value(serviceConfig.uri)')
curl -X GET "$EXTRACTOR_URL"
```

2. Verify a file is created in the bucket:

```bash
gsutil ls gs://$BUCKET/extract/
```

3. Verify rows are loaded into BigQuery:

```bash
bq query --nouse_legacy_sql "SELECT * FROM \\`$PROJECT.$DATASET.$TABLE\\` ORDER BY generated_at DESC LIMIT 10"
```

## GitHub Actions

A workflow template is included at `.github/workflows/deploy.yml` for continuous deployment on push to `main`.

### Required GitHub secrets

- `GCP_PROJECT`
- `GCP_REGION`
- `GCS_BUCKET`
- `BIGQUERY_DATASET`
- `BIGQUERY_TABLE`
- `GCP_SA_KEY`

## Notes

- The functions are deployed as Cloud Functions Gen2 without Dockerfiles, so Google builds the container automatically.
- If you want to keep the extractor function private, remove `--allow-unauthenticated` from `deploy.sh` and configure Cloud Scheduler with OIDC.
