from pathlib import Path
import json
from graph_reasoning_research.experiments.config import load_yaml, validate_config

ROOT=Path(__file__).resolve().parents[1]


def test_initial_config_is_not_real_executable():
    cfg=load_yaml(ROOT/"configs/experiments/EXP-001.yaml")
    assert validate_config(cfg)==[]
    assert cfg["mode_policy"]["real_execution_enabled"] is False


def test_recorded_study_does_not_authorise_execution():
    cfg = load_yaml(ROOT / "configs/experiments/EXP-001.yaml")
    assert cfg["status"] == "COMPLETED_EXECUTED_RESULTS_RECORDED"
    cfg["mode_policy"]["real_execution_enabled"] = True
    assert any("disabled" in msg for msg in validate_config(cfg))
    cfg["mode_policy"]["real_execution_enabled"] = False
    cfg["status"] = "UNKNOWN"
    assert any("status" in msg for msg in validate_config(cfg))
