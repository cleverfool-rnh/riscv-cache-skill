# RISC-V Cache Lab Skill

This skill packages the repeatable parts of experiment 2 into one workflow:
parameterized cache RTL wrapper generation, program generation, Vivado/xsim
experiment runs, parameter sweeps, bounded waveform evidence, BRAM synthesis
presets, and CSV/report audits.

## Quick Use

Run commands from the repository root:

```bash
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py status
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py rtl --module-name cache_l1_8k_b64_a4 --l1-block 64 --l1-assoc 4
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py generate
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py program --program-name matrix_mmc_n16_bs8 --matrix-n 16 --matrix-block-size 8
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py default
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py sweep
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py wave
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py analyze
python agent_skill/riscv-cache-lab/scripts/run_cache_lab.py evidence
```

Use `--dry-run` when Vivado/xsim is not available and you only want to inspect
the generated commands.

Generated reusable artifacts use project-neutral paths:

- Cache RTL wrappers: `build/generated_rtl/`
- Custom assembly and `.mem` files: `build/generated_programs/`

## Automated Scope

- Generates concrete Verilog cache wrapper modules from capacity, block-size,
  and associativity parameters.
- Generates the required RV32I assembly and `.mem` files.
- Generates custom blocked matrix assembly and `.mem` files from user-selected
  matrix size and block size.
- Runs no-cache, L1-only, and L1+L2 baselines for all required programs.
- Runs capacity, block-size, associativity, and locality parameter sweeps.
- Captures bounded I-cache/D-cache miss waveform evidence.
- Runs BRAM-oriented synthesis presets for the required and optimized configs.
- Audits generated CSV files for missing rows, timeout, X-state abort, and
  inconsistent `tohost` values.

## Classmate Reuse Evidence

For the optional reuse bonus, do not only say that another student used it.
Keep a small evidence bundle:

- Shared artifact: GitHub link, archive hash, or screenshot of the shared skill
  directory.
- Invocation proof: their terminal command or agent prompt, with timestamp.
- Result proof: one generated CSV/Markdown/log path from their machine.
- Effect proof: before/after comparison, such as manual steps or minutes saved.
- Confirmation: classmate name/student ID if permitted, or anonymized initials.

The `evidence` action prints a ready-to-copy checklist and local result paths.

## Report Section Template

Use a short report section with these points:

1. Skill design: prompt/config files plus `run_cache_lab.py` workflow driver.
2. Implemented functions: list the automated functions from the scope
   above.
3. Efficiency gain: compare manual parameter changes and repeated simulations
   against one command or one agent prompt.
4. Reuse evidence: include the classmate evidence bundle if claiming the extra
   reuse credit.
