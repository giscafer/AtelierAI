#!/usr/bin/env bash
# Rebuild and redeploy Atelier AI to Google Cloud Run.
# Reads runtime config from the project root .env — no manual exports needed.
#
# Usage (from anywhere):
#   ./scripts/deploy-gcp.sh              # build + deploy + verify
#   ./scripts/deploy-gcp.sh --build     # build image only
#   ./scripts/deploy-gcp.sh --deploy    # deploy existing image only
#   ./scripts/deploy-gcp.sh --verify    # health check only
#   ./scripts/deploy-gcp.sh --env-file /path/to/.env

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

SERVICE_NAME="${GCP_SERVICE_NAME:-ai-fashion-house}"
SA_NAME="${GCP_SA_NAME:-ai-fashion-house-sa}"
ARTIFACT_REPO="${GCP_ARTIFACT_REPO:-cloud-run-source-deploy}"
IMAGE_TAG="${GCP_IMAGE_TAG:-latest}"

MEMORY="${GCP_MEMORY:-2Gi}"
CPU="${GCP_CPU:-2}"
TIMEOUT="${GCP_TIMEOUT:-3600}"
MIN_INSTANCES="${GCP_MIN_INSTANCES:-0}"
MAX_INSTANCES="${GCP_MAX_INSTANCES:-3}"

DO_BUILD=1
DO_DEPLOY=1
DO_VERIFY=1

# Env vars forwarded to Cloud Run (loaded from .env)
RUNTIME_ENV_KEYS=(
  GOOGLE_GENAI_USE_VERTEXAI
  GOOGLE_CLOUD_PROJECT
  GOOGLE_CLOUD_LOCATION
  GOOGLE_CLOUD_IMAGE_LOCATION
  BIGQUERY_DATASET_ID
  BIGQUERY_CONNECTION_ID
  BIGQUERY_REGION
  BIGQUERY_EMBEDDINGS_MODEL_ID
  BIGQUERY_EMBEDDINGS_MODEL
  BIGQUERY_CAPTIONING_MODEL_ID
  BIGQUERY_CAPTIONING_MODEL
  BIGQUERY_TABLE_ID
  BIGQUERY_VECTOR_INDEX_ID
  VEO2_MODEL_ID
  IMAGEN_MODEL_ID
  MEDIA_FILES_BUCKET_GCS_URI
  IMAGE_GEN_MAX_RETRIES
  LIBRARY_USE_API_PROXY
  LIBRARY_SIGNED_URL_MINUTES
  LIBRARY_RETENTION_DAYS
  AUTH_CLIENT_MODE
  FIREBASE_WEB_API_KEY
  FIREBASE_PROJECT_ID
  AUTH_COOKIE_SECURE
  AUTH_COOKIE_SAMESITE
  FIREBASE_AUTH_ACTION_URL
  FIREBASE_AUTH_CONTINUE_URL
  APP_PUBLIC_URL
  AUTH_EMAIL_FROM
  AUTH_EMAIL_PROVIDER
  AUTH_EMAIL_SMTP_HOST
  AUTH_EMAIL_SMTP_PORT
  AUTH_EMAIL_SMTP_USER
  AUTH_EMAIL_SMTP_PASSWORD
  AUTH_EMAIL_SMTP_USE_TLS
  RESEND_API_KEY
  CREDITS_ENABLED
)

