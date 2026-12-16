#!/bin/sh
# EXAMPLE: deploy the remote function's Cloud Run function in YOUR Google Cloud project. Read it before running.
# Needs: gcloud, a project with Cloud Run and Secret Manager, your Mollusk API key in a secret named
# mollusk-api-key (printf %s "$MOLLUSK_API_KEY" | gcloud secrets create mollusk-api-key --data-file=-).
set -eu
PROJECT="${PROJECT:?set PROJECT}"
REGION="${REGION:-us-central1}"

# The function imports mollusk_bulk.py from the folder above: copy it next to main.py for the upload.
cp ../mollusk_bulk.py ./mollusk_bulk.py

gcloud functions deploy mollusk-geocode \
  --gen2 --project="$PROJECT" --region="$REGION" \
  --runtime=python312 --source=. --entry-point=mollusk_geocode --trigger-http \
  --no-allow-unauthenticated \
  --set-secrets=MOLLUSK_API_KEY=mollusk-api-key:latest \
  --max-instances=2 --concurrency=1 --timeout=120s --memory=256Mi
# max-instances x the rows of one request should stay near two seconds of your key's rate, or the API answers
# 429 and BigQuery retries (slower, never extra records: a refused call is not counted).

rm -f ./mollusk_bulk.py
