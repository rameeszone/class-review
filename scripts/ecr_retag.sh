#!/usr/bin/env bash
# Point tag DST at the image currently tagged SRC, in the ECR repository (no pull/push needed).
# Usage: scripts/ecr_retag.sh SRC_TAG DST_TAG     Needs: AWS credentials, AWS_REGION, ECR_REPOSITORY.
# Exit codes: 0 done (or already pointing there), 3 SRC_TAG does not exist, 1 other error.
set -euo pipefail
src="$1"
dst="$2"
: "${AWS_REGION:?}" "${ECR_REPOSITORY:?}"

manifest=$(aws ecr batch-get-image --region "$AWS_REGION" --repository-name "$ECR_REPOSITORY" \
  --image-ids imageTag="$src" --query 'images[0].imageManifest' --output text)
if [[ -z "$manifest" || "$manifest" == "None" ]]; then
  echo "Tag '$src' not found"
  exit 3
fi
media_type=$(aws ecr batch-get-image --region "$AWS_REGION" --repository-name "$ECR_REPOSITORY" \
  --image-ids imageTag="$src" --query 'images[0].imageManifestMediaType' --output text)

if ! out=$(aws ecr put-image --region "$AWS_REGION" --repository-name "$ECR_REPOSITORY" \
    --image-tag "$dst" --image-manifest "$manifest" --image-manifest-media-type "$media_type" 2>&1); then
  if grep -q ImageAlreadyExistsException <<<"$out"; then
    echo "'$dst' already points at '$src'"
    exit 0
  fi
  echo "put-image failed for '$dst'" >&2
  exit 1
fi
echo "'$dst' now points at '$src'"