usage() {
  cat <<'EOF'
Usage: ./scripts/deploy-gcp.sh [OPTIONS]

Rebuild and redeploy to Cloud Run using values from .env.

Options:
  --build              Build and push the container image only
  --deploy             Deploy the existing image only (skip build)
  --verify             Run health check against the live service only
  --no-verify          Skip post-deploy health check
  --env-file PATH      Alternate env file (default: .env in project root)
  -h, --help           Show this help

Required in .env:
  GOOGLE_CLOUD_PROJECT
  GOOGLE_CLOUD_LOCATION          (default: us-central1)
  MEDIA_FILES_BUCKET_GCS_URI     (e.g. gs://your-bucket)

Optional in .env or shell:
  GCP_SERVICE_NAME               (default: ai-fashion-house)
  GCP_SA_NAME                    (default: ai-fashion-house-sa)
  GCP_ARTIFACT_REPO              (default: cloud-run-source-deploy)
  GCP_IMAGE_TAG                  (default: latest)

Examples:
  ./scripts/deploy-gcp.sh
  ./scripts/deploy-gcp.sh --deploy --no-verify
EOF
}

log() {
  printf '[deploy] %s\n' "$*"
}

die() {
  printf '[deploy] ERROR: %s\n' "$*" >&2
  exit 1
}

load_env_file() {
  local file="$1"
  [[ -f "$file" ]] || die "Env file not found: $file (copy from README and fill in values)"

  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
    if [[ "$line" =~ ^[[:space:]]*export[[:space:]]+ ]]; then
      line="${line#export }"
    fi
    if [[ "$line" =~ ^([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
      key="${BASH_REMATCH[1]}"
      value="${BASH_REMATCH[2]}"
      value="${value#\"}"; value="${value%\"}"
      value="${value#\'}"; value="${value%\'}"
      export "$key=$value"
    fi
  done < "$file"
}

merge_env_file() {
  local file="$1"
  [[ -f "$file" ]] || return 0

  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
    if [[ "$line" =~ ^[[:space:]]*export[[:space:]]+ ]]; then
      line="${line#export }"
    fi
    if [[ "$line" =~ ^([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
      key="${BASH_REMATCH[1]}"
      value="${BASH_REMATCH[2]}"
      value="${value#\"}"; value="${value%\"}"
      value="${value#\'}"; value="${value%\'}"
      export "$key=$value"
    fi
  done < "$file"
}

load_vite_env() {
  merge_env_file "${ROOT_DIR}/ui/.env"

  export VITE_FIREBASE_PROJECT_ID="${VITE_FIREBASE_PROJECT_ID:-${FIREBASE_PROJECT_ID:-${GOOGLE_CLOUD_PROJECT:-}}}"
  if [[ -z "${VITE_FIREBASE_AUTH_DOMAIN:-}" && -n "${VITE_FIREBASE_PROJECT_ID:-}" ]]; then
    export VITE_FIREBASE_AUTH_DOMAIN="${VITE_FIREBASE_PROJECT_ID}.firebaseapp.com"
  fi
  export VITE_AUTH_DISABLED="${VITE_AUTH_DISABLED:-0}"
  export VITE_AUTH_CLIENT_MODE="${VITE_AUTH_CLIENT_MODE:-${AUTH_CLIENT_MODE:-sdk}}"
  export VITE_AUTH_EMAIL_REPLY_TO="${VITE_AUTH_EMAIL_REPLY_TO:-${AUTH_EMAIL_REPLY_TO:-}}"
}

validate_vite_config() {
  if [[ "${AUTH_DISABLED:-}" == "1" || "${VITE_AUTH_DISABLED:-}" == "1" ]]; then
    log "AUTH disabled — skipping Firebase Web SDK build validation"
    return 0
  fi

  local missing=()
  [[ -n "${VITE_FIREBASE_API_KEY:-}" ]] || missing+=("VITE_FIREBASE_API_KEY")
  [[ -n "${VITE_FIREBASE_PROJECT_ID:-}" ]] || missing+=("VITE_FIREBASE_PROJECT_ID")
  [[ -n "${VITE_FIREBASE_APP_ID:-}" ]] || missing+=("VITE_FIREBASE_APP_ID")

  if [[ ${#missing[@]} -gt 0 ]]; then
    die "Missing frontend Firebase vars for production build: ${missing[*]}. Set them in ui/.env (see ui/.env.example)."
  fi
}

build_cloud_substitutions() {
  printf '_IMAGE=%s,_VITE_FIREBASE_API_KEY=%s,_VITE_FIREBASE_AUTH_DOMAIN=%s,_VITE_FIREBASE_PROJECT_ID=%s,_VITE_FIREBASE_APP_ID=%s,_VITE_FIREBASE_STORAGE_BUCKET=%s,_VITE_FIREBASE_MESSAGING_SENDER_ID=%s,_VITE_FIREBASE_MEASUREMENT_ID=%s,_VITE_AUTH_DISABLED=%s,_VITE_AUTH_CLIENT_MODE=%s,_VITE_AUTH_EMAIL_REPLY_TO=%s' \
    "$IMAGE" \
    "${VITE_FIREBASE_API_KEY:-}" \
    "${VITE_FIREBASE_AUTH_DOMAIN:-}" \
    "${VITE_FIREBASE_PROJECT_ID:-}" \
    "${VITE_FIREBASE_APP_ID:-}" \
    "${VITE_FIREBASE_STORAGE_BUCKET:-}" \
    "${VITE_FIREBASE_MESSAGING_SENDER_ID:-}" \
    "${VITE_FIREBASE_MEASUREMENT_ID:-}" \
    "${VITE_AUTH_DISABLED:-0}" \
    "${VITE_AUTH_CLIENT_MODE:-sdk}" \
    "${VITE_AUTH_EMAIL_REPLY_TO:-}"
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || die "Missing required command: $1"
}

validate_config() {
  PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-}"
  REGION="${GOOGLE_CLOUD_LOCATION:-us-central1}"
  BUCKET_URI="${MEDIA_FILES_BUCKET_GCS_URI:-}"

  [[ -n "$PROJECT_ID" ]] || die "GOOGLE_CLOUD_PROJECT is not set in $ENV_FILE"
  [[ -n "$BUCKET_URI" ]] || die "MEDIA_FILES_BUCKET_GCS_URI is not set in $ENV_FILE"

  SA="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
  IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${ARTIFACT_REPO}/${SERVICE_NAME}:${IMAGE_TAG}"
}

build_runtime_env_vars() {
  local pairs=()
  local key value

  for key in "${RUNTIME_ENV_KEYS[@]}"; do
    value="${!key:-}"
    [[ -n "$value" ]] || continue
    pairs+=("${key}=${value}")
  done

  (IFS=','; echo "${pairs[*]}")
}

build_image() {
  log "Building image: $IMAGE"
  log "Injecting Vite Firebase config (project: ${VITE_FIREBASE_PROJECT_ID:-unset})"

  local substitutions
  substitutions="$(build_cloud_substitutions)"

  if [[ "${GITHUB_ACTIONS:-}" == "true" || "${CI:-}" == "true" ]]; then
    build_image_ci "$substitutions"
  else
    gcloud builds submit "$ROOT_DIR" \
      --region="$REGION" \
      --config="${ROOT_DIR}/cloudbuild.yaml" \
      --substitutions="$substitutions" \
      --project="$PROJECT_ID"
  fi

  log "Image pushed successfully"
}

build_image_ci() {
  local substitutions="$1"
  local build_id status

  build_id="$(gcloud builds submit "$ROOT_DIR" \
    --region="$REGION" \
    --config="${ROOT_DIR}/cloudbuild.yaml" \
    --substitutions="$substitutions" \
    --project="$PROJECT_ID" \
    --async \
    --suppress-logs \
    --format='value(id)')"
  [[ -n "$build_id" ]] || die "Cloud Build did not return a build id"

  log "Cloud Build started: $build_id"
  log "Logs: https://console.cloud.google.com/cloud-build/builds;region=${REGION}/${build_id}?project=${PROJECT_ID}"

  while true; do
    status="$(gcloud builds describe "$build_id" \
      --region="$REGION" \
      --project="$PROJECT_ID" \
      --format='value(status)' 2>/dev/null || true)"

    case "$status" in
      SUCCESS)
        log "Cloud Build succeeded"
        return 0
        ;;
      FAILURE|INTERNAL_ERROR|TIMEOUT|CANCELLED|EXPIRED)
        die "Cloud Build failed ($status). See logs: https://console.cloud.google.com/cloud-build/builds;region=${REGION}/${build_id}?project=${PROJECT_ID}"
        ;;
      QUEUED|WORKING|PENDING|STATUS_UNKNOWN)
        log "Cloud Build status: ${status:-unknown} (waiting...)"
        sleep 10
        ;;
      "")
        log "Cloud Build status unavailable (waiting...)"
        sleep 10
        ;;
      *)
        log "Cloud Build status: $status (waiting...)"
        sleep 10
        ;;
    esac
  done
}

deploy_service() {
  local env_vars
  env_vars="$(build_runtime_env_vars)"

  log "Deploying $SERVICE_NAME to Cloud Run ($REGION)"
  log "Note: --session-affinity keeps SSE POST + GET /jobs/{id}/events on the same instance"
  gcloud run deploy "$SERVICE_NAME" \
    --image="$IMAGE" \
    --region="$REGION" \
    --service-account="$SA" \
    --allow-unauthenticated \
    --timeout="$TIMEOUT" \
    --memory="$MEMORY" \
    --cpu="$CPU" \
    --min-instances="$MIN_INSTANCES" \
    --max-instances="$MAX_INSTANCES" \
    --session-affinity \
    --set-env-vars="$env_vars" \
    --project="$PROJECT_ID"
}

verify_deployment() {
  local service_url http_code body workflow_code

  service_url="$(gcloud run services describe "$SERVICE_NAME" \
    --region="$REGION" \
    --project="$PROJECT_ID" \
    --format='value(status.url)')"

  [[ -n "$service_url" ]] || die "Could not resolve service URL"

  log "Service URL: $service_url"

  if ! command -v curl >/dev/null 2>&1; then
    log "curl not found — skipping health check"
    return 0
  fi

  body="$(curl -fsS "${service_url}/api/" 2>/dev/null)" || die "Health check failed: ${service_url}/api/"
  log "Health check OK: $body"

  http_code="$(curl -s -o /dev/null -w '%{http_code}' "${service_url}/")"
  log "UI status: HTTP $http_code"

  workflow_code="$(curl -s -o /dev/null -w '%{http_code}' \
    -X POST "${service_url}/api/workflows/start-design" \
    -H 'Content-Type: application/json' \
    -d '{}' 2>/dev/null || echo "000")"
  if [[ "$workflow_code" == "422" || "$workflow_code" == "400" || "$workflow_code" == "401" ]]; then
    log "Workflow API OK: POST /api/workflows/start-design → HTTP $workflow_code"
  else
    die "Workflow API check failed: POST /api/workflows/start-design → HTTP $workflow_code (expected 401/422)"
  fi
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --build)
        DO_BUILD=1; DO_DEPLOY=0; DO_VERIFY=0
        ;;
      --deploy)
        DO_BUILD=0; DO_DEPLOY=1
        ;;
      --verify)
        DO_BUILD=0; DO_DEPLOY=0; DO_VERIFY=1
        ;;
      --no-verify)
        DO_VERIFY=0
        ;;
      --env-file)
        [[ $# -ge 2 ]] || die "--env-file requires a path"
        ENV_FILE="$2"
        shift
        ;;
      -h|--help)
        usage
        exit 0
        ;;
      *)
        die "Unknown option: $1 (use --help)"
        ;;
    esac
    shift
  done
}

main() {
  parse_args "$@"

  require_cmd gcloud

  cd "$ROOT_DIR"
  load_env_file "$ENV_FILE"
  load_vite_env
  validate_config
  validate_vite_config

  log "Project: $PROJECT_ID | Region: $REGION | Service: $SERVICE_NAME"

  if [[ "$DO_BUILD" -eq 1 ]]; then
    build_image
  fi

  if [[ "$DO_DEPLOY" -eq 1 ]]; then
    deploy_service
  fi

  if [[ "$DO_VERIFY" -eq 1 ]]; then
    verify_deployment
  fi

  log "Done."
}

main "$@"
