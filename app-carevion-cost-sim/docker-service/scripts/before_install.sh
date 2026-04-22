#!/bin/bash
set -e

########################################
# Configurable paths / filenames
########################################
APP_BASE_DIR="/opt/carevion"
CODEDEPLOY_ROOT_BASE="/opt/codedeploy-agent/deployment-root"
APP_ENV_RELATIVE_PATH="context/app.env"    # path inside the deployment archive
APP_ENV_FILE_NAME="app.env"                # name under the app root
########################################

# CodeDeploy-provided unique deployment root
ROOT_DEPLOYMENT_DIR="${CODEDEPLOY_ROOT_BASE}/${DEPLOYMENT_GROUP_ID}/${DEPLOYMENT_ID}/deployment-archive"

echo "Root Source Directory: ${ROOT_DEPLOYMENT_DIR}"

if [ -d "${ROOT_DEPLOYMENT_DIR}" ]; then
    echo "${ROOT_DEPLOYMENT_DIR} exists"
else
    echo "Error: Could not find ${ROOT_DEPLOYMENT_DIR} which is needed for deployment"
    exit 1
fi

# Load application environment from artifact (context/app.env)
APP_ENV_SRC="${ROOT_DEPLOYMENT_DIR}/${APP_ENV_RELATIVE_PATH}"
if [ -f "${APP_ENV_SRC}" ]; then
    echo "Loading application environment from ${APP_ENV_SRC}"
    set -a
    # shellcheck disable=SC1090
    . "${APP_ENV_SRC}"
    set +a
else
    echo "Error: Expected environment file not found at ${APP_ENV_SRC}"
    exit 1
fi

if [ -z "${APP_NAME:-}" ]; then
    echo "Error: APP_NAME is not set in ${APP_ENV_SRC}"
    exit 1
fi

# Derive app root and persistent deployment directory from APP_NAME
APP_ROOT="${APP_BASE_DIR}/${APP_NAME}"
PERSISTENT_DEPLOY_DIR="${APP_ROOT}/deployment/${DEPLOYMENT_ID}"

echo "Creating persistent deployment directory at ${PERSISTENT_DEPLOY_DIR}"
mkdir -p "${PERSISTENT_DEPLOY_DIR}"

# Copy all deployment files to persistent directory
cp -ar "${ROOT_DEPLOYMENT_DIR}/"* "${PERSISTENT_DEPLOY_DIR}/"

echo "Successfully copied files to persistent deployment location (${PERSISTENT_DEPLOY_DIR})."

# Ensure a canonical copy of app.env exists at the app root for later hooks
mkdir -p "${APP_ROOT}"
cp "${APP_ENV_SRC}" "${APP_ROOT}/${APP_ENV_FILE_NAME}"
echo "Copied app.env to ${APP_ROOT}/${APP_ENV_FILE_NAME}"

# --- DEBUG/VALIDATION: Confirm app.env file is present in the artifact copy ---
CONTEXT_FILE="${PERSISTENT_DEPLOY_DIR}/${APP_ENV_RELATIVE_PATH}"
if [ -f "${CONTEXT_FILE}" ]; then
  echo "CONTEXT CAPTURE CHECK: FOUND ${CONTEXT_FILE}"
  echo "CONTEXT CAPTURE CHECK: CONTENTS:"
  cat "${CONTEXT_FILE}"
else
  echo "CONTEXT CAPTURE CHECK: MISSING ${CONTEXT_FILE}"
fi

exit 0
