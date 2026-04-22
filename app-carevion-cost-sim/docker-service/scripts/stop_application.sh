#!/bin/bash
set -e

########################################
# Configurable paths / filenames / tools
########################################
APP_BASE_DIR="/opt/carevion"
DEPLOY_SUBDIR_NAME="deployment"
CONTEXT_SUBDIR_NAME="context"
APP_ENV_FILE_NAME="app.env"

DOCKER_COMPOSE_BIN="/usr/local/bin/docker-compose"
########################################

# Determine script, deployment, and app root directories
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEPLOYMENT_DIR="$(dirname "$SCRIPT_DIR")"          # .../deployment/d-XXXXXXXX
APP_DEPLOY_ROOT="$(dirname "$DEPLOYMENT_DIR")"     # .../deployment
APP_ROOT="$(dirname "$APP_DEPLOY_ROOT")"           # .../app-name

# Determine DEPLOYMENT_ID
if [ -z "${DEPLOYMENT_ID}" ] || [ "${DEPLOYMENT_ID}" = "unknown" ]; then
    DEPLOYMENT_ID="$(basename "$DEPLOYMENT_DIR")"
    export DEPLOYMENT_ID
fi

if [ -z "${DEPLOYMENT_ID}" ] || [ "${DEPLOYMENT_ID}" = "unknown" ]; then
    echo "Error: DEPLOYMENT_ID could not be determined."
    exit 1
fi

# Persistent deployment directory for this deployment
PERSISTENT_DEPLOY_DIR="${APP_ROOT}/${DEPLOY_SUBDIR_NAME}/${DEPLOYMENT_ID}"

# app.env locations
APP_ENV_CONTEXT="${PERSISTENT_DEPLOY_DIR}/${CONTEXT_SUBDIR_NAME}/${APP_ENV_FILE_NAME}"
APP_ENV_PERSISTENT="${APP_ROOT}/${APP_ENV_FILE_NAME}"

# Load app.env, preferring the context copy, then the persistent root copy
if [ -f "${APP_ENV_CONTEXT}" ]; then
  echo "Loading application environment from ${APP_ENV_CONTEXT}"
  # shellcheck disable=SC1090
  . "${APP_ENV_CONTEXT}"
elif [ -f "${APP_ENV_PERSISTENT}" ]; then
  echo "Loading application environment from ${APP_ENV_PERSISTENT}"
  # shellcheck disable=SC1090
  . "${APP_ENV_PERSISTENT}"
else
  echo "Warning: Neither ${APP_ENV_CONTEXT} nor ${APP_ENV_PERSISTENT} exists; proceeding with directory-derived APP_NAME."
fi

# Fallback APP_NAME from directory if not set in env
APP_NAME="${APP_NAME:-$(basename "$APP_ROOT")}"

CONFIG_FILE="${PERSISTENT_DEPLOY_DIR}/scripts/deployment.config"
COMPOSE_FILE_PERSISTENT="${PERSISTENT_DEPLOY_DIR}/docker-compose.deploy.yml"
COMPOSE_FILE=""

if [ -f "${CONFIG_FILE}" ]; then
    cat "${CONFIG_FILE}"
    echo "Found config file"
fi

echo "Stopping application stack for project '${APP_NAME}' (DEPLOYMENT_ID ${DEPLOYMENT_ID})..."

if [ -f "${COMPOSE_FILE_PERSISTENT}" ]; then
    COMPOSE_FILE="${COMPOSE_FILE_PERSISTENT}"
    echo "Using Persistent Compose File: ${COMPOSE_FILE}"
else
    echo "Warning: Persistent compose file not found. Nothing to stop, continuing." >&2
    exit 0
fi

if [ -n "$COMPOSE_FILE" ]; then
    "${DOCKER_COMPOSE_BIN}" -p "$APP_NAME" -f "$COMPOSE_FILE" down || true
fi

# Optional: Remove env file if desired
# rm -f "${PERSISTENT_DEPLOY_DIR}/env/${APP_NAME}.dev.env"
