# Models: what they do, and where they fall short

Both shipped models arrive with headline numbers that overstate them. This
document records what was measured, how, and what the application does about it.

---

## 1. The problem with `diabetes_model_v3.pkl`

The shipped clinical model cannot drive a trackable risk score, for three
reasons.

**It needs labs.** SHAP over its four tree members, aggregated back to source
features, gives `hba1c` an information value of **1.000** and nothing else above
**0.188**:

| feature | value |
|---|---|
| hba1c | 1.000 |
| bmi | 0.188 |
| age | 0.181 |
| family_diabetes | 0.177 |
| has_hypertension | 0.135 |

With `hba1c` absent, the fitted imputer fills the median 5.2 and
`hba1c_category = "Normal"`, pinning roughly 45% of the signal to "healthy".
Every lab-less user collapses toward the base rate, and the dashboard line stays
flat — exactly the behaviour the product must not have.

**Its headline AUC is inflated by label leakage.** The target is NHANES
`DIQ010`, *"has a doctor ever told you that you have diabetes?"*, while
`hba1c_category` is a feature encoding "HbA1c is in the diabetic range". Those
are close to the same statement. The reported **0.9623** is therefore partly
tautological and must never be presented to users as predictive accuracy.

**One of its features is dead.** `on_diabetes_med` has `categories_ == [0.0]` in
both shipped pickles: the `RXDRSC1 == 19.0` filter matched nothing after the
merge. The API pins it to `0.0` and never asks about it.

### What we did

A **two-tier** design:

| tier | model | inputs | role |
|---|---|---|---|
| `lifestyle` | trained here | demographics, questionnaire, diet, self-reported BMI/waist/BP | the tracked score; recomputed on every answer |
| `clinical` | `diabetes_model_v3.pkl` | all 37 features including labs | a separate verified reading, locked until a report supplies HbA1c |

The clinical tier returns `null` rather than a number when HbA1c is missing. A
plausible-looking score computed almost entirely from imputed values is worse
than no score.

---

## 2. The lifestyle model

Trained by `ml/train_lifestyle.py` on NHANES adults 20+ with a definite
`DIQ010` answer. Restricting to adults matters: the questionnaire items are
age-gated, so including minors injects ~30% structural missingness into exactly
the features the model relies on.

```
rows      5,592
positives   722  (12.9%)
features     27  (13 numeric incl. 4 interactions, 14 categorical incl. 3 bins)
labs          0  — build_dataset.py asserts the labs source is never read
```

| metric | value |
|---|---|
| CV ROC AUC (5-fold) | 0.8494 ± 0.0077 |
| test ROC AUC | **0.8755** |
| test average precision | 0.5304 |
| test Brier | 0.0836 |
| threshold | 0.1550 |
| recall at threshold | 0.8542 |
| precision at threshold | 0.3333 |

The threshold is the highest one still reaching **85% recall**, matching the
shipped models' convention. For a screening tool that is the right trade, but it
means roughly two in three flagged are not diabetic — a high score is a prompt
to check, not a finding.

**What it actually predicts** is a *self-reported physician diagnosis*, not
disease. Someone undiagnosed looks negative to it, so it will tend to under-call
exactly the people screening is meant to find. This is a property of the NHANES
label, not of the model, and no amount of tuning fixes it.

Question information values (SHAP, aggregated to askable features):

```
age 1.000 · family_diabetes 0.717 · bmi 0.697 · waist_cm 0.656
has_hypertension 0.388 · sugar_g 0.353 · ethnicity 0.335 · calories 0.296
systolic_bp 0.289 · poverty_ratio 0.206 · fiber_g 0.201 · diastolic_bp 0.172
```

This ranking is what the adaptive engine asks by.

---

## 3. Retinopathy: the preprocessing is the whole story

`model_meta.json` claims accuracy 0.8175, macro F1 0.6782 and QWK 0.894 on a
526-image held-out split. The weights were trained in
`notebooks/modeling-diabet.ipynb`, and its pipeline reproduces those figures.
An earlier version of this document said the metadata was wrong and that no
notebook trained the model. **Both statements were mistakes**: we had missed
the notebook and were feeding the model the wrong preprocessing.

The notebook's pipeline, which `app/ml/dr_model.py` now follows exactly:

1. Ben Graham filter **at full resolution**:
   `addWeighted(img, 4, GaussianBlur(img, sigma=10), -4, 128)`.
