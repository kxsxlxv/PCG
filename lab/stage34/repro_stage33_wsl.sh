#!/usr/bin/env bash
# Bounded faithful reproduction of the Stage33 16-building control set in WSL.
# The normal lab cycle stays Windows-native; this is a one-off historical replay.
set -uo pipefail
cd "$(dirname "$0")/../.."   # repo root
export PYTHONPATH=src:lab
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless
LOG=artifacts/stage33_repro.log
mkdir -p artifacts
: > "$LOG"
run(){ echo "=== $* ===" >> "$LOG"; "$@" >> "$LOG" 2>&1; echo "rc=$? :: $*" >> "$LOG"; }
DEC=/tmp/pcg_zero_tile_abi
run g++ -std=c++20 -O2 -Wall -Wextra -Werror lab/zero_tile_abi_check.cpp -o "$DEC"
for s in render_core_shell render_zero_geometry_facades compile_zero_geometry_tile; do
  run python lab/$s.py
done
run python lab/compile_zero_tiles.py --self-test --decoder "$DEC"
run python lab/pack_approved_pilot_zero_tiles.py --decoder "$DEC"
run python lab/render_zero_facade_glsl.py
run python lab/render_zero_facade_glsl.py --detail-candidate
for s in zero_roof_budgets zero_facade_architecture zero_combined_lod zero_architecture_correctness \
         zero_roof_construction zero_balcony_guard_variants zero_recessed_loggias zero_alpha_cutout \
         zero_loggia_repair zero_integrated_cutouts zero_external_balconies; do
  run python lab/$s.py "$DEC"
done
run python lab/material_lab/gpu_lab.py --materials artifacts/l4-material-uv
run python lab/zero_archetypes.py "$DEC"
run python lab/zero_unified_architecture.py "$DEC"
run python lab/zero_photoreal.py
run python lab/zero_natural_architecture.py "$DEC"
run python lab/zero_reference_assets.py --out artifacts/zero-reference-pbr
run python lab/zero_reference_equipment.py --overlay artifacts/zero-reference-pbr --out artifacts/zero-reference-equipment
run python lab/zero_reference_grammar.py "$DEC" --efficient --out artifacts/zero-efficient-grammar
echo "CHAIN_DONE" >> "$LOG"
ls -la artifacts/zero-efficient-grammar >> "$LOG" 2>&1
