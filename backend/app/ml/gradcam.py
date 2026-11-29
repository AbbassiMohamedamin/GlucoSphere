"""Grad-CAM for the DenseNet-121 retinopathy model.

Implemented directly rather than via ``pytorch-grad-cam`` to avoid a dependency
for ~50 lines.

Two implementation details are forced by torchvision's DenseNet, and both cost
real debugging time if you reinvent this:

1. **Target ``features.denseblock4``, not ``features.norm5``.** ``DenseNet.forward``
   calls ``F.relu(features, inplace=True)`` on the output of ``self.features``,
   which is ``norm5``'s output. Hooking there and running ``backward()`` raises
   *"Output 0 of BackwardHookFunction is a view and is being modified inplace"*.
   ``denseblock4``'s output feeds ``norm5`` (a BatchNorm, not in place), so it is
   safe, and at 1024 channels x 7x7 for a 224px input it is the same feature map
   you want anyway.
2. **Capture gradients with ``retain_grad()``, not a backward hook.**
   ``register_full_backward_hook`` wraps the module in a custom autograd
   Function, which is what trips the in-place check above. Retaining the grad on
   the captured activation sidesteps the wrapper entirely.

This needs the rebuilt ``nn.Module``; hooks on TorchScript internals are not
reliable.
"""

from __future__ import annotations

import cv2
import numpy as np
import torch
import torch.nn as nn


def _target_layer(model: nn.Module) -> nn.Module:
    features = getattr(model, "features", None)
    if features is None:
        raise RuntimeError("model has no .features block to hook")
    # denseblock4 first: see the module docstring for why norm5 is unsafe.
    for name in ("denseblock4", "norm5"):
        layer = getattr(features, name, None)
        if layer is not None:
            return layer
    raise RuntimeError("no suitable Grad-CAM target layer on this model")


def gradcam_overlay(
    model: nn.Module,
    tensor: torch.Tensor,
    original_rgb: np.ndarray,
    class_index: int | None = None,
    alpha: float = 0.4,
) -> tuple[np.ndarray, int]:
    """Return an RGB heat-map overlay and the class index it explains.

    ``class_index`` defaults to the predicted class, which is what a clinician
    wants to see: the evidence behind the grade the model actually gave.
    """
    captured: list[torch.Tensor] = []

    def capture(_module: nn.Module, _inputs: object, output: torch.Tensor) -> None:
        output.retain_grad()
        captured.append(output)

    handle = _target_layer(model).register_forward_hook(capture)
    try:
        # Gradients are the whole point, so no inference_mode here.
        model.zero_grad(set_to_none=True)
        with torch.enable_grad():
            logits = model(tensor)
            index = (
                int(logits.argmax(dim=1).item())
                if class_index is None else int(class_index)
            )
            logits[0, index].backward()
    finally:
        handle.remove()

    if not captured:
        raise RuntimeError("Grad-CAM hook captured no activation")
    activation = captured[0]
    if activation.grad is None:
        raise RuntimeError("Grad-CAM captured no gradient for the activation")

    # Channel weights are the spatially averaged gradients; the map is their
    # positive-only weighted sum across channels.
    weights = activation.grad.mean(dim=(2, 3), keepdim=True)
    cam = torch.relu((weights * activation).sum(dim=1))[0]
    cam_np = cam.detach().cpu().numpy()

    span = float(cam_np.max() - cam_np.min())
    cam_np = (
        (cam_np - cam_np.min()) / span if span > 1e-8 else np.zeros_like(cam_np)
    )

    height, width = original_rgb.shape[:2]
    resized = cv2.resize(cam_np, (width, height), interpolation=cv2.INTER_LINEAR)
    heat = cv2.applyColorMap(np.uint8(255 * resized), cv2.COLORMAP_JET)
    heat = cv2.cvtColor(heat, cv2.COLOR_BGR2RGB)

    blended = cv2.addWeighted(heat, alpha, original_rgb, 1 - alpha, 0)
    return blended, index
