#!/usr/bin/env python3
from __future__ import annotations

import argparse
from uuid import uuid4
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from graph_reasoning_research.experiments.config import load_yaml, validate_config
from graph_reasoning_research.experiments.runner import run_mock


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="configs/experiments/validation.yaml")
    parser.add_argument("--mode", choices=["mock", "real"], default="mock")
    args = parser.parse_args()
    config = load_yaml(ROOT / args.config)
    failures = validate_config(config)
    if failures:
        print("CONFIG INVALID")
        for failure in failures:
            print(f"- {failure}")
        return 1
    if args.mode == "real":
        print("Real runs are disabled in this public runner. Check scripts/preflight.py for prerequisites.")
        return 2
    if config["mode_policy"].get("mock_allowed") is not True:
        print("Mock execution disabled. Use configs/experiments/validation.yaml.")
        return 2
    output = ROOT / "results/validation" / f"EXP-001-mock-{uuid4().hex}.jsonl"
    rows = run_mock(config, output)
    print(json.dumps({"status": "validation_only", "records": len(rows), "path": str(output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
