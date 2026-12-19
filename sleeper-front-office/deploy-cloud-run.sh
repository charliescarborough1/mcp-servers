#!/usr/bin/env bash
# Deploy Sleeper Front Office to Google Cloud Run.
# Usage: ./deploy-cloud-run.sh <gcp-project-id> [region]
set -euo pipefail
PROJECT="${1:?Usage: $0 <gcp-project-id> [region]}"
REGION="${2:-us-central1}"
SERVICE="sleeper-front-office"
SECRET_FILE=".mcp-token"   # stays on your machine; listed in .gitignore

cd "$(dirname "$0")"
[ -f config.toml ] || { echo "Copy config.example.toml to config.toml and fill it in first." >&2; exit 1; }

# One long random secret becomes part of the URL, which is what keeps strangers out.
if [ ! -f "$SECRET_FILE" ]; then
  python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > "$SECRET_FILE"
  chmod 600 "$SECRET_FILE"
fi
TOKEN="$(cat "$SECRET_FILE")"

gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com --project "$PROJECT"

# max-instances=1 keeps a single disk cache; min-instances=1 stops the 24-hour player
# directory cache being lost to scale-to-zero (Sleeper asks for one download per day).
gcloud run deploy "$SERVICE" \
  --source . --project "$PROJECT" --region "$REGION" \
  --allow-unauthenticated \
  --min-instances 1 --max-instances 1 \
  --cpu-throttling --memory 512Mi \
  --set-env-vars "SLEEPER_FRONT_OFFICE_TOKEN=$TOKEN"

URL="$(gcloud run services describe "$SERVICE" --project "$PROJECT" --region "$REGION" --format 'value(status.url)')"
echo
echo "MCP connector URL (keep it private):"
echo "  $URL/$TOKEN/mcp"
echo
echo "claude.ai: Settings > Connectors > Add custom connector, paste the URL."
echo "Claude Code: claude mcp add --transport http sleeper-front-office $URL/$TOKEN/mcp"
