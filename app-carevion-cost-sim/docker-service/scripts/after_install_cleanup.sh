#!/bin/bash
set -e

# DEPLOYMENT_ID is an environment variable provided by the CodeDeploy agent.
# This ensures we only delete the directory for the CURRENT deployment.
TEMP_DEPLOY_DIR="/tmp/codedeploy-deploys/${DEPLOYMENT_ID}"

ROOT_DEPLOYMENT_DIR=" /opt/codedeploy-agent/deployment-root/${DEPLOYMENT_GROUP_ID}/${DEPLOYMENT_ID}/deployment-archive"

echo "Performing cleanup after successful installation..."

# Check if the temporary directory exists before trying to remove it.
if [ -d "$TEMP_DEPLOY_DIR" ]; then
    echo "Removing temporary deployment directory: ${TEMP_DEPLOY_DIR}"
    # The 'rm -rf' command will recursively and forcefully remove the directory and all its contents.
    rm -rf $TEMP_DEPLOY_DIR/*
    rmdir $TEMP_DEPLOY_DIR
    echo "Cleanup complete."
else
    echo "WARN: Temporary directory ${TEMP_DEPLOY_DIR} not found. Skipping cleanup."
fi

exit 0
