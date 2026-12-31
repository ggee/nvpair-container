#!/bin/sh
set -eu

cd -- "$(dirname -- "$0")"
version=$(cat VERSION)

exec docker build \
    --platform linux/amd64 \
    --build-arg "NVPAIR_VERSION=$version" \
    --tag "greggee/nvpair-container:$version" \
    --tag "ghcr.io/ggee/nvpair-container:$version" \
    .
