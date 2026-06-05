#!/usr/bin/env python3
"""Workflow driver for the RISC-V cache experiment skill.

This script intentionally orchestrates the repository's existing tools instead
of duplicating assembler, xsim, or Vivado logic. It adds the lab-specific glue:
standard output locations, rtl/ submission defaults, result auditing, and BRAM
synthesis presets used by the report.
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


TESTS = [
    "program_a_fib",
    "program_b_call",
    "program_c_vowels",
    "matrix_mma",
    "matrix_mmb",
    "matrix_mmc",
    "matrix_mmc_bs8",
    "array_seq",
    "array_rand",
]

DEFAULT_RTL_DIR = "rtl"
DEFAULT_RESULT_ROOT = "build/bram_opt_xc7a200t"
DEFAULT_CLOCK_NS = "10.000"
DEFAULT_SYNTH_DIR = "synth_opt_bram"
DEFAULT_GENERATED_RTL_DIR = "build/bram_opt_xc7a200t/generated_rtl"
DEFAULT_GENERATED_PROGRAM_DIR = "build/bram_opt_xc7a200t/generated_programs"

RUN_MODES = ("default", "sweep", "wave", "optimized")
SIMPLE_ACTIONS = ("status", "check", "generate", "program", "rtl", "all", "analyze", "evidence")
DRY_RUN_ALIASES = tuple(f"dry-{mode}" for mode in ("default", "sweep", "wave"))


@dataclass(frozen=True)
class SynthPreset:
    action: str
    out_dir: str
    l1_size: int
    l1_block: int
    l1_assoc: int
    label: str


SYNTH_PRESETS = {
    "synth-full": SynthPreset(
        action="synth-full",
        out_dir="synth_full_bram",
        l1_size=8192,
        l1_block=32,
        l1_assoc=2,
        label="required final config: L1 8KB / 32B / 2-way + L2",
    ),
    "synth-opt": SynthPreset(
        action="synth-opt",
        out_dir="synth_opt_bram",
        l1_size=8192,
        l1_block=64,
        l1_assoc=4,
        label="practical optimized config: L1 8KB / 64B / 4-way + L2",
    ),
}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root()).as_posix()
    except ValueError:
        return str(path)


def resolve_repo_path(value: str | Path) -> Path:
    path = Path(value)
    if not path.is_absolute():
        path = repo_root() / path
    return path.resolve()


def print_cmd(cmd: list[str], env: dict[str, str] | None = None) -> None:
    if env:
        env_part = " ".join(f"{key}={value}" for key, value in sorted(env.items()))
        print(f"{env_part} " + " ".join(cmd))
    else:
        print(" ".join(cmd))


def run_cmd(cmd: list[str], *, dry_run: bool = False, env: dict[str, str] | None = None) -> int:
    if dry_run:
        print_cmd(cmd, env)
        return 0
    full_env = os.environ.copy()
    if env:
        full_env.update(env)
    print_cmd(cmd, env)
    return subprocess.run(cmd, cwd=repo_root(), env=full_env).returncode


def vivado_cmd() -> str:
    candidates = []
    explicit = os.environ.get("VIVADO")
    if explicit:
        candidates.append(Path(explicit))
    vivado_bin = os.environ.get("XILINX_VIVADO_BIN")
    if vivado_bin:
        for name in ("vivado.bat", "vivado.exe", "vivado"):
            candidates.append(Path(vivado_bin) / name)
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return shutil.which("vivado") or "vivado"


def experiment_output_dir(result_root: Path, mode: str, dry_run: bool) -> Path:
    # Dry-run wrappers are useful for command inspection, but should not replace
    # the canonical data used by the report.
    return result_root / ("_dry_run" if dry_run else "") / mode


def build_experiment_cmd(
    mode: str,
    *,
    result_root: Path,
    rtl_dir: Path,
    dry_run: bool,
    skip_generate: bool,
    no_latest: bool,
) -> list[str]:
    out_dir = experiment_output_dir(result_root, mode, dry_run)
    cmd = [
        sys.executable,
        "-B",
        "tools/run_experiments.py",
        "--mode",
        mode,
        "--rtl-dir",
        rel(rtl_dir),
        "--output-dir",
        rel(out_dir),
    ]
    if dry_run:
        cmd.append("--dry-run")
        if not no_latest:
            cmd.append("--no-latest")
    if skip_generate:
        cmd.append("--skip-generate")
    if no_latest:
        cmd.append("--no-latest")
    return cmd


def run_program_generation(dry_run: bool = False) -> int:
    return run_cmd([sys.executable, "-B", "tools/generate_programs.py"], dry_run=dry_run)


def run_custom_program_generation(
    *,
    name: str,
    matrix_n: int,
    matrix_block_size: int,
    output_dir: Path,
    dry_run: bool = False,
) -> int:
    return run_cmd(
        [
            sys.executable,
            "-B",
            "tools/generate_programs.py",
            "--custom-name",
            name,
            "--matrix-n",
            str(matrix_n),
            "--matrix-block-size",
            str(matrix_block_size),
            "--output-dir",
            rel(output_dir),
        ],
        dry_run=dry_run,
    )


def positive_power_of_two(value: int, label: str) -> None:
    if value <= 0 or value & (value - 1):
        raise SystemExit(f"{label} must be a positive power of two")


def valid_module_name(value: str) -> str:
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_$]*$", value):
        raise SystemExit("module name must be a valid Verilog identifier")
    return value


def validate_cache_geometry(size: int, block: int, assoc: int, label: str) -> int:
    positive_power_of_two(size, f"{label} size")
    positive_power_of_two(block, f"{label} block size")
    positive_power_of_two(assoc, f"{label} associativity")
    if block % 4:
        raise SystemExit(f"{label} block size must be a multiple of 4 bytes")
    line_bytes = block * assoc
    if size % line_bytes:
        raise SystemExit(f"{label} size must be divisible by block_size * associativity")
    return size // line_bytes


def generated_cache_rtl(
    *,
    module_name: str,
    l1_size: int,
    l1_block: int,
    l1_assoc: int,
    l2_size: int,
    l2_block: int,
    l2_assoc: int,
    enable_l2: int,
    main_latency: int,
) -> str:
    l1_sets = validate_cache_geometry(l1_size, l1_block, l1_assoc, "L1")
    l2_sets = validate_cache_geometry(l2_size, l2_block, l2_assoc, "L2")
    if enable_l2 not in (0, 1):
        raise SystemExit("--enable-l2 must be 0 or 1")
    if main_latency <= 0:
        raise SystemExit("--main-latency must be positive")
    valid_module_name(module_name)
    return f"""`timescale 1ns / 1ps
// Generated by agent_skill/riscv-cache-lab/scripts/run_cache_lab.py rtl.
// L1: {l1_size}B, {l1_block}B blocks, {l1_assoc}-way, {l1_sets} sets.
// L2: {l2_size}B, {l2_block}B blocks, {l2_assoc}-way, {l2_sets} sets, enable={enable_l2}.
module {module_name} #(
    parameter MEM_FILE = "",
    parameter MEM_DEPTH_WORDS = 65536,
    parameter L2_HIT_LATENCY = 10,
    parameter MAIN_LATENCY = {main_latency}
) (
    input         clk,
    input         rst,
    input         i_req,
    input  [31:0] i_addr,
    output [31:0] i_rdata,
    output        i_stall,
    input         d_req,
    input         d_we,
    input  [1:0]  d_width,
    input         d_load_sign_ext,
    input  [31:0] d_addr,
    input  [31:0] d_wdata,
    output [31:0] d_rdata,
    output        d_stall,
    output        icache_hit_event,
    output        icache_miss_event,
    output        dcache_hit_event,
    output        dcache_miss_event,
    output        l2_hit_event,
    output        l2_miss_event,
    output        mem_access_event
);
    localparam integer L1_SIZE_BYTES  = {l1_size};
    localparam integer L1_BLOCK_BYTES = {l1_block};
    localparam integer L1_ASSOC       = {l1_assoc};
    localparam integer L1_SETS        = {l1_sets};
    localparam integer L2_SIZE_BYTES  = {l2_size};
    localparam integer L2_BLOCK_BYTES = {l2_block};
    localparam integer L2_ASSOC       = {l2_assoc};
    localparam integer L2_SETS        = {l2_sets};

    cache_memory_system #(
        .MEM_FILE(MEM_FILE),
        .MEM_DEPTH_WORDS(MEM_DEPTH_WORDS),
        .ENABLE_L1(1),
        .ENABLE_L2({enable_l2}),
        .L1_SIZE_BYTES(L1_SIZE_BYTES),
        .L1_BLOCK_BYTES(L1_BLOCK_BYTES),
        .L1_ASSOC(L1_ASSOC),
        .L2_SIZE_BYTES(L2_SIZE_BYTES),
        .L2_BLOCK_BYTES(L2_BLOCK_BYTES),
        .L2_ASSOC(L2_ASSOC),
        .L2_HIT_LATENCY(L2_HIT_LATENCY),
        .MAIN_LATENCY(MAIN_LATENCY)
    ) u_cache (
        .clk(clk),
        .rst(rst),
        .i_req(i_req),
        .i_addr(i_addr),
        .i_rdata(i_rdata),
        .i_stall(i_stall),
        .d_req(d_req),
        .d_we(d_we),
        .d_width(d_width),
        .d_load_sign_ext(d_load_sign_ext),
        .d_addr(d_addr),
        .d_wdata(d_wdata),
        .d_rdata(d_rdata),
        .d_stall(d_stall),
        .icache_hit_event(icache_hit_event),
        .icache_miss_event(icache_miss_event),
        .dcache_hit_event(dcache_hit_event),
        .dcache_miss_event(dcache_miss_event),
        .l2_hit_event(l2_hit_event),
        .l2_miss_event(l2_miss_event),
        .mem_access_event(mem_access_event)
    );
endmodule
"""


def run_cache_rtl_generation(
    *,
    output_dir: Path,
    module_name: str,
    l1_size: int,
    l1_block: int,
    l1_assoc: int,
    l2_size: int,
    l2_block: int,
    l2_assoc: int,
    enable_l2: int,
    main_latency: int,
    dry_run: bool = False,
) -> int:
    text = generated_cache_rtl(
        module_name=module_name,
        l1_size=l1_size,
        l1_block=l1_block,
        l1_assoc=l1_assoc,
        l2_size=l2_size,
        l2_block=l2_block,
        l2_assoc=l2_assoc,
        enable_l2=enable_l2,
        main_latency=main_latency,
    )
    path = output_dir / f"{module_name}.v"
    if dry_run:
        print(f"would write {rel(path)}")
        return 0
    output_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="ascii")
    print(f"generated {rel(path)}")
    return 0


def run_experiment_mode(
    mode: str,
    *,
    result_root: Path,
    rtl_dir: Path,
    dry_run: bool = False,
    skip_generate: bool = False,
    no_latest: bool = False,
) -> int:
    cmd = build_experiment_cmd(
        mode,
        result_root=result_root,
        rtl_dir=rtl_dir,
        dry_run=dry_run,
        skip_generate=skip_generate,
        no_latest=no_latest,
    )
    return run_cmd(cmd, dry_run=False)


def run_experiment_sequence(
    modes: list[str],
    *,
    result_root: Path,
    rtl_dir: Path,
    dry_run: bool = False,
    skip_generate: bool = False,
    no_latest: bool = False,
) -> int:
    for index, mode in enumerate(modes):
        rc = run_experiment_mode(
            mode,
            result_root=result_root,
            rtl_dir=rtl_dir,
            dry_run=dry_run,
            skip_generate=skip_generate or index > 0,
            no_latest=no_latest,
        )
        if rc != 0:
            return rc
    return 0


def synth_env(preset: SynthPreset, *, result_root: Path, clock_ns: str) -> dict[str, str]:
    out_dir = result_root / preset.out_dir
    return {
        "RTL_DIR": rel(resolve_repo_path(DEFAULT_RTL_DIR)),
        "SYNTH_DEFINES": "BRAM_OPT_SYNTH",
        "SYNTH_ENABLE_L2": "1",
        "SYNTH_L1_SIZE_BYTES": str(preset.l1_size),
        "SYNTH_L1_BLOCK_BYTES": str(preset.l1_block),
        "SYNTH_L1_ASSOC": str(preset.l1_assoc),
        "SYNTH_L2_SIZE_BYTES": "65536",
        "SYNTH_L2_BLOCK_BYTES": "64",
        "SYNTH_L2_ASSOC": "4",
        "SYNTH_MEM_DEPTH_WORDS": "65536",
        "SYNTH_CLOCK_PERIOD_NS": clock_ns,
        "SYNTH_OUT_DIR": rel(out_dir),
    }


def run_synth_preset(preset: SynthPreset, *, result_root: Path, dry_run: bool = False, clock_ns: str = DEFAULT_CLOCK_NS) -> int:
    print(f"== {preset.label} ==")
    return run_cmd(
        [vivado_cmd(), "-mode", "batch", "-source", "vivado/run_synth.tcl"],
        dry_run=dry_run,
        env=synth_env(preset, result_root=result_root, clock_ns=clock_ns),
    )


def run_synth_both(*, result_root: Path, dry_run: bool = False, clock_ns: str = DEFAULT_CLOCK_NS) -> int:
    for preset in (SYNTH_PRESETS["synth-full"], SYNTH_PRESETS["synth-opt"]):
        rc = run_synth_preset(preset, result_root=result_root, dry_run=dry_run, clock_ns=clock_ns)
        if rc != 0:
            return rc
    return 0


def run_report_synth(*, result_root: Path, synth_dir: str, dry_run: bool = False, clock_ns: str = DEFAULT_CLOCK_NS) -> int:
    out_dir = result_root / synth_dir
    env = {
        "SYNTH_OUT_DIR": rel(out_dir),
        "SYNTH_CLOCK_PERIOD_NS": clock_ns,
    }
    return run_cmd([vivado_cmd(), "-mode", "batch", "-source", "vivado/report_synth.tcl"], dry_run=dry_run, env=env)


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def csv_path(result_root: Path, mode: str) -> Path:
    return result_root / mode / f"{mode}.csv"


def audit_rows(rows: list[dict[str, str]]) -> tuple[int, int]:
    bad = 0
    for row in rows:
        done = row.get("done", "")
        timeout = row.get("timeout", "")
        x_abort = row.get("x_state_abort", "")
        if done and done != "1":
            bad += 1
        elif timeout == "1" or x_abort == "1":
            bad += 1
    mismatches = 0
    by_test: dict[str, set[str]] = {}
    for row in rows:
        test = row.get("test_short", "")
        tohost = row.get("tohost", "")
        if test and tohost:
            by_test.setdefault(test, set()).add(tohost)
    mismatches = sum(1 for values in by_test.values() if len(values) > 1)
    return bad, mismatches


def analyze_results(result_root: Path) -> int:
    print("| output | csv | rows | bad/timeout/X-state | tohost mismatch groups |")
    print("|---|---|---:|---:|---:|")
    exit_code = 0
    for mode in RUN_MODES:
        path = csv_path(result_root, mode)
        rows = read_csv(path)
        bad, mismatches = audit_rows(rows)
        if not rows or bad or mismatches:
            exit_code = 1
        print(f"| {mode} | `{rel(path)}` | {len(rows)} | {bad} | {mismatches} |")
    return exit_code


def print_missing(items: list[str]) -> None:
    for item in items:
        print(f"  missing {item}")


def check_programs() -> tuple[int, list[str]]:
    missing = []
    for test in TESTS:
        for suffix in (".S", ".mem"):
            path = repo_root() / "programs" / f"{test}{suffix}"
            if not path.exists():
                missing.append(rel(path))
    return len(missing), missing


def check_key_files(result_root: Path, rtl_dir: Path) -> tuple[int, list[str]]:
    required = [
        rtl_dir / "datapath.v",
        rtl_dir / "cache_memory_system.v",
        rtl_dir / "perf_counter.v",
        rtl_dir / "pipeline_regs.v",
        rtl_dir / "bram_1rw.v",
        repo_root() / "tb" / "tb_cache_system.v",
        repo_root() / "tools" / "generate_programs.py",
        repo_root() / "tools" / "run_experiments.py",
        repo_root() / "vivado" / "run_synth.tcl",
        result_root / "summary.md",
    ]
    missing = [rel(path) for path in required if not path.exists()]
    return len(missing), missing


def check_requirements(result_root: Path, rtl_dir: Path) -> int:
    missing_count, missing_programs = check_programs()
    missing_file_count, missing_files = check_key_files(result_root, rtl_dir)
    print("Requirement check")
    print(f"- programs: {len(TESTS)} expected tests, missing files = {missing_count}")
    print_missing(missing_programs)
    print(f"- key RTL/tool/report files missing = {missing_file_count}")
    print_missing(missing_files)
    result_status = analyze_results(result_root)
    return 1 if missing_count or missing_file_count or result_status else 0


def status(result_root: Path, rtl_dir: Path) -> int:
    print(f"Repository: {repo_root()}")
    print(f"RTL dir:    {rel(rtl_dir)}")
    print(f"Result root:{rel(result_root)}")
    print("")
    print("Tool availability")
    print(f"- Python: {sys.executable}")
    print(f"- xvlog:  {shutil.which('xvlog') or os.environ.get('XILINX_VIVADO_BIN') or 'not found'}")
    print(f"- vivado: {vivado_cmd()}")
    print("")
    missing_programs, _ = check_programs()
    missing_files, _ = check_key_files(result_root, rtl_dir)
    print("Repository readiness")
    print(f"- missing program artifacts: {missing_programs}")
    print(f"- missing key files: {missing_files}")
    print("")
    return analyze_results(result_root)


def evidence(result_root: Path, rtl_dir: Path) -> int:
    print("# Agent Skill evidence checklist")
    print("")
    print("## Automation coverage")
    print("- rtl: generate a cache wrapper module with concrete L1/L2 parameters")
    print("- generate: build RV32I assembly and .mem files")
    print("- program: build custom blocked matrix .S/.mem from user N and block size")
    print("- default: run no-cache, L1-only, and L1+L2 experiments")
    print("- sweep: run capacity, block-size, associativity, and locality sweeps")
    print("- wave: collect bounded miss/stall waveform evidence")
    print("- synth-full / synth-opt: run BRAM-oriented Vivado synthesis presets")
    print("- analyze / check: audit CSV results before report writing")
    print("")
    print("## Classmate reuse proof to collect")
    print("- Shared artifact: repository link, archive hash, or chat/file-transfer screenshot")
    print("- Installation context: where the classmate placed agent_skill/riscv-cache-lab")
    print("- Invocation log: terminal command or agent prompt with timestamp")
    print("- Result artifact: generated CSV/Markdown/log path from their machine")
    print("- Effect comparison: manual steps/time before vs skill-assisted steps/time after")
    print("- Short confirmation: classmate name/student ID if allowed, or anonymized initials")
    print("")
    print("## Local paths to cite")
    print(f"- skill: agent_skill/riscv-cache-lab")
    print(f"- rtl: {rel(rtl_dir)}")
    for mode in RUN_MODES:
        print(f"- {mode} CSV: {rel(csv_path(result_root, mode))}")
    print(f"- summary: {rel(result_root / 'summary.md')}")
    return 0


def action_choices() -> list[str]:
    return [
        *SIMPLE_ACTIONS,
        *RUN_MODES,
        "synth-full",
        "synth-opt",
        "synth-both",
        "report-synth",
        *DRY_RUN_ALIASES,
    ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="RISC-V cache lab workflow driver",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "action",
        choices=action_choices(),
        help="Workflow action to run",
    )
    parser.add_argument("--rtl-dir", default=DEFAULT_RTL_DIR, help="RTL directory for xsim runs")
    parser.add_argument("--result-root", default=DEFAULT_RESULT_ROOT, help="Root for CSV/MD/log outputs")
    parser.add_argument("--dry-run", action="store_true", help="Print commands without running Vivado or xsim")
    parser.add_argument("--skip-generate", action="store_true", help="Do not regenerate programs before xsim")
    parser.add_argument("--no-latest", action="store_true", help="Do not update build/experiments latest CSV/MD files")
    parser.add_argument("--clock-ns", default=DEFAULT_CLOCK_NS, help="Vivado synthesis clock period")
    parser.add_argument("--synth-dir", default=DEFAULT_SYNTH_DIR, help="Existing synth directory for report-synth")
    parser.add_argument("--program-name", default="matrix_mmc_custom", help="Custom program base name for the program action")
    parser.add_argument("--matrix-n", type=int, default=32, help="Matrix dimension for the program action")
    parser.add_argument("--matrix-block-size", type=int, default=16, help="Matrix block size for the program action")
    parser.add_argument("--program-out-dir", default=DEFAULT_GENERATED_PROGRAM_DIR, help="Output directory for the program action")
    parser.add_argument("--module-name", default="generated_cache_system", help="Generated Verilog module name for the rtl action")
    parser.add_argument("--rtl-out-dir", default=DEFAULT_GENERATED_RTL_DIR, help="Output directory for the rtl action")
    parser.add_argument("--l1-size", type=int, default=8192, help="L1 capacity in bytes for the rtl action")
    parser.add_argument("--l1-block", type=int, default=32, help="L1 block size in bytes for the rtl action")
    parser.add_argument("--l1-assoc", type=int, default=2, help="L1 associativity for the rtl action")
    parser.add_argument("--l2-size", type=int, default=65536, help="L2 capacity in bytes for the rtl action")
    parser.add_argument("--l2-block", type=int, default=64, help="L2 block size in bytes for the rtl action")
    parser.add_argument("--l2-assoc", type=int, default=4, help="L2 associativity for the rtl action")
    parser.add_argument("--enable-l2", type=int, choices=(0, 1), default=1, help="Whether generated RTL enables L2")
    parser.add_argument("--main-latency", type=int, default=100, help="Main-memory latency for the rtl action")
    return parser


def normalize_action(args: argparse.Namespace) -> str:
    action = args.action
    if action.startswith("dry-"):
        args.dry_run = True
        return action.removeprefix("dry-")
    return action


def main() -> int:
    args = build_parser().parse_args()
    result_root = resolve_repo_path(args.result_root)
    rtl_dir = resolve_repo_path(args.rtl_dir)
    action = normalize_action(args)

    if action == "status":
        return status(result_root, rtl_dir)
    if action == "check":
        return check_requirements(result_root, rtl_dir)
    if action == "generate":
        return run_program_generation(args.dry_run)
    if action == "program":
        return run_custom_program_generation(
            name=args.program_name,
            matrix_n=args.matrix_n,
            matrix_block_size=args.matrix_block_size,
            output_dir=resolve_repo_path(args.program_out_dir),
            dry_run=args.dry_run,
        )
    if action == "rtl":
        return run_cache_rtl_generation(
            output_dir=resolve_repo_path(args.rtl_out_dir),
            module_name=args.module_name,
            l1_size=args.l1_size,
            l1_block=args.l1_block,
            l1_assoc=args.l1_assoc,
            l2_size=args.l2_size,
            l2_block=args.l2_block,
            l2_assoc=args.l2_assoc,
            enable_l2=args.enable_l2,
            main_latency=args.main_latency,
            dry_run=args.dry_run,
        )
    if action == "evidence":
        return evidence(result_root, rtl_dir)
    if action in RUN_MODES:
        return run_experiment_mode(
            action,
            result_root=result_root,
            rtl_dir=rtl_dir,
            dry_run=args.dry_run,
            skip_generate=args.skip_generate,
            no_latest=args.no_latest,
        )
    if action == "all":
        return run_experiment_sequence(
            list(RUN_MODES),
            result_root=result_root,
            rtl_dir=rtl_dir,
            dry_run=args.dry_run,
            skip_generate=args.skip_generate,
            no_latest=args.no_latest,
        )
    if action == "analyze":
        return analyze_results(result_root)
    if action in SYNTH_PRESETS:
        return run_synth_preset(SYNTH_PRESETS[action], result_root=result_root, dry_run=args.dry_run, clock_ns=args.clock_ns)
    if action == "synth-both":
        return run_synth_both(result_root=result_root, dry_run=args.dry_run, clock_ns=args.clock_ns)
    if action == "report-synth":
        return run_report_synth(result_root=result_root, synth_dir=args.synth_dir, dry_run=args.dry_run, clock_ns=args.clock_ns)

    raise AssertionError(f"unhandled action: {action}")


if __name__ == "__main__":
    raise SystemExit(main())
