#!/bin/bash
set -e
set -x

########################################
# Configurable paths / filenames / tools
########################################
APP_BASE_DIR="/opt/carevion"
DEPLOY_SUBDIR_NAME="deployment"
CONTEXT_SUBDIR_NAME="context"
LOG_DIR_NAME="logs"
APP_ENV_FILE_NAME="app.env"

YQ_BIN="/usr/local/bin/yq"
DOCKER_COMPOSE_BIN="/usr/local/bin/docker-compose"
########################################

# Determine script and CodeDeploy deployment-archive root
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOYMENT_DIR="$(dirname "$SCRIPT_DIR")"          # .../deployment-archive

# Determine DEPLOYMENT_ID from environment or from path
if [ -z "${DEPLOYMENT_ID}" ] || [ "${DEPLOYMENT_ID}" = "unknown" ]; then
    # Try to deduce DEPLOYMENT_ID from the path segment AFTER "/deployment/"
    # This avoids accidentally matching "d-" inside the APP_NAME portion of the path.
    if [[ "$SCRIPT_DIR" == *"/${DEPLOY_SUBDIR_NAME}/"* ]]; then
        _after_deploy="${SCRIPT_DIR#*/${DEPLOY_SUBDIR_NAME}/}"
        DEPLOYMENT_ID="${_after_deploy%%/*}"
    else
        # Fallback: parent directory name (keeps prior behavior in non-standard layouts)
        DEPLOYMENT_ID="$(basename "$DEPLOYMENT_DIR")"
    fi
    export DEPLOYMENT_ID
fi

if [ -z "${DEPLOYMENT_ID}" ] || [ "${DEPLOYMENT_ID}" = "unknown" ]; then
    echo "Error: DEPLOYMENT_ID could not be determined."
    exit 1
fi

# Location of app.env inside the artifact (CodeDeploy deployment-archive)
APP_ENV_CONTEXT="${DEPLOYMENT_DIR}/${CONTEXT_SUBDIR_NAME}/${APP_ENV_FILE_NAME}"

# Load app.env from the artifact context directory
if [ -f "${APP_ENV_CONTEXT}" ]; then
  echo "Loading application environment from ${APP_ENV_CONTEXT}"
  set -a
  # shellcheck disable=SC1090
  . "${APP_ENV_CONTEXT}"
  set +a
else
  echo "Error: Environment file ${APP_ENV_CONTEXT} not found; cannot determine APP_NAME/AWS account/region."
  exit 1
fi

# Derive APP_NAME from env
APP_NAME="${APP_NAME:-}"
if [ -z "${APP_NAME}" ]; then
  echo "Error: APP_NAME not set in ${APP_ENV_CONTEXT}"
  exit 1
fi

# Map account/region from app.env
AWS_ACCOUNT_ID="${ECR_AWS_ACCOUNT}"
AWS_REGION="${ECR_AWS_REGION}"
ECR_REGION="${ECR_AWS_REGION}"

if [ -z "${AWS_ACCOUNT_ID:-}" ] || [ -z "${AWS_REGION:-}" ]; then
  echo "Error: ECR_AWS_ACCOUNT/ECR_AWS_REGION not set in app.env"
  exit 1
fi

# Canonical app root and directories under /opt/carevion
APP_ROOT="${APP_BASE_DIR}/${APP_NAME}"
PERSISTENT_APP_ROOT="${APP_ROOT}"
DEPLOY_LOG_DIR="${APP_ROOT}/${DEPLOY_SUBDIR_NAME}"
PERSISTENT_DEPLOY_DIR="${DEPLOY_LOG_DIR}/${DEPLOYMENT_ID}"
LOG_DIR="${APP_ROOT}/${LOG_DIR_NAME}"
ENV_BASE_DIR="${APP_ROOT}/env"

mkdir -p "$LOG_DIR"
mkdir -p "$PERSISTENT_DEPLOY_DIR"
mkdir -p "$ENV_BASE_DIR"

# Cleanup logs older than 30 days
find "$LOG_DIR" -type f -name '*.log' -mtime +30 -delete || true

# --- DEBUG LOG SETUP ---
DEBUG_LOG="${LOG_DIR}/debug_app_start_$(date +%Y%m%d_%H%M%S)_$$.log"
exec &> >(tee -a "$DEBUG_LOG")
echo "--- START SCRIPT EXECUTION TRACE (PID: $$) ---"
echo "DEBUG LOG FILE CREATED AT: $DEBUG_LOG"

if [ -z "${AWS_REGION:-}" ]; then
  export AWS_REGION="$ECR_REGION"
fi

# Canonical compose file locations (under /opt/carevion)
FINAL_COMPOSE_FILE="${PERSISTENT_APP_ROOT}/docker-compose.yml"
ARTIFACT_COMPOSE_FILE="${PERSISTENT_DEPLOY_DIR}/docker-compose.deploy.yml"

# Copy artifact compose file from persistent deployment dir to canonical location
if [ -f "$ARTIFACT_COMPOSE_FILE" ]; then
  mkdir -p "$PERSISTENT_APP_ROOT"
  cp "$ARTIFACT_COMPOSE_FILE" "$FINAL_COMPOSE_FILE"
  echo "Copied compose file to ${FINAL_COMPOSE_FILE}"
