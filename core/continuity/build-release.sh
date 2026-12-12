#!/usr/bin/env bash
# Run when changing the shared engine. Build from the same sources for both hosts.
set -euo pipefail
cd "$(dirname -- "$0")"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
mkdir -p bin
for platform in amd64:x86_64 arm64:aarch64; do
    name=paqet-resume-${platform#*:}
    GOOS=linux GOARCH=${platform%:*} CGO_ENABLED=0 go build -buildvcs=false -mod=readonly \
        -trimpath -ldflags="-s -w" -o "$stage/$name" ./cmd
    gzip -n -9 -c "$stage/$name" > "bin/$name.gz"
done
(cd "$stage" && sha256sum paqet-resume-*) >bin/SHA256SUMS
sha256sum go.mod cmd/*.go engine/*.go > bin/SOURCES
cp "$(go env GOROOT)/LICENSE" bin/LICENSE-Go
