"""CLI: train active IHCS models.

As of 2026-05-17, the only model trained from this CLI is ``lstm_anomaly``.
``lstm_dynamics`` and ``ppo`` were archived to ``archive/ppo_legacy/`` when the
project pivoted from PPO to Linear MPC. See DECISION_LOG.md entry [2026-05-17].
"""

import argparse
import json
import sys


_MODELS = ("lstm_anomaly", "all")


def main():
    parser = argparse.ArgumentParser(description="IHCS model training")
    parser.add_argument(
        "model",
        choices=_MODELS,
        help="Which model to train (or 'all' for all active models)",
    )
    parser.add_argument("--lstm-anomaly-config", default="Phase_1_PC_Training/configs/lstm_anomaly.yaml")
    args = parser.parse_args()

    results = {}
    failed = []

    if args.model in ("lstm_anomaly", "all"):
        from Phase_1_PC_Training.training.train_lstm_anomaly import train_lstm_anomaly
        print("Training LSTM anomaly...")
        try:
            results["lstm_anomaly"] = train_lstm_anomaly(args.lstm_anomaly_config)
            print(f"lstm_anomaly: {json.dumps(results['lstm_anomaly'], default=str)[:200]}")
        except Exception as e:
            print(f"lstm_anomaly FAILED: {e}")
            failed.append("lstm_anomaly")

    if failed:
        print(f"\nFailed: {failed}")
        sys.exit(1)
    print("\nAll training complete.")


if __name__ == "__main__":
    main()