else
  echo "ERROR: Artifact compose file not found ($ARTIFACT_COMPOSE_FILE)!" >&2
  exit 1
fi

# Optional config file (unchanged behavior)
CONFIG_FILE="${PERSISTENT_DEPLOY_DIR}/scripts/deployment.config"

# --- Helper: Determine Environment Context from app.env ---
determine_environment() {
  if [ -n "${DEPLOYMENT_ENVIRONMENT:-}" ]; then
    echo "${DEPLOYMENT_ENVIRONMENT}" | tr -d '[:space:]' | tr '[:upper:]' '[:lower:]'
  else
    echo "Warning: DEPLOYMENT_ENVIRONMENT not set in app.env. Defaulting to dev." >&2
    echo "dev"
  fi
}

# --- Helper: List services dynamically from compose ---
get_compose_services() {
  local compose_file="$1"
  "$DOCKER_COMPOSE_BIN" -f "$compose_file" config --services
}

# --- Helper: Fetch SSM parameters as env file ---
sync_ssm_path_to_env_file() {
  local param_path="$1"
  local env_file="$2"

  mkdir -p "$(dirname "$env_file")"
  : > "$env_file"

  local params
  params=$(aws ssm get-parameters-by-path \
    --region "$AWS_REGION" \
    --path "$param_path" \
    --recursive \
    --with-decryption \
    --query "Parameters[*].[Name,Value]" \
    --output text || true)

  if [ -z "$params" ]; then
    echo "No parameters found under path: ${param_path}. Wrote empty env: ${env_file}" >&2
    return 0
  fi

  echo "$params" | while IFS=$'\t' read -r name value; do
    key_name=$(basename "$name")
    clean_value=$(echo "$value" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e 's/"$//' -e 's/^"//')
    echo "${key_name}=${clean_value}" >> "$env_file"
  done

  echo "Synced params from ${param_path} -> ${env_file}"
}

echo "--- SCRIPT START: $(date) ---"

CURRENT_ENV=$(determine_environment)
echo "FINAL DEPLOYMENT ENVIRONMENT: ${CURRENT_ENV}"

# 2. Prepare to inject SSM env_files via yq
if ! command -v "$YQ_BIN" >/dev/null 2>&1; then
  echo "Error: '$YQ_BIN' is required for safe YAML manipulation. Please install mikefarah/yq and ensure it is in PATH."
  exit 1
fi

# 3. For each service: generate the correct env file and inject it via yq (overwriting if present)
while IFS= read -r service; do
  service=$(echo "$service" | xargs)
  [ -z "$service" ] && continue

  # Service-safe name for files
  service_safe=$(echo "$service" | sed 's/[^a-zA-Z0-9._-]/_/g; s/_\+/_/g; s/^_//; s/_$//')

  env_file_path="${ENV_BASE_DIR}/${APP_NAME}.${CURRENT_ENV}.${service_safe}.env"
  ssm_path="/${APP_NAME}/${CURRENT_ENV}/services/${service}/"
  sync_ssm_path_to_env_file "$ssm_path" "$env_file_path"

  # Compose override: use a per-service/environment compose file if it exists
  SERVICE_COMPOSE_FILE="${PERSISTENT_APP_ROOT}/docker-compose-${service_safe}-${CURRENT_ENV}.yml"
  if [ -f "$SERVICE_COMPOSE_FILE" ]; then
    cp "$SERVICE_COMPOSE_FILE" "$FINAL_COMPOSE_FILE"
  fi

  if [ -f "$FINAL_COMPOSE_FILE" ]; then
    "$YQ_BIN" -i "
      .services.\"${service}\".env_file = [\"${env_file_path}\"]
    " "$FINAL_COMPOSE_FILE"
  else
    echo "Warning: $FINAL_COMPOSE_FILE does not exist; skipping env_file injection for $service" >&2
  fi
done < <(get_compose_services "$FINAL_COMPOSE_FILE")

echo "--- FINAL COMPOSE FILE ---"
if [ -f "$FINAL_COMPOSE_FILE" ]; then
  cat "$FINAL_COMPOSE_FILE"
else
  echo "WARNING: $FINAL_COMPOSE_FILE does not exist yet."
fi

# 5. ECR login
echo "Logging in to ECR..."
aws ecr get-login-password --region "$ECR_REGION" | docker login --username AWS --password-stdin "$AWS_ACCOUNT_ID.dkr.ecr.$ECR_REGION.amazonaws.com"

# 6. Start application stack
if [ ! -f "$FINAL_COMPOSE_FILE" ]; then
  echo "ERROR: Compose file $FINAL_COMPOSE_FILE does not exist; cannot start application stack." >&2
  exit 1
fi

echo "Starting application stack from ${FINAL_COMPOSE_FILE}..."
"$DOCKER_COMPOSE_BIN" -p "$APP_NAME" -f "$FINAL_COMPOSE_FILE" up -d --force-recreate

# 7. Docker Cleanup
echo "--- Starting Post-Deployment Docker Cleanup ---"
docker image prune -af
docker builder prune -f
echo "--- Docker Cleanup Complete ---"

echo "--- SCRIPT END: $(date) ---"
