#!/usr/bin/env bash
# Partie 3 : comme deploy_fixed.sh, mais gunicorn lancé avec T threads (worker gthread).
#   ./deploy_fixed_threads.sh 1 8   -> version "fixed1t", 1 instance, 8 threads
# Facturée tant qu'elle tourne : gcloud app versions stop fixed<N>t
set -euo pipefail
N="${1:?usage: ./deploy_fixed_threads.sh N T}"; T="${2:-8}"; shift 2 || shift
cd "$(dirname "$0")"
YAML="app-fixed-${N}t.yaml"
trap 'rm -f "$YAML"' EXIT
cat > "$YAML" <<EOT
runtime: python312
# Seule différence avec deploy_fixed.sh : 1 worker, ${T} threads au lieu de 1 worker synchrone.
entrypoint: gunicorn -b :\$PORT --workers 1 --threads ${T} main:app

instance_class: B1
manual_scaling:
  instances: ${N}

handlers:
- url: /
  script: auto
env_variables:
  SEED_TOKEN: "change-me-seed-token"
EOT
gcloud app deploy "$YAML" --version "fixed${N}t" --no-promote --quiet "$@"
