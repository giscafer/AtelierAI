#!/usr/bin/env bash
# Grant Cloud Run runtime SA permission to read/write Firestore (users, audit, feedback).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

if [[ -f "$ENV_FILE" ]]; then
  # shellcheck disable=SC1090
  source <(grep -E '^[A-Za-z_][A-Za-z0-9_]*=' "$ENV_FILE" | sed 's/^/export /')
fi

PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-}"
SA_NAME="${GCP_SA_NAME:-ai-fashion-house-sa}"

[[ -n "$PROJECT_ID" ]] || { echo "GOOGLE_CLOUD_PROJECT not set" >&2; exit 1; }

SA="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

echo "[grant] Granting roles/datastore.user to $SA"
gcloud projects add-iam-policy-binding "$PROJECT_ID" \
  --member="serviceAccount:$SA" \
  --role="roles/datastore.user" \
  >/dev/null

echo "[grant] Done. Firestore access for user profiles should work within ~1 minute."
