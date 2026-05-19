"""Train LSTM dynamics model (next-step prediction) and export to ONNX."""

import argparse
import copy
import json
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


def train_lstm_dynamics(config_path: str) -> dict:
    """Train LSTM dynamics model. Returns metrics dict."""
    with open(config_path) as f:
        cfg = yaml.safe_load(f)

    out_dir = Path(cfg["paths"]["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)

    gpu_cfg = cfg.get("gpu", {})
    device = _resolve_device(gpu_cfg.get("device", "auto"))
    use_amp = gpu_cfg.get("mixed_precision", True) and device.type == "cuda"
    num_workers = int(gpu_cfg.get("dataloader_workers", 4)) if device.type == "cuda" else 0
    pin_memory = gpu_cfg.get("pin_memory", True) and device.type == "cuda"

    print(f"[dynamics] device={device}  amp={use_amp}  workers={num_workers}")

    smoke = cfg.get("smoke_test", {})
    if smoke.get("enabled") and not Path(cfg["paths"]["train_windows"]).exists():
        train_X, train_y, val_X, val_y = _make_synthetic_data(smoke)
        n_features = smoke["n_features"]
        window_size = train_X.shape[1]
        epochs = smoke.get("epochs", 2)
    else:
        train_X, train_y, val_X, val_y, n_features, window_size = _load_data(cfg)
        epochs = cfg["training"]["epochs"]

    model_cfg = cfg["model"]
    model = LSTMModel(
        input_size=n_features,
        hidden_size=model_cfg["hidden_size"],
        num_layers=model_cfg["num_layers"],
        output_size=model_cfg.get("output_size", n_features),
        dropout=model_cfg.get("dropout", 0.2),
    ).to(device)

    train_cfg = cfg["training"]
    metrics = _train(
        model, train_X, train_y, val_X, val_y,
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

    onnx_path = str(out_dir / "model.onnx")
    export_to_onnx(model.cpu(), onnx_path, window_size, n_features)

    if device.type == "cuda":
        metrics["gpu"] = torch.cuda.get_device_name(0)
        metrics["gpu_mem_mb"] = round(torch.cuda.max_memory_allocated() / 1e6, 1)

    metrics["created_at_utc"] = datetime.now(timezone.utc).isoformat()
    metrics["model"] = "lstm_dynamics"
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    (out_dir / "window_config.json").write_text(json.dumps(
        {"window_size": window_size, "n_features": n_features}, indent=2))

    print(f"LSTM dynamics trained: val_loss={metrics.get('val_loss_final'):.6f}  "
          f"epochs={metrics.get('epochs_trained')}")
    print(f"ONNX exported: {onnx_path}")
    return metrics


def _load_data(cfg: dict):
    train_data = np.load(cfg["paths"]["train_windows"])["windows"].astype(np.float32)
    val_data = np.load(cfg["paths"]["val_windows"])["windows"].astype(np.float32)
    X_tr, y_tr = train_data[:, :-1, :], train_data[:, -1, :]
    X_v, y_v = val_data[:, :-1, :], val_data[:, -1, :]
    n_feat = train_data.shape[2]
    win = X_tr.shape[1]
    return X_tr, y_tr, X_v, y_v, n_feat, win


def _make_synthetic_data(smoke: dict):
    n = smoke.get("n_samples", 200)
    win = smoke.get("window_size", 20)
    feat = smoke.get("n_features", 8)
    rng = np.random.default_rng(42)
    data = rng.standard_normal((n, win, feat)).astype(np.float32)
    X, y = data[:, :-1, :], data[:, -1, :]
    split = int(n * 0.8)
    return X[:split], y[:split], X[split:], y[split:]


def _train(model, X_tr, y_tr, X_v, y_v, epochs, batch_size, lr, weight_decay,
           patience, clip, device, use_amp, num_workers, pin_memory,
           lr_scheduler, min_lr):
    loader = DataLoader(
        TensorDataset(torch.from_numpy(X_tr), torch.from_numpy(y_tr)),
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

    val_X_t = torch.from_numpy(X_v).to(device)
    val_y_t = torch.from_numpy(y_v).to(device)

    best_val = float("inf")
    best_state = None
    no_improve = 0
    history = []

    for epoch in range(epochs):
        model.train()
        train_loss = 0.0
        for xb, yb in loader:
            xb, yb = xb.to(device, non_blocking=True), yb.to(device, non_blocking=True)
            optimizer.zero_grad()
            with torch.autocast(device_type=device.type, enabled=use_amp):
                pred = model(xb)
                loss = criterion(pred, yb)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            nn.utils.clip_grad_norm_(model.parameters(), clip)
            scaler.step(optimizer)
            scaler.update()
            train_loss += loss.item() * len(xb)
        train_loss /= len(X_tr)

        model.eval()
        with torch.no_grad():
            with torch.autocast(device_type=device.type, enabled=use_amp):
                val_pred = model(val_X_t)
                val_loss = criterion(val_pred, val_y_t).item()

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
            if no_improve >= patience:
                print(f"  Early stop at epoch {epoch + 1}")
                break

    # Restore best weights — critical for anti-overfitting
    if best_state is not None:
        model.load_state_dict(best_state)

    return {
        "val_loss_final": best_val,
        "epochs_trained": len(history),
        "history": history[-10:],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config",
                        default="Phase_1_PC_Training/configs/lstm_dynamics.yaml")
    args = parser.parse_args()
    train_lstm_dynamics(args.config)


if __name__ == "__main__":
    main()