2. Resize to 224×224 with `cv2.INTER_AREA`.
3. ImageNet normalisation.
4. Optional test-time augmentation: identity, horizontal flip and vertical flip,
   with the softmax probabilities averaged.

The order matters more than anything else. Scored on 300 labelled APTOS images
(stratified; **they include training images**, so these numbers are optimistic):

| pipeline | accuracy | QWK | macro F1 |
|---|---|---|---|
| **served: filter, resize, normalise, 3-view TTA** | **0.823** | **0.884** | **0.657** |
| served, without TTA | 0.837 | 0.900 | 0.682 |
| resize first, then filter | 0.197 | 0.113 | 0.121 |
| no filter | 0.493 | 0.636 | 0.358 |

On this sample TTA does not help (it costs about 1 point). It stays on by default
(`RETINOPATHY_TTA_DEFAULT`) because the difference is within noise for 300
images, and averaging views is more stable on real phone or clinic photos. Set it
to `false` to save about two-thirds of the inference time.

Per-class performance of the served pipeline:

| class | precision | recall | F1 | support |
|---|---|---|---|---|
| No_DR | 0.913 | 0.993 | 0.951 | 148 |
| **Mild** | 1.000 | **0.267** | 0.421 | 30 |
| Moderate | 0.727 | 0.878 | 0.796 | 82 |
| Severe | 0.556 | 0.625 | 0.588 | 16 |
| Proliferate_DR | 0.714 | 0.417 | 0.526 | 24 |

**The model under-calls Mild**, which it mostly grades as Moderate, and it
under-calls Proliferate. It almost never misses disease entirely (only 1 in 148
healthy eyes is called diseased, and 14 of 152 diseased eyes are called
healthy). The UI says the model is "about 82% accurate" and that it often confuses
neighbouring grades.

Correcting the pipeline changed the grade of 3 of the 4 scans already stored.
`python -m app.rescan` regrades stored scans and rebuilds their graph links.

Architecture recovered from the binaries: stock `densenet121` with
`Dropout(0.4) → Linear(1024,256) → ReLU → Dropout(0.2) → Linear(256,5)`. The
second dropout is **0.2**, not the 0.4 the metadata advertises; with it a
`strict=True` load matches every key and reproduces the TorchScript outputs to
0.0 absolute difference.

Regenerate all of this with `make eval-dr`.

---

## 4. Encoding conventions that fail silently

`OneHotEncoder(handle_unknown="ignore")` turns every mistake into a
plausible-looking number instead of an error. These were each verified against
the fitted encoders, not assumed:

- **Yes/No is `1.0` = Yes, `2.0` = No, by value.** These are NHANES codes.
  `0` and `False` are not "No" — they are not categories at all, so they
  one-hot to an all-zero block and the model scores as if the question were
  never asked.
- **Missing categoricals must be `np.nan`, never `None`.** sklearn detects
  missing values in an object column with `x != x`, which is `False` for `None`.
  A `None` slips past `SimpleImputer` and reaches the encoder as an unknown
  category. *This bug was live in our own code and affected every unanswered
  categorical for every patient;* `tests/test_parity.py::test_missing_categoricals_are_nan_not_none`
  exists to stop it returning.
- **Strings never match numeric categories.** `"1.0"` is not `1.0`.
- **int vs float does *not* matter.** The encoder compares numerically, so `1`,
  `1.0` and `True` are interchangeable. An earlier note in this repository
  claimed `2 != 2.0` for object columns; that is false, and chasing it wastes
  time that belongs on the real traps above.
- **Column order must match `feature_names_in_`.** scikit-learn raises on a
  reordered frame.
- **Derived features and bins are computed by the caller**, not by the
  ColumnTransformer, which only imputes, scales and encodes.

`tests/test_parity.py` asserts the API's probability equals a direct
`predict_proba` call to 1e-12 for both tiers. It is the guard that makes
everything else in the serving path trustworthy.

---

## 5. Reproducing

```bash
make dataset   # row counts and missingness for both tiers
make train     # retrain the lifestyle model, refresh SHAP
make explain   # SHAP information values for both tiers
make eval-dr   # re-derive retinopathy preprocessing and its real metrics
make test      # 45 tests, including the parity suite
```

Pinned for a reason: `scikit-learn==1.9.1`, `xgboost==3.4.1`,
`lightgbm==4.7.0`. The shipped pickles were written by exactly these versions.
Do not bump them without re-running `tests/test_parity.py`.
