"""Shared LSTM model architecture for dynamics and anomaly detection."""

import torch
import torch.nn as nn


class LSTMModel(nn.Module):
    """Sequence-to-sequence LSTM used for both dynamics prediction and anomaly (reconstruction)."""

    def __init__(self, input_size: int, hidden_size: int, num_layers: int,
                 output_size: int, dropout: float = 0.0):
        super().__init__()
        self.hidden_size = hidden_size
        self.num_layers = num_layers
        self.lstm = nn.LSTM(
            input_size=input_size,
            hidden_size=hidden_size,
            num_layers=num_layers,
            batch_first=True,
            dropout=dropout if num_layers > 1 else 0.0,
        )
        self.fc = nn.Linear(hidden_size, output_size)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        # x: (batch, seq_len, input_size)
        out, _ = self.lstm(x)
        # Use last timestep output for next-step prediction
        return self.fc(out[:, -1, :])

    def forward_sequence(self, x: torch.Tensor) -> torch.Tensor:
        """Return predictions for all timesteps (for reconstruction / anomaly)."""
        out, _ = self.lstm(x)
        return self.fc(out)


def export_to_onnx(model: nn.Module, output_path: str,
                   window_size: int, n_features: int) -> None:
    """Export a trained model to ONNX format."""
    import os
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    model.eval()
    dummy = torch.zeros(1, window_size, n_features)
    torch.onnx.export(
        model,
        dummy,
        output_path,
        input_names=["input"],
        output_names=["output"],
        opset_version=17,
        dynamo=False,
        dynamic_axes={"input": {0: "batch_size"}, "output": {0: "batch_size"}},
    )
