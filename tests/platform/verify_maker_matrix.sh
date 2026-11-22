#!/bin/bash
# Native ABI smoke tests for every engine runtime shipped in the Linux tarballs.
set -euo pipefail
cd "$(dirname "$0")/../.."
DEST="$(cd .. && pwd)/evidence/matrix"
mkdir -p "$DEST"
PACKAGES="${MAKER_TEST_PACKAGE_DIR:-$PWD/build/release}"
failed=0
for arch in ${MAKER_TEST_ARCHES:-arm64 x86_64}; do
  platform=linux/arm64
  [ "$arch" != x86_64 ] || platform=linux/amd64
  for version in ${MAKER_TEST_VERSIONS:-3.10 3.11 3.12 3.13 3.14}; do
    echo "=== Linux $arch / Python $version"
    if docker run --rm --platform "$platform" \
      -v "$PACKAGES/Sparky-Linux-$arch.tar.gz:/package.tar.gz:ro" \
      -v "$DEST:/evidence" -e ARCH="$arch" -e VERSION="$version" \
      -e QT_QPA_PLATFORM=offscreen -e PYTHONDONTWRITEBYTECODE=1 \
      "python:$version-slim" bash -e -o pipefail -c '
        apt-get update -qq >/dev/null
        apt-get install -y -qq libgl1 libegl1 libxkbcommon0 libfontconfig1 libdbus-1-3 libglib2.0-0 libxrender1 libsm6 libxt6 >/dev/null 2>&1
        mkdir /package
        # Extract all ABIs: tar hard links can refer to a different ABI directory.
        tar -xzf /package.tar.gz -C /package
        cd /package/Sparky
        ./sparky selfcheck maker "/evidence/$ARCH-$VERSION.png" >"/evidence/$ARCH-$VERSION.log" 2>&1
        cad=OpenCascade
        if [ "$ARCH/$VERSION" = arm64/3.10 ]; then cad="basic geometry"; fi
        grep "^Maker .*CAD: $cad | physics: MuJoCo .*hardware step: ok.*polygon added: True" "/evidence/$ARCH-$VERSION.log"
        # The AI helper resolves its own dependencies per Python (app/ai-runtime/<version>).
        ./sparky selfcheck >"/evidence/$ARCH-$VERSION-app.log" 2>&1 || true
        grep -o "anthropic 1.13.0" "/evidence/$ARCH-$VERSION-app.log"
      '; then
      echo "PASS $arch / $version"
    else
      echo "FAIL $arch / $version"
      failed=$((failed + 1))
    fi
  done
done

[ "$failed" -eq 0 ]
