#!/usr/bin/env bash
# Create a GCP service account + Workload Identity Federation for GitHub Actions deploy.
# Uses OIDC (no JSON keys) — required when org policy iam.disableServiceAccountKeyCreation is on.
#
# Usage:
#   ./scripts/setup-github-actions-sa.sh
#   ./scripts/setup-github-actions-sa.sh --github-repo owner/repo

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"

GHA_SA_NAME="${GHA_SA_NAME:-github-actions-deploy}"
RUNTIME_SA_NAME="${GCP_SA_NAME:-ai-fashion-house-sa}"
WIF_POOL_ID="${WIF_POOL_ID:-github}"
WIF_PROVIDER_ID="${WIF_PROVIDER_ID:-github}"
GITHUB_REPO="${GITHUB_REPO:-}"

log() {
  printf '[setup-gha] %s\n' "$*"
}

die() {
  printf '[setup-gha] ERROR: %s\n' "$*" >&2
  exit 1
}

load_env_file() {
  [[ -f "$ENV_FILE" ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
    if [[ "$line" =~ ^([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]]; then
      key="${BASH_REMATCH[1]}"
      value="${BASH_REMATCH[2]}"
      value="${value#\"}"; value="${value%\"}"
      value="${value#\'}"; value="${value%\'}"
      export "$key=$value"
    fi
  done < "$ENV_FILE"
}

detect_github_repo() {
  local remote
  remote="$(git -C "$ROOT_DIR" remote get-url origin 2>/dev/null || true)"
  [[ -n "$remote" ]] || return 1
  remote="${remote%.git}"
  remote="${remote#git@github.com:}"
  remote="${remote#https://github.com/}"
  [[ "$remote" == */* ]] || return 1
  printf '%s\n' "$remote"
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --github-repo)
        [[ $# -ge 2 ]] || die "--github-repo requires owner/repo"
        GITHUB_REPO="$2"
        shift
        ;;
      -h|--help)
        cat <<'EOF'
Usage: ./scripts/setup-github-actions-sa.sh [--github-repo OWNER/REPO]

Creates github-actions-deploy@<project>.iam.gserviceaccount.com, grants deploy
roles, and configures Workload Identity Federation for GitHub Actions (no JSON keys).

Environment (from shell or .env):
  GOOGLE_CLOUD_PROJECT   Required
  GHA_SA_NAME            Default: github-actions-deploy
  GCP_SA_NAME            Runtime Cloud Run SA (default: ai-fashion-house-sa)
  GITHUB_REPO            Default: parsed from git remote origin
  WIF_POOL_ID            Default: github
  WIF_PROVIDER_ID        Default: github
EOF
        exit 0
        ;;
      *)
        die "Unknown option: $1"
        ;;
    esac
    shift
  done
}

ensure_wif_pool() {
  local project_id="$1"
  if gcloud iam workload-identity-pools describe "$WIF_POOL_ID" \
    --project="$project_id" \
    --location=global >/dev/null 2>&1; then
    log "Workload Identity Pool already exists: $WIF_POOL_ID"
    return 0
  fi

  log "Creating Workload Identity Pool: $WIF_POOL_ID"
  gcloud iam workload-identity-pools create "$WIF_POOL_ID" \
    --project="$project_id" \
    --location=global \
    --display-name="GitHub Actions"
}

ensure_wif_provider() {
  local project_id="$1"
  local github_repo="$2"
  if gcloud iam workload-identity-pools providers describe "$WIF_PROVIDER_ID" \
    --project="$project_id" \
    --location=global \
    --workload-identity-pool="$WIF_POOL_ID" >/dev/null 2>&1; then
    log "Workload Identity Provider already exists: $WIF_PROVIDER_ID"
    return 0
  fi

  log "Creating Workload Identity Provider: $WIF_PROVIDER_ID"
  gcloud iam workload-identity-pools providers create-oidc "$WIF_PROVIDER_ID" \
    --project="$project_id" \
    --location=global \
    --workload-identity-pool="$WIF_POOL_ID" \
    --display-name="GitHub Actions" \
    --attribute-mapping="google.subject=assertion.sub,attribute.actor=assertion.actor,attribute.repository=assertion.repository,attribute.repository_owner=assertion.repository_owner" \
    --attribute-condition="assertion.repository=='${github_repo}'" \
    --issuer-uri="https://token.actions.githubusercontent.com"
}

main() {
  parse_args "$@"
  load_env_file

  PROJECT_ID="${GOOGLE_CLOUD_PROJECT:-}"
  [[ -n "$PROJECT_ID" ]] || die "Set GOOGLE_CLOUD_PROJECT in .env or the environment"

  if [[ -z "$GITHUB_REPO" ]]; then
    GITHUB_REPO="$(detect_github_repo || true)"
  fi
  [[ -n "$GITHUB_REPO" ]] || die "Set GITHUB_REPO (e.g. giscafer/Fabric2Fashion) or run from a git repo with origin"

  GHA_SA="${GHA_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"
  RUNTIME_SA="${RUNTIME_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

  if ! gcloud iam service-accounts describe "$GHA_SA" --project="$PROJECT_ID" >/dev/null 2>&1; then
    log "Creating service account: $GHA_SA"
    gcloud iam service-accounts create "$GHA_SA_NAME" \
      --display-name="GitHub Actions Deploy" \
      --project="$PROJECT_ID"
  else
    log "Service account already exists: $GHA_SA"
  fi

  ROLES=(
    roles/run.admin
    roles/cloudbuild.builds.editor
    roles/artifactregistry.writer
    roles/iam.serviceAccountUser
    roles/storage.admin
    roles/logging.viewer
  )

  for role in "${ROLES[@]}"; do
    log "Granting $role"
    gcloud projects add-iam-policy-binding "$PROJECT_ID" \
      --member="serviceAccount:$GHA_SA" \
      --role="$role" >/dev/null
  done

  log "Allow deploy as runtime SA: $RUNTIME_SA"
  gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA" \
    --member="serviceAccount:$GHA_SA" \
    --role="roles/iam.serviceAccountUser" \
    --project="$PROJECT_ID" >/dev/null

  log "Enabling IAM Credentials / STS APIs (Workload Identity Federation)"
  gcloud services enable iamcredentials.googleapis.com sts.googleapis.com \
    --project="$PROJECT_ID" >/dev/null

  ensure_wif_pool "$PROJECT_ID"
  ensure_wif_provider "$PROJECT_ID" "$GITHUB_REPO"

  PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
  WIF_MEMBER="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${WIF_POOL_ID}/attribute.repository/${GITHUB_REPO}"

  log "Allow GitHub repo to impersonate deploy SA: $GITHUB_REPO"
  gcloud iam service-accounts add-iam-policy-binding "$GHA_SA" \
    --project="$PROJECT_ID" \
    --role="roles/iam.workloadIdentityUser" \
    --member="$WIF_MEMBER" >/dev/null

  PROVIDER="projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${WIF_POOL_ID}/providers/${WIF_PROVIDER_ID}"

  cat <<EOF

Done. Workload Identity Federation is configured (no service account JSON key).

Add these GitHub repository secrets (Settings → Secrets and variables → Actions):

  GCP_WORKLOAD_IDENTITY_PROVIDER
    $PROVIDER

  GCP_SERVICE_ACCOUNT
    $GHA_SA

  GCP_ENV_FILE
    Full contents of your project .env (same file used by ./scripts/deploy-gcp.sh).
    Must include at least:
      GOOGLE_CLOUD_PROJECT
      GOOGLE_CLOUD_LOCATION
      MEDIA_FILES_BUCKET_GCS_URI

Authorized GitHub repository: $GITHUB_REPO

Then trigger deployment:
  GitHub → Actions → "Deploy to GCP (Cloud Run)" → Run workflow

EOF
}

main "$@"
