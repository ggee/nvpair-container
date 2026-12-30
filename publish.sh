#!/bin/sh
set -eu

cd -- "$(dirname -- "$0")"
version=$(cat VERSION)

exec docker push "ghcr.io/ggee/nvpair-container:$version"
