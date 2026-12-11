#!/bin/bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
cd "$root"
rm -rf dist
mkdir -p dist/server dist/.openai
node scripts/build-inline.mjs
cp .openai/hosting.json dist/.openai/hosting.json
