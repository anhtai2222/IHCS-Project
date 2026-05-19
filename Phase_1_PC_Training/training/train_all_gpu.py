"""
AWS GPU training orchestrator — trains all active IHCS models in sequence.

As of 2026-05-17, only LSTM anomaly is trained here. LSTM dynamics and PPO
setpoint were archived to ``archive/ppo_legacy/`` when the project pivoted
to Linear MPC. See ``docs/workflow/DECISION_LOG.md`` entry [2026-05-17].

Usage:
    python -m Phase_1_PC_Training.training.train_all_gpu
    python -m Phase_1_PC_Training.training.train_all_gpu --only lstm_anomaly
"""

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import torch


def _print_gpu_info():
    if torch.cuda.is_available():
        name = torch.cuda.get_device_name(0)
        mem_gb = torch.cuda.get_device_properties(0).total_memory / 1e9
        print(f"GPU: {name}  ({mem_gb:.1f} GB VRAM)")
    else:
        print("No CUDA GPU detected — training on CPU")


def _elapsed(t0: float) -> str:
    s = int(time.time() - t0)
    return f"{s // 60}m{s % 60:02d}s"


def train_all(only: str | None = None):
    print("=" * 60)
    print("IHCS GPU Training Orchestrator")
    print(f"Started: {datetime.now(timezone.utc).isoformat()}")
    _print_gpu_info()
    print("=" * 60)

    results = {}
    t_total = time.time()

    steps = [
        ("lstm_anomaly",
         "Phase_1_PC_Training/configs/lstm_anomaly.yaml",
         "Phase_1_PC_Training.training.train_lstm_anomaly",
         "train_lstm_anomaly"),
    ]

    for name, config, module_path, fn_name in steps:
        if only and name != only:
            continue

        print(f"\n{'─' * 60}")
        print(f"[START] {name}  ({datetime.now().strftime('%H:%M:%S')})")
        t0 = time.time()

        try:
            import importlib
            mod = importlib.import_module(module_path)
            fn = getattr(mod, fn_name)
            metrics = fn(config)
            results[name] = {"status": "ok", "elapsed": _elapsed(t0), **metrics}
            print(f"[DONE]  {name}  elapsed={_elapsed(t0)}")
        except Exception as e:
            results[name] = {"status": "error", "error": str(e), "elapsed": _elapsed(t0)}
            print(f"[FAIL]  {name}: {e}", file=sys.stderr)

    print(f"\n{'=' * 60}")
    print(f"All done. Total elapsed: {_elapsed(t_total)}")
    print("\nSummary:")
    for name, r in results.items():
        status = r["status"]
        elapsed = r.get("elapsed", "?")
        if status == "ok":
            val = r.get("val_loss_final", r.get("total_timesteps", ""))
            print(f"  ✓ {name:<20} {elapsed:<10} val={val}")
        else:
            print(f"  ✗ {name:<20} {elapsed:<10} ERROR: {r.get('error', '')}")

    out_path = Path("Phase_1_PC_Training/models/train_all_results.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(
        {"run_at": datetime.now(timezone.utc).isoformat(), "results": results},
        indent=2
    ))
    print(f"\nResults saved: {out_path}")

    failed = [n for n, r in results.items() if r["status"] != "ok"]
    if failed:
        print(f"\nFailed steps: {failed}", file=sys.stderr)
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Train all active IHCS models on GPU")
    parser.add_argument("--only", choices=["lstm_anomaly"],
                        help="Train only one model")
    args = parser.parse_args()
    train_all(only=args.only)


if __name__ == "__main__":
    main()
