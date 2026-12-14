#!/usr/bin/env bash
# Executed over SSH from the Compose directory after all required checks pass.
set -euo pipefail
sha=$1
infra=$2
shift 2
[[ $sha =~ ^[0-9a-f]{40}$ && ( $infra == true || $infra == false ) ]]
[[ $infra == true || $# -gt 0 ]]

if docker compose version >/dev/null 2>&1; then
  compose=(docker compose)
else
  compose=(docker-compose)
fi

# Preserve unmodified tags and unrelated settings, including credentials.
umask 077
candidate=$(mktemp .env.release.XXXXXX)
trap 'rm -f "$candidate" "$candidate.next"' EXIT
if [[ -f .env ]]; then
  cat .env > "$candidate"
fi

api=false
frontend=false
model=false
for service in "$@"; do
  case "$service" in
    api) key=API_IMAGE_TAG; api=true ;;
    frontend) key=FRONTEND_IMAGE_TAG; frontend=true ;;
    call-me-maybe-model) key=CALL_ME_MAYBE_MODEL_IMAGE_TAG; model=true ;;
    *) echo "Unexpected service" >&2; exit 1 ;;
  esac
  awk -v key="$key" -v sha="$sha" '
    index($0, key "=") != 1 { print }
    END { print key "=" sha }
  ' "$candidate" > "$candidate.next"
  mv "$candidate.next" "$candidate"
done

# First deployment and infrastructure changes need the complete stack.
if [[ $infra == true || ! -f .env ]]; then
  "${compose[@]}" --env-file "$candidate" pull
  "${compose[@]}" --env-file "$candidate" up -d --remove-orphans
  api=true
  model=true
else
  "${compose[@]}" --env-file "$candidate" pull "$@"
  "${compose[@]}" --env-file "$candidate" up -d --no-deps "$@"
fi
mv "$candidate" .env

if [[ $api == true && $frontend == false ]]; then
  # Nginx resolves the upstream when loading its configuration.
  "${compose[@]}" exec -T frontend nginx -s reload </dev/null
fi
if [[ $model == true ]]; then
  container=$("${compose[@]}" ps -q call-me-maybe-model)
  for attempt in {1..120}; do
    status=$(docker inspect --format '{{.State.Health.Status}}' "$container")
    [[ $status == healthy ]] && break
    [[ $status == starting ]] || exit 1
    sleep 5
  done
  [[ $status == healthy ]]
fi
"${compose[@]}" ps
docker image prune -f
