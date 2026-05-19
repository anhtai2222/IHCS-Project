"""Train PPO setpoint advisor and export policy to ONNX."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import yaml


def _resolve_device(cfg_device: str) -> str:
    """Return 'cuda', 'cpu', or 'auto' string for SB3."""
    if cfg_device == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    return cfg_device


def train_ppo_setpoint(config_path: str) -> dict:
    """Train PPO policy. Returns metrics dict."""
    with open(config_path) as f:
        cfg = yaml.safe_load(f)

    out_dir = Path(cfg.get("export", {}).get("output_dir",
                   "Phase_1_PC_Training/models/ppo_setpoint"))
    out_dir.mkdir(parents=True, exist_ok=True)

    gpu_cfg = cfg.get("gpu", {})
    device = _resolve_device(gpu_cfg.get("device", "auto"))
    print(f"[ppo] device={device}")

    try:
        from stable_baselines3 import PPO
        from stable_baselines3.common.env_util import make_vec_env
        from stable_baselines3.common.callbacks import EvalCallback, StopTrainingOnNoModelImprovement
        from Phase_1_PC_Training.rl_env.ihcs_gym_env import IHCSEnv
        metrics = _train_sb3(cfg, out_dir, PPO, make_vec_env, IHCSEnv,
                             EvalCallback, StopTrainingOnNoModelImprovement, device)
    except ImportError:
        print("stable-baselines3 / gymnasium not available — using smoke-test stub")
        metrics = _smoke_stub(cfg, out_dir)

    print(f"PPO training done. Output: {out_dir}")
    return metrics


def _train_sb3(cfg, out_dir, PPO, make_vec_env, IHCSEnv,
               EvalCallback, StopTrainingOnNoModelImprovement, device: str) -> dict:
    train_cfg = cfg.get("training", {})
    n_envs = int(train_cfg.get("n_envs", 4))

    env = make_vec_env(lambda: IHCSEnv(cfg), n_envs=n_envs)
    eval_env = make_vec_env(lambda: IHCSEnv(cfg), n_envs=1)

    model = PPO(
        "MlpPolicy", env,
        learning_rate=float(train_cfg.get("learning_rate", 3e-4)),
        n_steps=int(train_cfg.get("n_steps", 2048)),
        batch_size=int(train_cfg.get("batch_size", 256)),
        n_epochs=int(train_cfg.get("n_epochs", 10)),
        gamma=float(train_cfg.get("gamma", 0.99)),
        gae_lambda=float(train_cfg.get("gae_lambda", 0.95)),
        clip_range=float(train_cfg.get("clip_range", 0.2)),
        ent_coef=float(train_cfg.get("ent_coef", 0.01)),
        vf_coef=float(train_cfg.get("vf_coef", 0.5)),
        max_grad_norm=float(train_cfg.get("max_grad_norm", 0.5)),
        device=device,
        verbose=1,
        tensorboard_log=str(out_dir / "tensorboard"),
    )

    total_timesteps = int(train_cfg.get("total_timesteps", 500000))
    patience_episodes = int(train_cfg.get("early_stopping_patience", 50))

    stop_cb = StopTrainingOnNoModelImprovement(
        max_no_improvement_evals=patience_episodes,
        min_evals=10,
        verbose=1,
    )
    eval_cb = EvalCallback(
        eval_env,
        best_model_save_path=str(out_dir / "best_model"),
        log_path=str(out_dir / "eval_logs"),
        eval_freq=max(total_timesteps // 50, 2048),
        n_eval_episodes=10,
        deterministic=True,
        callback_after_eval=stop_cb,
        verbose=1,
    )

    model.learn(total_timesteps=total_timesteps, callback=eval_cb)

    # Load best checkpoint saved by EvalCallback
    best_model_path = out_dir / "best_model" / "best_model.zip"
    if best_model_path.exists():
        model = PPO.load(str(best_model_path), env=env, device=device)
        print(f"Loaded best model from {best_model_path}")

    onnx_path = str(out_dir / "policy.onnx")
    _export_sb3_to_onnx(model, onnx_path)

    return _write_metadata(cfg, out_dir, {
        "method": "sb3_ppo",
        "total_timesteps": total_timesteps,
        "device": device,
    })


def _export_sb3_to_onnx(model, onnx_path: str) -> None:
    obs_dim = model.observation_space.shape[0]
    policy = model.policy
    policy.eval()

    class PolicyWrapper(torch.nn.Module):
        def __init__(self, p):
            super().__init__()
            self.p = p

        def forward(self, obs):
            actions, _, _ = self.p(obs, deterministic=True)
            return actions

    wrapper = PolicyWrapper(policy)
    dummy = torch.zeros(1, obs_dim)
    # dynamo=False: use legacy TorchScript path for SB3 policy compatibility
    torch.onnx.export(wrapper, dummy, onnx_path,
                      input_names=["observation"],
                      output_names=["action"],
                      opset_version=17,
                      dynamo=False,
                      dynamic_axes={"observation": {0: "batch"},
                                    "action": {0: "batch"}})


def _smoke_stub(cfg, out_dir) -> dict:
    """Create a minimal stub ONNX (random weights) for smoke testing."""
    import torch.nn as nn

    obs_dim = len(cfg.get("observation", {}).get("features", [8]))
    if isinstance(obs_dim, list):
        obs_dim = len(obs_dim)

    policy = nn.Sequential(nn.Linear(obs_dim, 64), nn.Tanh(), nn.Linear(64, 1))
    dummy = torch.zeros(1, obs_dim)
    torch.onnx.export(policy, dummy, str(out_dir / "policy.onnx"),
                      input_names=["observation"], output_names=["action"],
                      opset_version=17,
                      dynamo=False,
                      dynamic_axes={"observation": {0: "batch"},
                                    "action": {0: "batch"}})

    return _write_metadata(cfg, out_dir, {"method": "smoke_stub"})


def _write_metadata(cfg, out_dir, extra: dict) -> dict:
    action_cfg = cfg.get("action", {})
    safety_cfg = cfg.get("safety", {})

    obs_space = {
        "features": cfg.get("observation", {}).get("features", []),
        "type": "continuous",
    }
    action_space = {
        "type": action_cfg.get("type", "delta_setpoint"),
        "target": action_cfg.get("target", "setpoint_rpm"),
        "unit": action_cfg.get("unit", "rpm"),
        "min_delta": str(action_cfg.get("min_delta", "[TBD]")),
        "max_delta": str(action_cfg.get("max_delta", "[TBD]")),
        "absolute_min_setpoint": str(action_cfg.get("absolute_min_setpoint", "[TBD]")),
        "absolute_max_setpoint": str(action_cfg.get("absolute_max_setpoint", "[TBD]")),
    }
    safety_envelope = {
        "mode": "advisory_only",
        "human_approval_required": True,
        "plc_write_allowed": False,
        "max_motor_current_a": str(safety_cfg.get("max_motor_current_a", "[TBD]")),
        "max_motor_temp_c": str(safety_cfg.get("max_motor_temp_c", "[TBD]")),
        "clipping_applied": True,
    }

    ts = datetime.now(timezone.utc).isoformat()
    metrics = {"created_at_utc": ts, "model": "ppo_setpoint", **extra}

    (out_dir / "observation_space.json").write_text(json.dumps(obs_space, indent=2))
    (out_dir / "action_space.json").write_text(json.dumps(action_space, indent=2))
    (out_dir / "safety_envelope.json").write_text(json.dumps(safety_envelope, indent=2))
    (out_dir / "reward_config.json").write_text(json.dumps(cfg.get("reward", {}), indent=2))
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))

    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config",
                        default="Phase_1_PC_Training/configs/ppo_setpoint.yaml")
    args = parser.parse_args()
    train_ppo_setpoint(args.config)


if __name__ == "__main__":
    main()
