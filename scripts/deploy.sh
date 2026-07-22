#!/usr/bin/env bash
# Run on the EC2 host (via SSM Run Command, see .github/workflows/deploy.yml).
# Assumes this repo is already cloned at the invoking directory and
# deploy/versions.env has just been git-pulled to the tags to deploy.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

./scripts/validate-versions.sh deploy/versions.env

GHCR_PAT=$(aws ssm get-parameter --name /adoptai/ghcr-read-pat --with-decryption --query Parameter.Value --output text)
echo "$GHCR_PAT" | docker login ghcr.io -u adoptai-deploy --password-stdin

# STT's Vertex AI calls need the service-account JSON on disk (mounted into
# the container by docker-compose.prod.yml).
aws ssm get-parameter --name /adoptai/gcp-credentials-json --with-decryption \
  --query Parameter.Value --output text > deploy/gcp-credentials.json
chmod 600 deploy/gcp-credentials.json

docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.prod.yml \
  --env-file deploy/versions.env --profile ml pull

docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.prod.yml \
  --env-file deploy/versions.env --profile ml up -d
