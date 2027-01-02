#!/bin/sh
set -eu

cd -- "$(dirname -- "$0")"
version=$(cat VERSION)

repository="ghcr.io/ggee/nvpair-container"
case "${1-}" in
    ghcr) shift ;;
    dockerhub) repository="docker.io/greggee/nvpair-container"; shift ;;
esac
image="$repository:$version"
latest=""
case "$#:${1-}" in
    0:)
        case "$version" in
            *-alpha*|*-beta*|*-rc*) ;;
            *) latest="$repository:latest" ;;
        esac
        ;;
    1:--latest) latest="$repository:latest" ;;
    1:--no-latest) ;;
    *) printf 'Usage: %s [ghcr|dockerhub] [--latest|--no-latest]\n' "$0" >&2; exit 2 ;;
esac

if [ -n "${WSL_DISTRO_NAME:-}" ] && command -v powershell.exe >/dev/null 2>&1; then
    # Probe the local image before pushing so the WSL fallback cannot retry a push.
    if ! inspect_error=$(docker image inspect "$image" 2>&1 >/dev/null); then
        case "$inspect_error" in
            *"The command 'docker' could not be found in this WSL 2 distro"*)
                printf 'Using Windows Docker Desktop to publish %s\n' "$image"
                export NVPAIR_PUBLISH_IMAGE="$image"
                export NVPAIR_PUBLISH_LATEST="$latest"
                export WSLENV="${WSLENV:+$WSLENV:}NVPAIR_PUBLISH_IMAGE:NVPAIR_PUBLISH_LATEST"
                exec powershell.exe -NoProfile -NonInteractive -Command '
                    Set-Location -LiteralPath $env:SystemRoot -ErrorAction Stop
                    docker --context desktop-linux push $env:NVPAIR_PUBLISH_IMAGE
                    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
                    if (-not $env:NVPAIR_PUBLISH_LATEST) { exit 0 }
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

if [ -z "$latest" ]; then
    exec docker push "$image"
fi
docker push "$image"
docker tag "$image" "$latest"
exec docker push "$latest"
