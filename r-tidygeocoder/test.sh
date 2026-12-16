#!/usr/bin/env bash
# Applies the patch to tidygeocoder at the pinned commit and runs R CMD check
# (the tests make no HTTP query). Uses docker (rocker/r2u) unless RUN_IN_R=1,
# which runs check-in-r.sh directly (CI does that inside the same image).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
UPSTREAM=https://github.com/jessecambon/tidygeocoder.git
PIN=638a176b929ba65d59c692ea7bc29d68023de900   # main on 2025-03-31
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git clone -q "$UPSTREAM" "$work/tidygeocoder"
cd "$work/tidygeocoder"
git checkout -q "$PIN"
git -c user.name=ci -c user.email=ci@example.invalid am -q "$here"/patches/*.patch
(cd "$here/upstream" && find . -type f) | while read -r f; do
  diff -u "$here/upstream/$f" "$f" || { echo "upstream/$f differs from the patch"; exit 1; }
done
if [ "${RUN_IN_R:-0}" = 1 ]; then
  bash "$here/check-in-r.sh" "$work/tidygeocoder"
else
  chmod -R a+rwX "$work"
  # the container runs as root: give the files back before cleanup
  docker run --rm -v "$work/tidygeocoder:/pkg" -v "$here/check-in-r.sh:/check-in-r.sh:ro" rocker/r2u:jammy \
    bash -c "bash /check-in-r.sh /pkg; s=\$?; chown -R $(id -u):$(id -g) /pkg; exit \$s"
fi
echo "tidygeocoder: patch applies, R CMD check OK"
