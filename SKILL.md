---
name: riscv-cache-lab
description: Automate and guide this repository's RISC-V experiment 2 cache workflow. Use when working on the lab docx requirements, submitted rtl cache RTL, RV32I test-program generation, Vivado/xsim simulations, no-cache/L1/L1+L2 baselines, parameter sweeps, waveform evidence, BRAM synthesis, performance-counter parsing, or report data validation for the RISC-V cache processor project.
---

# RISC-V Cache Lab

## Scope

Use this skill from the repository root. Use `rtl/` as the submitted RTL directory for simulations, synthesis, and report work. If the optimized implementation was developed in another folder, rename or copy it into `rtl/` before running the skill.

The lab target is experiment 2 from the local lab docx: a 4-stage RV32I pipeline with Harvard L1 I/D caches, optional unified L2, fixed-latency main memory, cache-stall pipeline control, performance counters, required locality tests, parameter exploration, Vivado synthesis, and an optional Agent Skill automation flow.

## Primary Entry Point

Use the bundled workflow driver for repeated operations:

```bash
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py status
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py check
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py rtl --module-name cache_l1_8k_b64_a4 --l1-block 64 --l1-assoc 4
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py generate
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py program --program-name matrix_mmc_n16_bs8 --matrix-n 16 --matrix-block-size 8
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py default
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py sweep
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py wave
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py optimized
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py analyze
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py evidence
```

Use `--dry-run` when Vivado/xsim is unavailable. Backward-compatible aliases `dry-default`, `dry-sweep`, and `dry-wave` are also supported.

Default conventions:

- RTL: `rtl/`
- result root: `build/bram_opt_xc7a200t/`
- default run CSV: `build/bram_opt_xc7a200t/default/default.csv`
- sweep CSV: `build/bram_opt_xc7a200t/sweep/sweep.csv`
- waveform CSV: `build/bram_opt_xc7a200t/wave/wave.csv`
- optimized comparison CSV: `build/bram_opt_xc7a200t/optimized/optimized.csv`
- generated RTL examples: `build/bram_opt_xc7a200t/generated_rtl/`
- generated custom programs: `build/bram_opt_xc7a200t/generated_programs/`
- final summary: `build/bram_opt_xc7a200t/summary.md`

## Workflow

1. Read `references/experiment2-checklist.md` when checking coverage against the docx requirements or writing the report.
2. Run `status` first to see tool availability, expected output files, and current result health.
3. Run `rtl` when a concrete Verilog cache wrapper is needed for a selected cache capacity, block size, and associativity.
4. Run `generate` after changing `tools/generate_programs.py` or assembly expectations.
5. Run `program` when a user asks for a custom blocked matrix program with a specific matrix size and block size.
6. Run `default` for the required no-cache, L1-only, and L1+L2 runs across all 9 programs.
7. Run `sweep` for required capacity/block/associativity exploration and locality comparisons.
8. Run `wave` only for representative cache-miss/stall evidence; keep wave dumps bounded.
9. Run `optimized` when comparing the report's practical optimized L1 config against the required final config.
10. Run `analyze` or `check` before editing report tables; do not invent numbers if CSVs are missing or stale.
11. Run `evidence` when preparing the optional Agent Skill report section or collecting classmate reuse proof.

## Synthesis Workflow

Use BRAM-oriented synthesis presets through the workflow driver:

```bash
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py synth-full
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py synth-opt
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py synth-both
```

These call `vivado/run_synth.tcl` with:

- `RTL_DIR=rtl`
- `SYNTH_DEFINES=BRAM_OPT_SYNTH`
- full `MEM_DEPTH_WORDS=65536`
- L2 enabled as `64KB / 64B / 4-way`

Use `synth-full` for the required `L1 8KB / 32B / 2-way` final configuration, and `synth-opt` for the report's `L1 8KB / 64B / 4-way` practical optimized configuration. Use `report-synth --synth-dir <dir>` to regenerate utilization/timing/power reports from an existing checkpoint.

## Implementation Map

- `rtl/datapath.v`: 4-stage pipeline integration, cache requests, MMIO bypass, stall/flush wiring, performance-counter connections.
- `rtl/pipeline_regs.v`: IF/ID, ID/EX, EX/MEM registers with stall and flush support.
- `rtl/cache_memory_system.v`: functional cache hierarchy model and `BRAM_OPT_SYNTH` synthesis branch.
- `rtl/perf_counter.v`: cycle/instret/stall/flush/cache counters, MMIO register map, `tohost_value`, `program_done`.
- `rtl/bram_1rw.v`: synthesis-oriented synchronous 1RW block RAM template.
- `tb/tb_cache_system.v`: xsim harness, timeout/X-state protection, RESULT parsing source, CPI/hit-rate/AMAT calculation.
- `tools/generate_programs.py`: required RV32I assembly and `.mem` generation.
- `tools/run_experiments.py`: wrapper generation, xsim execution, RESULT parsing, CSV/Markdown output.
- `run_cache_lab.py rtl`: concrete cache wrapper RTL generation from L1/L2 parameters.
- `run_cache_lab.py program`: custom blocked matrix assembly and `.mem` generation from matrix size and block size.
- `vivado/run_synth.tcl`: Vivado batch synthesis with parameterized cache and memory sizes.

## Validation Rules

Before reporting success:

- Verify all required `.S` and `.mem` files exist for the 9 programs.
- If claiming RTL-generation automation, verify the generated module under `build/bram_opt_xc7a200t/generated_rtl/` matches the requested capacity/block/associativity.
- If claiming custom program-generation automation, verify the generated `.S/.mem` pair under `build/bram_opt_xc7a200t/generated_programs/`.
- Verify default runs cover 27 rows: 9 programs × no-cache/L1-only/L1+L2.
- Verify sweep runs include capacity, block size, associativity, block×assoc heatmap, and locality rows.
- Verify every completed simulation has `done=1`, no timeout, no X-state abort, and consistent `tohost` per program.
- Verify synthesis reports include LUT, FF, BRAM, timing slack, and power.
- Cite values from generated CSV, Markdown summaries, or Vivado reports, not from memory.
- For optional classmate reuse credit, cite evidence from another student's run: shared skill artifact, invocation log or agent transcript, generated result file, and a short before/after time or step comparison.

## Common Fixes

- If xsim tools are not on PATH, set `XILINX_VIVADO_BIN` to the Vivado bin directory or use `--dry-run` to inspect commands.
- If a run times out, inspect `pc_out`, `if_id_instr_out`, `dut.u_memsys.state`, `miss_kind`, and `wait_count` in the bounded wave run.
- If synthesis reports BRAM=0 or excessive LUT/FF usage, ensure `RTL_DIR=rtl`, `SYNTH_DEFINES=BRAM_OPT_SYNTH`, and the BRAM-optimized RTL files are present in `rtl/`.
- If report tables disagree with logs, rerun `analyze` and use the CSV under `build/bram_opt_xc7a200t/`, not older `build/experiments/legacy` outputs.
