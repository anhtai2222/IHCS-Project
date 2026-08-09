"""Train LSTM anomaly detection model (reconstruction-based) and export to ONNX."""

import argparse
import copy
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
import yaml
from torch.utils.data import DataLoader, TensorDataset

from Phase_1_PC_Training.training.lstm_model import LSTMModel, export_to_onnx


def _resolve_device(cfg_device: str) -> torch.device:
    if cfg_device == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(cfg_device)


def train_lstm_anomaly(config_path: str) -> dict:
    """Train LSTM anomaly model. Returns metrics dict including thresholds."""
    with open(config_path) as f:
        cfg = yaml.safe_load(f)

    out_dir = Path(cfg["paths"]["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    gpu_cfg = cfg.get("gpu", {})
    device = _resolve_device(gpu_cfg.get("device", "auto"))
    use_amp = gpu_cfg.get("mixed_precision", True) and device.type == "cuda"
    num_workers = int(gpu_cfg.get("dataloader_workers", 4)) if device.type == "cuda" else 0
    pin_memory = gpu_cfg.get("pin_memory", True) and device.type == "cuda"

    print(f"[anomaly] device={device}  amp={use_amp}  workers={num_workers}")

    smoke = cfg.get("smoke_test", {})
    if smoke.get("enabled") and not Path(cfg["paths"]["train_windows"]).exists():
        train_windows, val_windows = _make_synthetic_windows(smoke)
        n_features = smoke["n_features"]
        window_size = smoke["window_size"] - 1
        epochs = smoke.get("epochs", 2)
    else:
        train_windows, val_windows, n_features, window_size = _load_windows(cfg)
        epochs = cfg["training"]["epochs"]

    model_cfg = cfg["model"]
    model = LSTMModel(
        input_size=n_features,
        hidden_size=model_cfg["hidden_size"],
        num_layers=model_cfg["num_layers"],
        output_size=n_features,
        dropout=model_cfg.get("dropout", 0.2),
    ).to(device)

    train_cfg = cfg["training"]
    metrics = _train_reconstruction(
        model, train_windows, val_windows,
        epochs=epochs,
        batch_size=train_cfg["batch_size"],
        lr=train_cfg["learning_rate"],
        weight_decay=float(train_cfg.get("weight_decay", 1e-4)),
        patience=train_cfg.get("early_stopping_patience", 20),
        clip=train_cfg.get("clip_grad_norm", 1.0),
        device=device,
        use_amp=use_amp,
        num_workers=num_workers,
        pin_memory=pin_memory,
        lr_scheduler=train_cfg.get("lr_scheduler", "plateau"),
        min_lr=float(train_cfg.get("min_lr", 1e-6)),
    )

    thresholds = _compute_thresholds(model, val_windows, cfg.get("thresholds", {}), device)
    metrics["thresholds"] = thresholds

    onnx_path = str(out_dir / "model.onnx")
    export_to_onnx(model.cpu(), onnx_path, window_size, n_features)

    if device.type == "cuda":
        metrics["gpu"] = torch.cuda.get_device_name(0)
        metrics["gpu_mem_mb"] = round(torch.cuda.max_memory_allocated() / 1e6, 1)

    ts = datetime.now(timezone.utc).isoformat()
    metrics["created_at_utc"] = ts
    metrics["model"] = "lstm_anomaly"
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (out_dir / "thresholds.json").write_text(json.dumps({
        "created_at_utc": ts,
        "method": "reconstruction_mse_percentile",
        **thresholds,
    }, indent=2))
    (out_dir / "window_config.json").write_text(json.dumps(
        {"window_size": window_size, "n_features": n_features}, indent=2))

    print(f"LSTM anomaly trained: val_loss={metrics.get('val_loss_final'):.6f}  "
          f"epochs={metrics.get('epochs_trained')}")
    print(f"Thresholds: {thresholds}")
    return metrics


def _load_windows(cfg: dict):
    train = np.load(cfg["paths"]["train_windows"])["windows"].astype(np.float32)
    val = np.load(cfg["paths"]["val_windows"])["windows"].astype(np.float32)
    return train, val, train.shape[2], train.shape[1] - 1


def _make_synthetic_windows(smoke: dict):
    n = smoke.get("n_samples", 200)
    win = smoke.get("window_size", 20)
    feat = smoke.get("n_features", 8)
    rng = np.random.default_rng(42)
    data = rng.standard_normal((n, win, feat)).astype(np.float32)
    split = int(n * 0.8)
    return data[:split], data[split:]


def _train_reconstruction(model, train_windows, val_windows,
                           epochs, batch_size, lr, weight_decay,
                           patience, clip, device, use_amp,
                           num_workers, pin_memory, lr_scheduler, min_lr):
    loader = DataLoader(
        TensorDataset(torch.from_numpy(train_windows)),
        batch_size=batch_size,
        shuffle=True,
        num_workers=num_workers,
        pin_memory=pin_memory,
        persistent_workers=num_workers > 0,
    )

    optimizer = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=weight_decay)
    criterion = nn.MSELoss()
    scaler = torch.cuda.amp.GradScaler(enabled=use_amp)

    if lr_scheduler == "cosine":
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            optimizer, T_max=epochs, eta_min=min_lr)
    elif lr_scheduler == "plateau":
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            optimizer, mode="min", factor=0.5, patience=max(patience // 3, 3),
            min_lr=min_lr)
    else:
        scheduler = None

    val_t = torch.from_numpy(val_windows).to(device)

    t_start = time.monotonic()
    best_val = float("inf")
    best_state = None
    no_improve = 0
    history = []

    for epoch in range(epochs):
        model.train()
        train_loss = 0.0
        for (xb,) in loader:
            xb = xb.to(device, non_blocking=True)
            optimizer.zero_grad()
            with torch.autocast(device_type=device.type, enabled=use_amp):
                pred = model(xb[:, :-1, :])
                target = xb[:, -1, :]
                loss = criterion(pred, target)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            nn.utils.clip_grad_norm_(model.parameters(), clip)
            scaler.step(optimizer)
            scaler.update()
            train_loss += loss.item() * len(xb)
        train_loss /= len(train_windows)

        model.eval()
        with torch.no_grad():
            with torch.autocast(device_type=device.type, enabled=use_amp):
                val_pred = model(val_t[:, :-1, :])
                val_loss = criterion(val_pred, val_t[:, -1, :]).item()

        if lr_scheduler == "cosine":
            scheduler.step()
        elif lr_scheduler == "plateau":
            scheduler.step(val_loss)

        history.append({"epoch": epoch + 1, "train_loss": train_loss, "val_loss": val_loss})

        if val_loss < best_val:
            best_val = val_loss
            best_state = copy.deepcopy(model.state_dict())
            no_improve = 0
        else:
            no_improve += 1

        # Progress line. A full CPU run on the 35k-window dataset takes tens of
        # minutes; without this the process is silent from start to finish and
        # there is no way to tell training from a hang.
        print(
            f"  epoch {epoch + 1:3d}/{epochs}  train={train_loss:.6f}  "
            f"val={val_loss:.6f}  best={best_val:.6f}  "
            f"lr={optimizer.param_groups[0]['lr']:.2e}  "
            f"no_improve={no_improve}/{patience}  "
            f"[{time.monotonic() - t_start:.0f}s]",
            flush=True,
        )

        if no_improve >= patience:
            print(f"  Early stop at epoch {epoch + 1}")
            break

    # Restore best weights — critical for anti-overfitting
    if best_state is not None:
        model.load_state_dict(best_state)

    return {"val_loss_final": best_val, "epochs_trained": len(history),
            "history": history[-10:]}


def _compute_thresholds(model, val_windows: np.ndarray,
                        threshold_cfg: dict, device: torch.device) -> dict:
    """Compute per-sample reconstruction MSE thresholds from val set."""
    model.eval()
    warn_p = threshold_cfg.get("warning_percentile", 95)
    crit_p = threshold_cfg.get("critical_percentile", 99)

    with torch.no_grad():
        val_t = torch.from_numpy(val_windows).to(device)
        pred = model(val_t[:, :-1, :])
        target = val_t[:, -1, :]
        per_sample_mse = ((pred - target) ** 2).mean(dim=1).cpu().numpy()

    return {
        "warning_threshold": float(np.percentile(per_sample_mse, warn_p)),
        "critical_threshold": float(np.percentile(per_sample_mse, crit_p)),
        "val_mean_mse": float(per_sample_mse.mean()),
        "val_n_samples": len(per_sample_mse),
        "warning_percentile": warn_p,
        "critical_percentile": crit_p,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config",
                        default="Phase_1_PC_Training/configs/lstm_anomaly.yaml")
    args = parser.parse_args()
    train_lstm_anomaly(args.config)


if __name__ == "__main__":
    main()
