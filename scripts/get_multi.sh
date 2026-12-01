#!/usr/bin/env bash
# Download + build MULTI-IFE (CPC licence, not redistributed here). Build runs in WSL/Linux.
set -euo pipefail
cd "$(dirname "$0")/.." && mkdir -p ext/multi && cd ext/multi
[ -f multi.zip ] || curl -sL -o multi.zip "https://data.mendeley.com/public-api/zip/cnrvy8czt7/download/1"
unzip -oq multi.zip -d src && tar xzf src/*/aezr_v1_0.tar.gz -C src
mkdir -p m && tar xf src/Multi-IFE/multi_base/archive/MULTI-IFE-2015 -C m
echo "now build:  (cd ext/multi/m && gfortran -O2 m150304.f95 -o multi)   # in WSL"
