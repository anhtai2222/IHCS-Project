"""Tests for PPO gym environment and training smoke test."""

import json
from pathlib import Path

import numpy as np
import pytest
import yaml

CONFIGS_DIR = Path("Phase_1_PC_Training/configs")


def _ppo_cfg():
    with open(CONFIGS_DIR / "ppo_setpoint.yaml") as f:
        return yaml.safe_load(f)


@pytest.mark.skipif(
    not __import__("importlib").util.find_spec("gymnasium"),
    reason="gymnasium not installed",
)
class TestIHCSEnv:
    def setup_method(self):
        from Phase_1_PC_Training.rl_env.ihcs_gym_env import IHCSEnv
        self.env = IHCSEnv(_ppo_cfg())

    def test_reset_returns_obs_and_info(self):
        obs, info = self.env.reset(seed=0)
        assert obs.shape == (8,)
        assert isinstance(info, dict)

    def test_obs_in_observation_space(self):
        obs, _ = self.env.reset(seed=1)
        assert self.env.observation_space.contains(obs)

    def test_action_space_is_delta_setpoint(self):
        low = self.env.action_space.low[0]
        high = self.env.action_space.high[0]
        assert low < 0, "min_delta must be negative"
        assert high > 0, "max_delta must be positive"
        assert self.env.action_space.shape == (1,), "Action must be 1D (scalar delta)"

    def test_step_returns_correct_tuple(self):
        self.env.reset(seed=2)
        action = self.env.action_space.sample()
        obs, reward, terminated, truncated, info = self.env.step(action)
        assert obs.shape == (8,)
        assert isinstance(reward, float)
        assert isinstance(terminated, bool)
        assert isinstance(truncated, bool)

    def test_no_plc_write_in_env(self):
        for attr in ("write_register", "write_coil", "write_registers"):
            assert not hasattr(self.env, attr)

    def test_episode_completes(self):
        obs, _ = self.env.reset(seed=3)
        done = False
        steps = 0
        while not done:
            obs, reward, done, trunc, _ = self.env.step(
                self.env.action_space.sample()
            )
            done = done or trunc
            steps += 1
            if steps > 1000:
                break
        assert steps > 0


def _smoke_ppo_cfg(tmp_path, name="ppo_out"):
    """Build a minimal PPO config with tiny timestep count for smoke tests."""
    cfg = yaml.safe_load((CONFIGS_DIR / "ppo_setpoint.yaml").read_text())
    cfg["export"] = {"output_dir": str(tmp_path / name)}
    cfg.setdefault("training", {})["total_timesteps"] = 512  # fast smoke test
    cfg["training"]["n_steps"] = 128
    cfg_path = tmp_path / f"{name}.yaml"
    cfg_path.write_text(yaml.dump(cfg))
    return str(cfg_path)


class TestPPOTrainingSmoke:
    def test_smoke_train_produces_outputs(self, tmp_path):
        """Verify train_ppo_setpoint produces all required output files."""
        from Phase_1_PC_Training.training.train_ppo_setpoint import train_ppo_setpoint

        metrics = train_ppo_setpoint(_smoke_ppo_cfg(tmp_path, "ppo_out"))
        assert "model" in metrics
        assert (tmp_path / "ppo_out" / "policy.onnx").exists()
        assert (tmp_path / "ppo_out" / "action_space.json").exists()
        assert (tmp_path / "ppo_out" / "safety_envelope.json").exists()

    def test_action_space_json_has_no_plc(self, tmp_path):
        from Phase_1_PC_Training.training.train_ppo_setpoint import train_ppo_setpoint

        train_ppo_setpoint(_smoke_ppo_cfg(tmp_path, "ppo_out2"))

        action_space = json.loads((tmp_path / "ppo_out2" / "action_space.json").read_text())
        assert action_space["type"] in ("delta_setpoint", "setpoint"), \
            "Action must be delta_setpoint or setpoint, not a low-level command"

    def test_safety_envelope_advisory_only(self, tmp_path):
        from Phase_1_PC_Training.training.train_ppo_setpoint import train_ppo_setpoint

        train_ppo_setpoint(_smoke_ppo_cfg(tmp_path, "ppo_out3"))

        envelope = json.loads((tmp_path / "ppo_out3" / "safety_envelope.json").read_text())
        assert envelope["mode"] == "advisory_only"
        assert envelope["human_approval_required"] is True
        assert envelope["plc_write_allowed"] is False
