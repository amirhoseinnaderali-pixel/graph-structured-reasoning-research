from pathlib import Path
from graph_reasoning_research.experiments.config import load_yaml
from graph_reasoning_research.experiments.runner import run_mock

ROOT=Path(__file__).resolve().parents[1]


def test_mock_end_to_end(tmp_path):
    cfg=load_yaml(ROOT/"configs/experiments/validation.yaml")
    out=tmp_path/"mock.jsonl"
    rows=run_mock(cfg,out)
    assert rows
    assert all(r["metadata"]["validation_only"] for r in rows)
    assert out.exists()


def test_denied_modes_and_protected_outputs(tmp_path):
    import pytest
    import subprocess
    import sys
    study = load_yaml(ROOT / "configs/experiments/EXP-001.yaml")
    mock = load_yaml(ROOT / "configs/experiments/validation.yaml")
    with pytest.raises(ValueError):
        run_mock(study, tmp_path / "denied.jsonl")
    with pytest.raises(ValueError):
        run_mock(mock, tmp_path / "results/raw/fake.jsonl")
    out = tmp_path / "smoke.jsonl"
    run_mock(mock, out)
    with pytest.raises(FileExistsError):
        run_mock(mock, out)
    for mode, config in [("mock", "EXP-001"), ("real", "validation")]:
        result = subprocess.run([sys.executable, "scripts/run_experiment.py", "--mode", mode,
                                 "--config", f"configs/experiments/{config}.yaml"],
                                cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 2 and "disabled" in result.stdout
    dest = tmp_path / "summary.json"
    result = subprocess.run([sys.executable, "scripts/analyze_results.py", "--input", str(out),
                             "--output", str(dest)], cwd=ROOT, text=True, capture_output=True)
    assert result.returncode != 0 and "non-validation" in result.stderr
    assert not dest.exists()
