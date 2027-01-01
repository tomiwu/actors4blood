#!/usr/bin/env bash
# Install the pinned Java runtime and the TLA+ tools. Each download must match its SHA-256 value.
set -euo pipefail
DEST="${1:?usage: install-model-tools.sh DESTINATION_DIRECTORY}"
TLA_URL=https://github.com/tlaplus/tlaplus/releases/download/v1.8.0/tla2tools.jar
TLA_SHA256=31fe0a81bb10c68f42b1a3fbfb9b3134122e866bfe6191869291b4d41a55191c
JRE_URL='https://github.com/adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B2/OpenJDK25U-jre_x64_linux_hotspot_25.0.5.1_2.tar.gz'
JRE_SHA256=2edef9e4f81ec5ee426d023336d4cfbd7b4644e99884e7a73a6a867b70b17acf

[ "$(uname -s)-$(uname -m)" = Linux-x86_64 ] || { echo "install-model-tools: only Linux x86_64 has a pinned Java checksum" >&2; exit 1; }
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

fetch() {
  curl -fsSL --retry 5 -o "$work/$1" "$2"
  echo "$3  $work/$1" | sha256sum -c -
}

fetch tla2tools.jar "$TLA_URL" "$TLA_SHA256"
fetch jre.tar.gz "$JRE_URL" "$JRE_SHA256"
rm -rf "$DEST"
mkdir -p "$DEST/jre" "$DEST/bin"
tar -xzf "$work/jre.tar.gz" -C "$DEST/jre" --strip-components=1
install -m 644 "$work/tla2tools.jar" "$DEST/tla2tools.jar"
ln -s ../jre/bin/java "$DEST/bin/java"
"$DEST/bin/java" -version
