"""Check the retinopathy preprocessing against labelled APTOS images.

The model was trained on images that were Gaussian filtered BEFORE being resized
(see app/ml/dr_model.py). This scores that pipeline next to the tempting wrong
ones. The notebook's held-out split cannot be rebuilt from the raw files, so
about 70% of these images were seen in training: use it to compare pipelines,
not as an accuracy estimate.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    cohen_kappa_score,
    confusion_matrix,
    f1_score,
)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.ml import dr_model  # noqa: E402


def _tensor(image: np.ndarray) -> torch.Tensor:
    mean, std = np.float32(dr_model.IMAGENET_MEAN), np.float32(dr_model.IMAGENET_STD)
    array = (image.astype(np.float32) / 255 - mean) / std
    return torch.from_numpy(array.transpose(2, 0, 1).copy()).unsqueeze(0)


def _small(image: np.ndarray) -> np.ndarray:
    return cv2.resize(image, (224, 224), interpolation=cv2.INTER_AREA)


PIPELINES = {
    "served: filter, resize, normalise (3-view TTA)": (dr_model.preprocess, True),
    "served, no TTA": (dr_model.preprocess, False),
    "wrong: resize then filter": (
        lambda im: _tensor(dr_model.gaussian_filter(_small(im))), False),
    "wrong: no filter": (lambda im: _tensor(_small(im)), False),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=400)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    torch.set_num_threads(2)
    service = dr_model.retinopathy
    service.load()
    data = ROOT / "data" / "aptos2019-blindness-detection"
    frame = pd.read_csv(data / "train.csv")
    frame = pd.concat([
        g.sample(min(len(g), max(1, round(args.limit * len(g) / len(frame)))),
                 random_state=args.seed)
        for _, g in frame.groupby("diagnosis")
    ])

    predicted: dict[str, list[int]] = {name: [] for name in PIPELINES}
    truth: list[int] = []
    for row in frame.itertuples():
        image = dr_model.read_image(data / "train_images" / f"{row.id_code}.png")
        truth.append(int(row.diagnosis))
        for name, (prepare, tta) in PIPELINES.items():
            x = prepare(image)
            if tta:
                x = torch.cat([x, x.flip(3), x.flip(2)])
            probs = service._logits(x).softmax(1).mean(0)
            predicted[name].append(int(probs.argmax()))

    results = {
        name: {
            "accuracy": round(accuracy_score(truth, p), 4),
            "qwk": round(cohen_kappa_score(truth, p, weights="quadratic"), 4),
            "macro_f1": round(f1_score(truth, p, average="macro"), 4),
        }
        for name, p in predicted.items()
    }
    for name, row in results.items():
        print(f"{name:50s} {row}")
    served = next(iter(predicted.values()))
    names = list(dr_model.CLASSES)
    print(classification_report(truth, served, target_names=names, zero_division=0))
    print(confusion_matrix(truth, served))
    if args.out:
        args.out.write_text(json.dumps({
            "chosen": {"n": len(truth), "note": "includes training images",
                       **next(iter(results.values()))},
            "pipelines": results,
            "per_class": classification_report(
                truth, served, target_names=names, zero_division=0, output_dict=True),
            "confusion_matrix": confusion_matrix(truth, served).tolist(),
        }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
