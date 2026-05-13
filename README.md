# Cloud Run ETL Pipeline

This repository contains a simple ETL pipeline implemented as two Cloud Run services.

## Architecture

1. **Extractor service** (`service1`)
   - Exposes an HTTP endpoint.
   - Generates sample JSON payload data.
   - Saves the payload to a configured Google Cloud Storage bucket.

2. **Loader service** (`service2`)
   - Is triggered by Cloud Storage `object.finalize` events.
   - Reads the uploaded JSON file from GCS.
   - Inserts the parsed rows into BigQuery.

3. **Cloud Scheduler**
   - Calls the extractor service on a regular schedule.
   - Each run produces a new object in GCS.
   - The object upload triggers the loader service.

## Repository Contents

- `service1/` - extractor service
- `service2/` - loader service
- `deploy.sh` - deploy and resource-creation helper script
- `.github/workflows/deploy.yml` - GitHub Actions deployment workflow template

## Prerequisites

- Google Cloud project with billing enabled
- `gcloud` CLI installed and authenticated
- `bq`, `gsutil`, and `gcloud` components available
- Permissions to create Cloud Run services, Eventarc triggers, Cloud Scheduler jobs, GCS buckets, and BigQuery datasets

## Required APIs

```bash
gcloud services enable run.googleapis.com eventarc.googleapis.com cloudscheduler.googleapis.com storage.googleapis.com bigquery.googleapis.com
```

## Deployment

1. Set environment variables:

```bash
export PROJECT="your-gcp-project"
export REGION="us-central1"
export BUCKET="your-unique-etl-bucket-name"
export DATASET="etl_dataset"
export TABLE="extracted_data"
export SCHEDULER_SA="${PROJECT}@appspot.gserviceaccount.com"
```

2. Run the deploy helper:

```bash
cd /path/to/this/repo
chmod +x deploy.sh
./deploy.sh
```

3. Confirm the extractor service is reachable and the scheduler job exists.

## Eventarc trigger

The loader service is wired to Cloud Storage using Eventarc. When `service1` uploads a JSON object to the configured bucket, Eventarc delivers a storage finalization event to `service2`.

## Cloud Scheduler

The scheduler job runs hourly by default (`0 * * * *`) and invokes the extractor service.

## Manual Testing

1. Call the extractor service manually:

```bash
EXTRACTOR_URL=$(gcloud run services describe etl-extractor --project="$PROJECT" --region="$REGION" --format='value(status.url)')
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
- `SCHEDULER_SA`
- `GCP_SA_KEY`

## Notes

- If you want to keep the extractor service private, remove `--allow-unauthenticated` and configure Cloud Scheduler to use OIDC.
- The repository is ready to be pushed to GitHub once you have a remote destination configured.
