"""Diabetic retinopathy inference.

Two ways in to the same weights:

* **TorchScript** (``best_dr_model_torchscript.pt``) for prediction. Verified
  self-contained: it loads with no class definition and returns ``(1, 5)``
  logits. It embeds neither preprocessing nor softmax, and carries no class
  names, so those come from ``model_meta.json``.
* **A rebuilt ``nn.Module``** (from ``best_dr_model.pth``) for Grad-CAM, because
  hooks on scripted internals are not clean.

The head is ``Dropout(0.4) -> Linear(1024,256) -> ReLU -> Dropout(0.2) ->
Linear(256,5)``. Note the second dropout is **0.2**, not the 0.4 that
``model_meta.json`` advertises: the value was recovered from the TorchScript
graph, and with it a ``strict=True`` load matches every key and reproduces the
scripted outputs exactly.

The model was trained by ``notebooks/modeling-diabet.ipynb`` on the Kaggle set
``sovitrath/diabetic-retinopathy-224x224-gaussian-filtered``: APTOS photographs
that were *already* Gaussian filtered and resized. A raw photograph therefore has
to go through the same filter first, at **full resolution and before resizing**
(sigma 10), then be resized with area interpolation and ImageNet-normalised.
Filtering after the resize, or skipping the filter, looks plausible and is badly
wrong; ``ml/eval_retinopathy.py`` measures each variant.

The held-out figures are the notebook's own (526 test images). That exact split
cannot be rebuilt here, so local measurements include images the model saw.
"""

from __future__ import annotations

import asyncio
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import torch
import torch.nn as nn

from app.config import settings

logger = logging.getLogger(__name__)

#: Severity order of the output layer. Index == severity, so an expected-severity
#: score is meaningful. Do not reorder.
CLASSES: tuple[str, ...] = ("No_DR", "Mild", "Moderate", "Severe", "Proliferate_DR")

CLASS_LABELS: dict[str, str] = {
    "No_DR": "No retinopathy detected",
    "Mild": "Mild non-proliferative retinopathy",
    "Moderate": "Moderate non-proliferative retinopathy",
    "Severe": "Severe non-proliferative retinopathy",
    "Proliferate_DR": "Proliferative retinopathy",
}

IMG_SIZE = 224
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)
#: Blur radius of the training set's filter, in pixels of the ORIGINAL photograph.
FILTER_SIGMA = 10

#: Held-out test metrics from notebooks/modeling-diabet.ipynb (TTA on).
REPORTED_METRICS = {
    "accuracy": 0.8175, "macro_f1": 0.6782, "qwk": 0.8940, "auc": 0.9435,
    "sample": 526, "split": "held-out test",
}


# --------------------------------------------------------------------------- #
# Preprocessing
# --------------------------------------------------------------------------- #


def gaussian_filter(image: np.ndarray, sigma: float = FILTER_SIGMA) -> np.ndarray:
    """Subtract the local average colour, as was done to the training images."""
    blurred = cv2.GaussianBlur(image, (0, 0), sigma)
    return cv2.addWeighted(image, 4, blurred, -4, 128)


def preprocess(image_rgb: np.ndarray) -> torch.Tensor:
    """RGB ``uint8`` photograph -> normalised ``(1, 3, 224, 224)`` tensor."""
    filtered = gaussian_filter(image_rgb)
    small = cv2.resize(filtered, (IMG_SIZE, IMG_SIZE), interpolation=cv2.INTER_AREA)
    array = (small.astype(np.float32) / 255.0 - np.float32(IMAGENET_MEAN)) / np.float32(
        IMAGENET_STD
    )
    return torch.from_numpy(array.transpose(2, 0, 1).copy()).unsqueeze(0)


def read_image(path: str | Path) -> np.ndarray:
    """Decode to an RGB array, raising a clear error on an undecodable upload."""
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Could not decode the image. Upload a JPEG or PNG.")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


# --------------------------------------------------------------------------- #
# Architecture (for Grad-CAM)
# --------------------------------------------------------------------------- #


def build_module(dropout: float = 0.4, hidden: int = 256) -> nn.Module:
    """Rebuild the architecture so ``best_dr_model.pth`` loads with strict=True."""
    from torchvision import models

    model = models.densenet121(weights=None)
    model.classifier = nn.Sequential(
        nn.Dropout(dropout),
        nn.Linear(1024, hidden),
        nn.ReLU(),
        nn.Dropout(dropout / 2),  # 0.2 - recovered from the TorchScript graph
        nn.Linear(hidden, 5),
    )
    return model


# --------------------------------------------------------------------------- #
# Service
# --------------------------------------------------------------------------- #


