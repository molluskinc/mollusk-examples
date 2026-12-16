#!/usr/bin/env bash
# Inside an R environment with apt binaries of CRAN packages (rocker/r2u):
# installs what tidygeocoder needs, then R CMD check on the patched tree in $1.
set -euo pipefail
apt-get update -qq >/dev/null 2>&1 || true
apt-get install -y -qq --no-install-recommends git r-cran-tibble r-cran-dplyr r-cran-httr r-cran-jsonlite \
  r-cran-progress r-cran-testthat r-cran-knitr r-cran-rmarkdown r-cran-spelling >/dev/null
cd "$1"
R CMD build --no-build-vignettes --no-manual . 2>&1 | tail -2
_R_CHECK_FORCE_SUGGESTS_=false R CMD check --no-manual --ignore-vignettes --no-build-vignettes tidygeocoder_*.tar.gz 2>&1 | tail -15
grep -q '^Status: OK' tidygeocoder.Rcheck/00check.log
