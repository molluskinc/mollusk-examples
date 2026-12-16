#!/usr/bin/env bash
# Applies the patches to node-geocoder at the pinned commit and runs its test
# suite and the linter on the changed files. Needs git, node >= 18 and npm.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
UPSTREAM=https://github.com/nchaulet/node-geocoder.git
PIN=f66ea8db928d780b5d4268938909f86fba503eef   # main on 2025-10-06
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git clone -q "$UPSTREAM" "$work/node-geocoder"
cd "$work/node-geocoder"
git checkout -q "$PIN"
git -c user.name=ci -c user.email=ci@example.invalid am -q "$here"/patches/*.patch
# The new files in upstream/ must be the ones the patches create.
(cd "$here/upstream" && find . -type f) | while read -r f; do
  diff -u "$here/upstream/$f" "$f" || { echo "upstream/$f differs from the patch"; exit 1; }
done
npm install --no-audit --no-fund --silent
npx jest --maxWorkers=2 ./test
npx eslint lib/geocoder/molluskgeocoder.js lib/geocoderfactory.js lib/httpadapter/fetchadapter.js
echo "node-geocoder: patches apply, tests and lint pass"
