#!/bin/bash
# Runs on the server (as root, via SSM from scripts/redeploy.sh, and once at first boot).
# Refreshes the app's secrets from SSM, pulls the "current" image and restarts the stack.
set -euo pipefail
cd "$(dirname "$0")"
set -a
. ./deploy.env
set +a

# The LLM key is optional until it is created in SSM (decision B3): an empty .env is fine.
umask 077
if key=$(aws ssm get-parameter --region "$AWS_REGION" --name "/$PROJECT/llm-api-key" \
    --with-decryption --query Parameter.Value --output text 2>/dev/null); then
  printf 'CLASS_REVIEW_LLM_API_KEY=%s\n' "$key" > .env
else
  : > .env
fi
umask 022

aws ecr get-login-password --region "$AWS_REGION" \
  | docker login --username AWS --password-stdin "$REGISTRY" > /dev/null
docker compose --env-file deploy.env pull --quiet app
docker compose --env-file deploy.env up -d --quiet-pull --remove-orphans
docker image prune -f > /dev/null
echo "redeployed"   # nothing more: output reaches CI logs, and image names contain the account ID
