# Experiment 2 Requirement Map

Use this reference when checking the project against the local lab docx, preparing report sections, or deciding which workflow command to run.

## 1. Required Architecture

| Docx requirement | Current implementation |
|---|---|
| 4-stage RV32I pipeline | `rtl/datapath.v`, `pipeline_regs.v`; stages are IF, ID, EX, MEM/WB. |
| IF uses I-Cache | `datapath.v` sends `i_req = !rst`, `i_addr = pc` into `cache_memory_system`. |
| MEM uses D-Cache | EX/MEM address and store data drive `d_req`, `d_we`, `d_addr`, `d_wdata`. |
| L1 Harvard cache | Separate L1 I and L1 D arrays in `cache_memory_system.v`. |
| L1 default parameters | 8KB, 32B block, 2-way via top-level parameters. |
| L1 replacement | Age-based LRU/approximate LRU: `touch_l1i`, `touch_l1d`, victim selectors. |
| D-Cache write policy | L1 write-through plus write-allocate; see `write_l1d_hit`, `fill_l1d_line`, `write_lower_word`. |
| Optional L2 | Unified 64KB, 64B, 4-way model with dirty bits and write-back. |
| Main memory latency | `MAIN_LATENCY = 100`; no-cache mode uses direct main-memory wait paths. |

## 2. Pipeline and Cache Interaction

Required behavior:

- I-Cache miss freezes PC and IF/ID.
- I-Cache miss inserts a bubble by clearing ID/EX control when D-Cache is not already stalling.
- D-Cache miss freezes IF/ID, ID/EX, and EX/MEM.
- Waiting load/store must not repeatedly commit.

Implementation checkpoints:

- `datapath.v`: `stall_pc = hazard_stall_pc | icache_stall | dcache_stall`
- `datapath.v`: `stall_if_id = hazard_stall_if_id | icache_stall | dcache_stall`
- `datapath.v`: `flush_id_ex = hazard_flush_id_ex | (icache_stall & !dcache_stall)`
- `datapath.v`: `id_ex_stall = dcache_stall`
- `datapath.v`: `ex_mem_stall = dcache_stall`
- `datapath.v`: `wb_reg_write = ex_mem_valid & ex_mem_reg_write & !dcache_stall`

Waveform evidence should include at least one I miss and one D miss. The standard workflow is:

```bash
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py wave
```

## 3. Performance Counters and MMIO

Counters implemented in `rtl/perf_counter.v`:

- `cycle_count`
- `instret_count`
- `stall_count`
- `flush_count`
- `icache_hits`, `icache_misses`
- `dcache_hits`, `dcache_misses`
- `l2_hits`, `l2_misses`
- `mem_accesses`

MMIO map:

| Address range | Meaning |
|---|---|
| `0xff00`-`0xff18` | Low 32 bits of cache and memory counters. |
| `0xff20`-`0xff34` | Cycle, instret, stall, and flush counters. |
| `0xff40`-`0xff58` | High 32 bits of cache and memory counters. |
| `0xfff8` | `tohost_value`, written by test programs as final result. |
| `0xfffc` | `program_done`, written by test programs to stop testbench. |

`tb/tb_cache_system.v` computes and prints:

- I/D/L2 hit rates
- CPI
- AMAT
- cycles and instruction count
- `tohost` and `done`
- timeout and X-state abort diagnostics

## 4. Required Test Programs

All programs must exist as both `.S` and `.mem` under `programs/`.

| Requirement | Program | Locality purpose |
|---|---|---|
| Program A | `program_a_fib` | Short loop, strong instruction time locality. |
| Program B | `program_b_call` | Nested call/return, stack access, control flow. |
| Program C | `program_c_vowels` | Sequential byte loads, data spatial locality. |
| MMA | `matrix_mma` | `i,j,k`; B matrix column-like stride hurts locality. |
| MMB | `matrix_mmb` | `i,k,j`; B matrix row access improves locality. |
| MMC | `matrix_mmc` | 16x16 blocking reuses A/B/C sub-blocks. |
| Optional block compare | `matrix_mmc_bs8` | 8x8 blocking comparison. |
| Sequential array | `array_seq` | 1KB sequential access, spatial locality. |
| Random array | `array_rand` | Same data footprint with weak access order locality. |

Regenerate programs with:

```bash
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py generate
```

Generate a custom blocked matrix program with user-selected matrix size and
block size with:

```bash
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py program --program-name matrix_mmc_n16_bs8 --matrix-n 16 --matrix-block-size 8
```

## 5. Required Experiments

| Requirement | Workflow command | Expected output |
|---|---|---|
| No-cache baseline, L1-only, L1+L2 for every program | `run_cache_lab.py default` | `build/bram_opt_xc7a200t/default/default.csv`, 27 rows. |
| Single-parameter sweeps | `run_cache_lab.py sweep` | Capacity 4/8/16KB, block 16/32/64B, assoc 1/2/4 rows. |
| Block size × associativity relation | `run_cache_lab.py sweep` | 3x3 MMC heatmap rows at fixed 8KB capacity. |
| Locality comparison | `run_cache_lab.py sweep` | Fibonacci, array sequential, array random under `locality_final`. |
| Waveform evidence | `run_cache_lab.py wave` | I-miss and D-miss bounded wave runs. |
| Practical optimized comparison | `run_cache_lab.py optimized` | Required config vs 8KB/64B/4-way vs 16KB/64B/4-way. |
| Parameterized cache RTL generation | `run_cache_lab.py rtl --module-name cache_l1_8k_b64_a4 --l1-block 64 --l1-assoc 4` | Concrete Verilog wrapper under `build/generated_rtl/`. |

Audit outputs with:

```bash
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py analyze
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py check
```

## 6. Current Result Snapshot

`build/bram_opt_xc7a200t/summary.md` records the report data set:

- default rows: 27, no timeout/X-state/tohost mismatch
- sweep rows: 30, no timeout/X-state/tohost mismatch
- wave rows: 2, no timeout/X-state/tohost mismatch
- optimized rows: 27, no timeout/X-state/tohost mismatch

Performance summary:

- required final config `L1 8KB / 32B / 2-way + L2`: 4,400,269 total cycles across 9 tests, average CPI 3.4523
- practical optimized config `L1 8KB / 64B / 4-way + L2`: 4,331,842 total cycles, average CPI 3.3212
- `L1 16KB / 64B / 4-way + L2`: 4,330,995 total cycles, only 847 cycles better than 8KB optimized

Synthesis summary:

- `synth_full_bram`: 6,647 LUT, 11,171 FF, 84 BRAM, WNS +3.489ns, power 0.392W
- `synth_opt_bram`: 4,545 LUT, 5,917 FF, 84 BRAM, WNS +3.498ns, power 0.358W
- prior behavior-array synthesis had BRAM=0 and reached 85,003 LUT / 83,982 FF for the optimized scaled run

## 7. Report Checklist

Before finalizing the report, verify that it includes:

- cache microarchitecture figure and parameters
- controller state machine and miss-handling explanation
- pipeline stall/bubble interaction with cache misses
- performance counter and MMIO explanation
- all required test programs and expected `tohost` results
- no-cache baseline and speedups
- locality analysis for Fibonacci, vowel scan/array, random array, and matrix orders
- parameter exploration tables or charts
- at least two association/locality charts
- waveform evidence for cache miss plus pipeline stall
- Vivado utilization/timing/power synthesis results
- Agent Skill design and usage section if optional skill credit is claimed
- classmate reuse evidence if claiming the extra reuse credit: shared artifact proof, invocation log or agent transcript, generated result artifact, and before/after efficiency comparison
