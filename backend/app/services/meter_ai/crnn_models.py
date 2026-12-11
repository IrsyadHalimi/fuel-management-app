"""
CRNN Sequence Recognizer Architectures ported directly from meter-ai:
  - TotalizerCRNN: End-to-End 8-digit Flowmeter Totalizer (MobileNetV3-Small + 2-Layer BiLSTM + CTC)
  - HourMeterCRNN: End-to-End Hour Meter (MobileNetV3-Small + 2-Layer BiLSTM + CTC)
"""
from __future__ import annotations

import torch
import torch.nn as nn
from torchvision.models import mobilenet_v3_small


class TotalizerCRNN(nn.Module):
    CHARACTERS = "0123456789"
    BLANK_INDEX = 10

    def __init__(self, num_classes: int = 11, hidden_size: int = 128, pretrained: bool = False):
        super().__init__()
        base = mobilenet_v3_small(weights=None)
        for i in [2, 4, 9]:
            for m in base.features[i].modules():
                if hasattr(m, "stride") and m.stride == (2, 2):
                    m.stride = (2, 1)

        self.features = base.features
        self.pool = nn.AdaptiveAvgPool2d((1, None))
        self.rnn = nn.LSTM(
            input_size=576,
            hidden_size=hidden_size,
            num_layers=2,
            bidirectional=True,
            batch_first=False,
            dropout=0.2,
        )
        self.classifier = nn.Linear(hidden_size * 2, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        feat = self.features(x)
        feat = self.pool(feat).squeeze(2).permute(2, 0, 1)
        seq, _ = self.rnn(feat)
        return self.classifier(seq)

    @classmethod
    def decode_predictions(cls, logits: torch.Tensor) -> list[str]:
        preds = logits.argmax(dim=2).permute(1, 0).cpu().tolist()
        results: list[str] = []
        for seq in preds:
            decoded: list[str] = []
            prev = None
            for idx in seq:
                if idx == cls.BLANK_INDEX:
                    prev = idx
                    continue
                if idx != prev:
                    decoded.append(str(idx))
                prev = idx
            results.append("".join(decoded))
        return results


class HourMeterCRNN(nn.Module):
    CHARACTERS = "0123456789"
    IDX_TO_CHAR = {i: c for i, c in enumerate(CHARACTERS)}
    BLANK_INDEX = len(CHARACTERS)
    NUM_CLASSES = len(CHARACTERS) + 1

    def __init__(self, num_classes: int = NUM_CLASSES, hidden_size: int = 128, pretrained: bool = False):
        super().__init__()
        base = mobilenet_v3_small(weights=None)
        for i in [2, 4, 9]:
            for m in base.features[i].modules():
                if hasattr(m, "stride") and m.stride == (2, 2):
                    m.stride = (2, 1)

        self.features = base.features
        self.pool = nn.AdaptiveAvgPool2d((1, None))
        self.rnn = nn.LSTM(
            input_size=576,
            hidden_size=hidden_size,
            num_layers=2,
            bidirectional=True,
            batch_first=False,
            dropout=0.2,
        )
        self.classifier = nn.Linear(hidden_size * 2, num_classes)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        feat = self.features(x)
        feat = self.pool(feat).squeeze(2).permute(2, 0, 1)
        seq, _ = self.rnn(feat)
        return self.classifier(seq)

    @classmethod
    def decode_predictions(cls, logits: torch.Tensor) -> list[str]:
        preds = logits.argmax(dim=2).permute(1, 0).cpu().tolist()
        results: list[str] = []
        for seq in preds:
            decoded: list[str] = []
            prev = None
            for idx in seq:
                if idx == cls.BLANK_INDEX:
                    prev = idx
                    continue
                if idx != prev and idx in cls.IDX_TO_CHAR:
                    decoded.append(cls.IDX_TO_CHAR[idx])
                prev = idx
            results.append("".join(decoded))
        return results
