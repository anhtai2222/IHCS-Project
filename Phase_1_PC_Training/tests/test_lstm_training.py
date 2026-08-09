"""Smoke tests for LSTM anomaly training.

As of 2026-05-17, ``TestLSTMDynamicsSmoke`` was removed when ``train_lstm_dynamics``
was archived to ``archive/ppo_legacy/`` (the PPO env was its only consumer).
See ``docs/workflow/DECISION_LOG.md`` entry [2026-05-17].
"""

import json
from pathlib import Path

import pytest
import yaml

CONFIGS_DIR = Path("Phase_1_PC_Training/configs")

pytestmark = pytest.mark.skipif(
    not __import__("importlib").util.find_spec("torch"),
    reason="torch not installed",
)


def _make_config(tmp_path, base_config_name: str, out_dir: str) -> str:
    with open(CONFIGS_DIR / base_config_name) as f:
        cfg = yaml.safe_load(f)
    cfg["paths"]["output_dir"] = out_dir
    cfg["smoke_test"]["enabled"] = True
    cfg["smoke_test"]["epochs"] = 2
    # The trainer only takes the smoke path when the real window files are
    # ABSENT. Once a dataset has actually been built (2026-07-28) those files
    # exist, so without this redirect these smoke tests would silently start a
    # full 200-epoch run on 35k windows. Point them at paths that cannot exist.
    cfg["paths"]["train_windows"] = str(tmp_path / "no_such_train_windows.npz")
    cfg["paths"]["val_windows"] = str(tmp_path / "no_such_val_windows.npz")
    p = tmp_path / base_config_name
    p.write_text(yaml.dump(cfg))
    return str(p)


class TestLSTMAnomalySmoke:
    def test_smoke_train_produces_thresholds(self, tmp_path):
        from Phase_1_PC_Training.training.train_lstm_anomaly import train_lstm_anomaly
        cfg = _make_config(tmp_path, "lstm_anomaly.yaml",
                           str(tmp_path / "anomaly_out"))
        metrics = train_lstm_anomaly(cfg)
        assert "thresholds" in metrics
        t = metrics["thresholds"]
        assert "warning_threshold" in t
        assert "critical_threshold" in t
        assert t["critical_threshold"] >= t["warning_threshold"]

    def test_thresholds_json_exists(self, tmp_path):
        from Phase_1_PC_Training.training.train_lstm_anomaly import train_lstm_anomaly
        cfg = _make_config(tmp_path, "lstm_anomaly.yaml",
                           str(tmp_path / "anom_thr"))
        train_lstm_anomaly(cfg)
        t = json.loads((tmp_path / "anom_thr" / "thresholds.json").read_text())
        assert "warning_threshold" in t
        assert "critical_threshold" in t
        assert "created_at_utc" in t

    def test_anomaly_onnx_exists(self, tmp_path):
        from Phase_1_PC_Training.training.train_lstm_anomaly import train_lstm_anomaly
        cfg = _make_config(tmp_path, "lstm_anomaly.yaml",
                           str(tmp_path / "anom_onnx"))
        train_lstm_anomaly(cfg)
        assert (tmp_path / "anom_onnx" / "model.onnx").exists()
