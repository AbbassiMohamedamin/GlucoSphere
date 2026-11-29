"""Loads the risk models once at startup and scores against them.

The clinical ensemble is 41 MB and the lifestyle one 20 MB, so unpickling per
request is not an option. Scoring itself is CPU-bound scikit-learn work, which
would block the event loop, so every prediction goes through a small bounded
thread pool.
"""

from __future__ import annotations

import asyncio
import json
import logging
import pickle
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Literal

import nhanes_mapping as nm

from app.config import settings
from app.ml import features as feat

logger = logging.getLogger(__name__)

TierName = Literal["lifestyle", "clinical"]

#: Band cut-points, expressed as multiples of the model's own threshold rather
#: than absolute probabilities: the two tiers have very different thresholds
#: (0.155 vs 0.330), so fixed cut-points would mean different things in each.
_MODERATE_FRACTION = 0.6


class RiskResult(dict):
    """Plain dict so it serialises directly; typed access kept readable."""

    @property
    def probability(self) -> float:
        return float(self["probability"])


class ModelRegistry:
    def __init__(self) -> None:
        self._packages: dict[str, dict[str, Any]] = {}
        self._importance: dict[str, dict[str, float]] = {}
        self._pool = ThreadPoolExecutor(
            max_workers=settings.inference_workers, thread_name_prefix="risk"
        )
        self._errors: dict[str, str] = {}

    # --- lifecycle --------------------------------------------------------- #

    def load(self) -> None:
        """Load whatever is present. A missing tier degrades, it does not crash.

        The lifestyle model is produced by ``ml/train_lifestyle.py``; on a fresh
        checkout it may not exist yet, and the API should still start and say so
        on ``/health`` rather than refuse to boot.
        """
        self._load_package("lifestyle", settings.lifestyle_model)
        self._load_package("clinical", settings.clinical_model)
        self._load_importance("lifestyle", settings.lifestyle_importance)
        if "lifestyle" in self._packages:
            # Building SHAP explainers takes ~15 s; do it now, off the request path.
            self._pool.submit(self._warm_explainers, self._packages["lifestyle"])

    @staticmethod
    def _warm_explainers(package: dict[str, Any]) -> None:
        try:
            import explain as explain_mod
            import shap

            model = package["model"]
            members = (list(model.named_estimators_.values())
                       if hasattr(model, "named_estimators_") else [model])
            for member in members:
                try:
                    explain_mod._explainer(shap, member)
                except Exception:
                    continue
            logger.info("SHAP explainers ready")
        except Exception:
            logger.warning("could not pre-build SHAP explainers", exc_info=True)

    def _load_package(self, tier: TierName, path: Path) -> None:
        if not path.exists():
            self._errors[tier] = f"not found: {path}"
            logger.warning("%s model missing at %s", tier, path)
            return
        try:
            with path.open("rb") as handle:
                package = pickle.load(handle)
            # Fail loudly on a pickle that is not the agreed shape, rather than
            # at the first prediction.
            for key in ("model", "preprocessor", "num_features", "cat_features",
                        "best_threshold"):
                if key not in package:
                    raise KeyError(f"{path.name} has no {key!r}")
            self._packages[tier] = package
            logger.info(
                "loaded %s model from %s (threshold %.4f, auc %.4f)",
                tier, path.name, package["best_threshold"],
                package.get("test_roc_auc", float("nan")),
            )
        except Exception as exc:
            self._errors[tier] = str(exc)
            logger.exception("failed to load %s model", tier)

    def _load_importance(self, tier: TierName, path: Path) -> None:
        if not path.exists():
            logger.info("no feature importance for %s at %s", tier, path)
            return
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            self._importance[tier] = payload.get("question_information_value", {})
        except Exception:
            logger.exception("failed to read %s feature importance", tier)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    # --- introspection ----------------------------------------------------- #

    def available(self, tier: TierName) -> bool:
        return tier in self._packages

    def package(self, tier: TierName) -> dict[str, Any]:
        if tier not in self._packages:
            raise RuntimeError(
                f"{tier} model unavailable: {self._errors.get(tier, 'not loaded')}"
            )
        return self._packages[tier]

    def information_values(self, tier: TierName = "lifestyle") -> dict[str, float]:
        """SHAP-derived per-question values, or the mapping's seeded defaults."""
        if self._importance.get(tier):
            return self._importance[tier]
        return {
            question.feature: question.default_information_value
            for question in nm.QUESTIONS
            if question.feature
        }

    def version(self, tier: TierName) -> str:
        package = self._packages.get(tier)
        if not package:
            return "unavailable"
        stamp = package.get("trained_at") or "unknown"
        return f"{tier}@{stamp}"

    def describe(self) -> dict[str, Any]:
        """What ``/health`` and the About panel report.

        ``caveat`` is not decoration: the clinical AUC is partly tautological
        because ``hba1c_category`` encodes "HbA1c in the diabetic range" while
        the label is a physician diabetes diagnosis. Anywhere we show that
        number we show this too.
        """
        out: dict[str, Any] = {}
        for tier in ("lifestyle", "clinical"):
            package = self._packages.get(tier)
            if not package:
                out[tier] = {"loaded": False, "error": self._errors.get(tier)}
                continue
            out[tier] = {
                "loaded": True,
                "threshold": package["best_threshold"],
                "roc_auc": package.get("test_roc_auc"),
                "f1": package.get("test_f1"),
                "trained_at": package.get("trained_at"),
                "excludes_labs": package.get("excludes_labs", tier == "lifestyle"),
                "n_features": len(package["num_features"]) + len(package["cat_features"]),
                "caveat": (
                    "Lab-free screening score. Trained on NHANES adults 20+ "
                    "against a self-reported physician diagnosis."
                    if tier == "lifestyle" else
                    "Requires lab values. Its headline AUC is inflated by "
                    "label leakage: hba1c_category encodes 'HbA1c in diabetic "
                    "range' while the label is a physician diabetes diagnosis. "
                    "Do not present it as predictive accuracy."
                ),
            }
        return out

    # --- scoring ----------------------------------------------------------- #

    def _band(self, probability: float, threshold: float) -> str:
        if probability >= threshold:
            return "high"
        if probability >= threshold * _MODERATE_FRACTION:
            return "moderate"
        return "low"

    def _predict_sync(
        self, tier: TierName, values: dict[str, Any], explain: bool
    ) -> dict[str, Any]:
        package = self.package(tier)
        frame = feat.build_frame(values, tier, package)
        matrix = package["preprocessor"].transform(frame)
        probability = float(package["model"].predict_proba(matrix)[0, 1])
        threshold = float(package["best_threshold"])

        drivers: list[dict[str, Any]] = []
        if explain:
            try:
                import explain as explain_mod

                drivers = explain_mod.attribute_one(package, frame, top_n=8)
            except Exception:
                logger.exception("attribution failed for %s", tier)

        return {
            "tier": tier,
            "probability": probability,
            "threshold": threshold,
            "label": int(probability >= threshold),
            "band": self._band(probability, threshold),
            "drivers": drivers,
            "missing_features": feat.missing_askable(values, tier),
            "model_version": self.version(tier),
        }

    async def predict(
        self, tier: TierName, values: dict[str, Any], explain: bool = True
    ) -> dict[str, Any]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._pool, self._predict_sync, tier, values, explain
        )

    def predict_sync(
        self, tier: TierName, values: dict[str, Any], explain: bool = True
    ) -> dict[str, Any]:
        """For seeding and tests, where there is no running event loop."""
        return self._predict_sync(tier, values, explain)


registry = ModelRegistry()