class RetinopathyService:
    def __init__(self) -> None:
        self._scripted: torch.jit.ScriptModule | None = None
        self._module: nn.Module | None = None
        self._meta: dict[str, Any] = {}
        #: models/retinopathy/eval.json, written by ml/eval_retinopathy.py
        self._eval: dict[str, Any] = {}
        self._error: str | None = None
        self._pool = ThreadPoolExecutor(
            max_workers=settings.inference_workers, thread_name_prefix="dr"
        )
        # The installed torch is a CPU-only build: CUDA is not merely absent,
        # the wheel has no CUDA support. Do not probe for it.
        self._device = torch.device("cpu")

    def load(self) -> None:
        if settings.retinopathy_meta.exists():
            try:
                self._meta = json.loads(
                    settings.retinopathy_meta.read_text(encoding="utf-8")
                )
            except Exception:
                logger.exception("could not read retinopathy meta")

        eval_path = settings.retinopathy_meta.with_name("eval.json")
        if eval_path.exists():
            try:
                self._eval = json.loads(eval_path.read_text(encoding="utf-8"))
            except Exception:
                logger.exception("could not read retinopathy eval report")

        path = settings.retinopathy_torchscript
        if not path.exists():
            self._error = f"not found: {path}"
            logger.warning("retinopathy model missing at %s", path)
            return
        try:
            torch.set_num_threads(max(1, settings.inference_workers))
            self._scripted = torch.jit.load(str(path), map_location=self._device)
            self._scripted.eval()
            logger.info("loaded retinopathy TorchScript from %s", path.name)
        except Exception as exc:
            self._error = str(exc)
            logger.exception("failed to load retinopathy model")

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    @property
    def available(self) -> bool:
        return self._scripted is not None

    def describe(self) -> dict[str, Any]:
        return {
            "loaded": self.available,
            "error": self._error,
            "architecture": self._meta.get("arch", "densenet121"),
            "classes": list(CLASSES),
            "image_size": IMG_SIZE,
            "device": "cpu",
            "metrics": REPORTED_METRICS,
            "local_check": self._eval.get("chosen"),
            "caveat": (
                "Screening aid, not a diagnosis. About 82% accurate on held-out "
                "images, but macro F1 is 0.68: the Mild, Severe and Proliferative "
                "grades are weaker, so always have a clinician review the result."
            ),
        }

    # --- prediction -------------------------------------------------------- #

    def _logits(self, batch: torch.Tensor) -> torch.Tensor:
        if self._scripted is None:
            raise RuntimeError(f"retinopathy model unavailable: {self._error}")
        with torch.inference_mode():
            return self._scripted(batch)

    def _predict_sync(
        self, image_path: str | Path, tta: bool | None = None
    ) -> dict[str, Any]:
        use_tta = settings.retinopathy_tta_default if tta is None else tta
        tensor = preprocess(read_image(image_path))

        if use_tta:
            # The notebook's predict_probs(tta=True): three views, averaged as
            # probabilities.
            views = torch.cat([
                tensor, torch.flip(tensor, dims=[3]), torch.flip(tensor, dims=[2]),
            ])
            probabilities = torch.softmax(self._logits(views), dim=1).mean(dim=0)
        else:
            probabilities = torch.softmax(self._logits(tensor), dim=1)[0]

        probs = probabilities.tolist()
        index = int(np.argmax(probs))
        return {
            "predicted_class": CLASSES[index],
            "label": CLASS_LABELS[CLASSES[index]],
            "severity": index,
            "confidence": float(probs[index]),
            "probabilities": [float(p) for p in probs],
            "class_names": list(CLASSES),
            # A smooth 0-4 score. Better than argmax for a UI meter, and it
            # reflects the ordinal nature of the grading scale.
            "expected_severity": float(
                sum(i * p for i, p in enumerate(probs))
            ),
            "tta_used": bool(use_tta),
            "model_version": self._meta.get("arch", "densenet121"),
        }

    async def predict(
        self, image_path: str | Path, tta: bool | None = None
    ) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._pool, self._predict_sync, image_path, tta
        )

    def predict_sync(
        self, image_path: str | Path, tta: bool | None = None
    ) -> dict[str, Any]:
        return self._predict_sync(image_path, tta)

    # --- Grad-CAM ---------------------------------------------------------- #

    def _ensure_module(self) -> nn.Module:
        if self._module is not None:
            return self._module
        path = settings.retinopathy_checkpoint
        if not path.exists():
            raise RuntimeError(f"checkpoint not found: {path}")
        checkpoint = torch.load(path, map_location=self._device, weights_only=True)
        state = checkpoint.get("state_dict", checkpoint)
        module = build_module(
            dropout=float(checkpoint.get("dropout", 0.4)),
            hidden=int(checkpoint.get("hidden", 256)),
        )
        module.load_state_dict(state, strict=True)
        module.eval()
        self._module = module
        return module

    def _gradcam_sync(
        self, image_path: str | Path, out_path: Path, class_index: int | None = None
    ) -> dict[str, Any]:
        from app.ml.gradcam import gradcam_overlay

        module = self._ensure_module()
        image = read_image(image_path)
        tensor = preprocess(image)
        # The model sees the whole frame, so the map covers the whole frame. A
        # 1000px overlay is plenty on screen; full size was about 4 MB per scan.
        scale = min(1.0, 1000 / max(image.shape[:2]))
        shown = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        overlay, used_index = gradcam_overlay(module, tensor, shown, class_index)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        # cv2.imwrite cannot handle non-ASCII paths on Windows; encode in memory.
        ok, buffer = cv2.imencode(".png", cv2.cvtColor(overlay, cv2.COLOR_RGB2BGR))
        if not ok:
            raise RuntimeError("failed to encode the Grad-CAM overlay")
        out_path.write_bytes(buffer.tobytes())
        return {"path": str(out_path), "class_index": used_index,
                "class_name": CLASSES[used_index]}

    async def gradcam(
        self, image_path: str | Path, out_path: Path, class_index: int | None = None
    ) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._pool, self._gradcam_sync, image_path, out_path, class_index
        )


retinopathy = RetinopathyService()
