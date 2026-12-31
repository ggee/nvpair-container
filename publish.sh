#!/bin/sh
set -eu

cd -- "$(dirname -- "$0")"
version=$(cat VERSION)

case "$#:${1-}" in
    0:|1:ghcr) repository="ghcr.io/ggee/nvpair-container" ;;
    1:dockerhub) repository="docker.io/greggee/nvpair-container" ;;
    *) printf 'Usage: %s [ghcr|dockerhub]\n' "$0" >&2; exit 2 ;;
esac
image="$repository:$version"
latest="$repository:latest"

if [ -n "${WSL_DISTRO_NAME:-}" ] && command -v powershell.exe >/dev/null 2>&1; then
    # Probe the local image before pushing so the WSL fallback cannot retry a push.
    if ! inspect_error=$(docker image inspect "$image" 2>&1 >/dev/null); then
        case "$inspect_error" in
            *"The command 'docker' could not be found in this WSL 2 distro"*)
                printf 'Using Windows Docker Desktop to push %s and %s\n' "$image" "$latest"
                export NVPAIR_PUBLISH_IMAGE="$image"
                export NVPAIR_PUBLISH_LATEST="$latest"
                export WSLENV="${WSLENV:+$WSLENV:}NVPAIR_PUBLISH_IMAGE:NVPAIR_PUBLISH_LATEST"
                exec powershell.exe -NoProfile -NonInteractive -Command '
                    Set-Location -LiteralPath $env:SystemRoot -ErrorAction Stop
                    docker --context desktop-linux push $env:NVPAIR_PUBLISH_IMAGE
                    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
                    docker --context desktop-linux tag $env:NVPAIR_PUBLISH_IMAGE $env:NVPAIR_PUBLISH_LATEST
                    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
                    docker --context desktop-linux push $env:NVPAIR_PUBLISH_LATEST
                    exit $LASTEXITCODE
                '
                ;;
            *) printf '%s\n' "$inspect_error" >&2; exit 1 ;;
        esac
    fi
fi

docker push "$image"
docker tag "$image" "$latest"
exec docker push "$latest"
