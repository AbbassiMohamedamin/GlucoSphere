# GlucoSphere — Integrate models + template into a full-stack platform

## Context

`Project1/` currently holds four disconnected artifacts: NHANES + APTOS datasets, two trained models, six notebooks, and a single 2.5 MB HTML design template. Nothing is wired together — there is no application. The goal is one running platform where:

- a patient's **diabetes risk** is predicted, tracked over time on a dashboard, and **moves when they answer new profile questions**;
- a **fundus image** is classified into a retinopathy stage;
- **Neo4j** drives personalization, profiling, cohort comparison and recommendations;
- the existing 13-screen template becomes a real React frontend over a FastAPI + Postgres + Neo4j backend.

### The central problem this plan solves

`diabetes_model_v3.pkl` cannot do the job the dashboard needs. It is a **detection** model, not a risk model:

- `hba1c` + its three category one-hots carry **~45%** of total feature importance; it also requires cholesterol, creatinine, uric acid, measured waist/BMI and a BP reading.
- Its target is NHANES `DIQ010` — *"has a doctor told you that you have diabetes?"* — while `hba1c_category = Diabetic-range` is a feature. That is **label leakage**; the reported 0.9623 AUC is partly tautological and must not be shown to users as predictive accuracy.
- With HbA1c absent, the `ColumnTransformer` imputes median 5.2 / `"Normal"`, pinning half the signal to "healthy". Every lab-less user collapses toward the base rate and the tracked risk line stays flat — exactly the behaviour the product must not have.

**Resolution — two-tier scoring:**

| Tier | Model | Inputs | Role in UI |
|---|---|---|---|
| Lifestyle | **new**, trained in this project | demographics + questionnaire + diet + self-reported BMI/waist/BP. No labs. | The **live tracked score**. Recomputed on every answer; drives the dashboard trend. |
| Clinical | existing `diabetes_model_v3.pkl` | all 37 features incl. labs | A separate **"clinically verified"** badge, unlocked only once a Medical Report supplies HbA1c etc. |

Feasibility is verified: NHANES adults 20+ with a valid `DIQ010` give **5,592 rows / 722 positives (12.9%)**, with the questionnaire items fully answered (worst remaining missingness is diet at 12.6%). Enough for a credible lab-free model.

A third variant, **clinical-no-leak**, retrains v3 with `hba1c_category` dropped (raw `hba1c` kept) so an honest AUC can be reported alongside the original.

---

## Target architecture

```
Project1/
├─ docker-compose.yml            # postgres:16, neo4j:5, api, web
├─ .env.example
├─ README.md
├─ Makefile                      # up / seed / train / test
│
├─ data/                         # (moved from Data/) git-ignored
│  ├─ nhanes/*.csv
│  └─ aptos2019-blindness-detection/
│
├─ models/                       # (moved from Models/ + root .pkl) git-ignored
│  ├─ clinical/diabetes_model_v3.pkl
│  ├─ clinical/diabetes_model_v2.pkl
│  ├─ lifestyle/lifestyle_model.pkl        # produced by ml/train_lifestyle.py
│  ├─ lifestyle/feature_importance.json    # SHAP -> seeds Neo4j question values
│  └─ retinopathy/{best_dr_model.pth, best_dr_model_torchscript.pt, model_meta.json}
│
├─ notebooks/                    # (moved from Notebooks/) unchanged, reference only
│
├─ ml/                           # training & export, runs outside the API
│  ├─ nhanes_mapping.py          # single source of truth: NHANES code <-> feature <-> question
│  ├─ build_dataset.py
│  ├─ train_lifestyle.py
│  ├─ train_clinical_noleak.py
│  ├─ explain.py                 # SHAP -> feature_importance.json
│  └─ eval_retinopathy.py        # recover per-class metrics + confusion matrix
│
├─ backend/
│  ├─ pyproject.toml             # pinned: sklearn==1.9.1, xgboost==3.4.1, lightgbm==4.7.0
│  ├─ alembic/
│  └─ app/
│     ├─ main.py  config.py  deps.py
│     ├─ core/        security.py (JWT, argon2), roles.py, exceptions.py
│     ├─ db/          session.py, base.py
│     ├─ graph/       driver.py, schema.cypher, seed/, repositories/
│     ├─ models/      SQLAlchemy ORM
│     ├─ schemas/     Pydantic v2
│     ├─ services/    risk.py, retinopathy.py, questions.py, personalization.py,
│     │               assistant.py, reports.py, community.py, gamification.py
│     ├─ ml/          registry.py, features.py, clinical.py, lifestyle.py,
│     │               dr_model.py, gradcam.py
│     └─ api/v1/      auth, users, profile, questions, assessments, scans,
│                     reports, dashboard, insights, news, forums, quiz, game, admin
│
└─ frontend/
   ├─ vite.config.ts  tailwind.config.ts   # design tokens from the template
   └─ src/
      ├─ app/        router.tsx, providers.tsx
      ├─ api/        client.ts + one hook module per domain (TanStack Query)
      ├─ components/ ui/ (Card, KpiTile, Pill, ProgressBar, Modal, Chip, Tab,
      │              Dropzone, DataTable, Stepper, ChatBubble, Toast)
      │              charts/ (LineChart, RiskGauge, ConfidenceMeter)
      │              layout/ (TopBar, AppShell)
      └─ pages/      13 pages, 1:1 with the template screens
```

**Decision: Postgres is the source of truth. Neo4j is a derived, rebuildable projection** (plus the question bank and knowledge graph, which are graph-native). Any graph node mirroring a Postgres row carries only its `id` + the few properties needed for traversal, never the full record. A `make reproject` command can rebuild the whole graph from Postgres, so a graph loss is never data loss.

---

## Phase 1 — Restructure

Move files into the layout above (`git init` first, then `git mv`-style moves; the repo is not currently a git repo). Note `diabetes_model_v3.pkl` sits at the repo **root** today and must move to `models/clinical/`. Add `.gitignore` for `data/`, `models/*.pkl`, `models/**/*.pth`, `*.pt` — these are 100 MB+ and must not enter git; `README.md` documents where to fetch them.

`ml/nhanes_mapping.py` is written first and is the contract everything else reads: for each feature, its NHANES code, source CSV, dtype, unit, valid range, imputer fallback, the human-readable question, the answer options, and the staleness TTL. The question bank seed, the Pydantic schemas, and the feature-vector builder are all generated from this one table — so a field can never drift between layers.

## Phase 2 — Train the lifestyle model

`ml/build_dataset.py`: merge `demographic + questionnaire + diet + examination` on `SEQN`; keep `DIQ010 ∈ {1,2}` and `RIDAGEYR >= 20`; `target = (DIQ010 == 1)`. Map `7`/`9` (refused / don't know) to `NaN`. **Deliberately exclude every `labs.csv` column.**

`ml/train_lifestyle.py`: same pipeline shape as v3 so the serving code is shared — `ColumnTransformer`(median+scale / most_frequent+one-hot) → a soft-voting ensemble; `class_weight`/`scale_pos_weight` for the 12.9% positive rate; stratified 5-fold CV; threshold chosen for **recall ≥ 85%**, matching v3's "medical threshold" convention. Pickle the identical dict shape (`model`, `preprocessor`, `best_threshold`, `test_roc_auc`, `test_f1`, …) so `app/ml/registry.py` loads both tiers through one code path.

Keep v3's derived-feature formulas for the ones that survive without labs: `bmi_x_age`, `bp_x_age`, `sugar_per_cal = sugar_g/calories*100`, `waist_bmi_ratio = waist_cm/bmi`. Drop all `hba1c_*` and `creat_*` interactions. Do **not** reproduce v2's buggy `waist_height_ratio` (it is actually `waist_cm/age`).

`ml/explain.py`: SHAP on the lifestyle model → per-feature mean |SHAP| → `feature_importance.json`, aggregated from one-hot columns back to the **source feature** so a question gets one score. This file is what gives each `Question` node its `information_value`.

Report honest metrics for all three models in the README, and state the leakage caveat for v3 explicitly.

## Phase 3 — Serving layer for both models

`app/ml/features.py` builds the feature frame for either tier from a patient profile, enforcing the conventions the exploration pinned down — these are silent-failure traps:

- Yes/No are **`1.0` = Yes / `2.0` = No floats**. Passing `True`/`1`/`0` one-hots to an all-zero block via `handle_unknown='ignore'` and is silently ignored.
- `gender`/`ethnicity` are Python `int`; the Yes/No flags are `float`. For object columns the encoder compares value *and* type, so `2 != 2.0`.
- Column order must be `list(preprocessor.feature_names_in_)`.
- Derived features are **not** computed by the pipeline — the service computes them.
- `on_diabetes_med` is a dead feature (`categories_ == [0.0]` in both pickles). Always pass `0.0`; never ask the user.
- Bins are right-closed `pd.cut`: `bmi_category` 18.5/25/30; `age_group` 30/45/60; `hba1c_category` 5.7/6.4; `bp_category` on systolic 120/130/140.
- Clamp `age` to 1–80 (NHANES topcodes at 80) and validate every numeric against the observed min–max in `nhanes_mapping.py`.

`app/ml/dr_model.py` — retinopathy. Load the **TorchScript** file (`torch.jit.load`, verified self-contained, returns `(1,5)` logits, embeds neither preprocessing nor softmax) for inference; keep the rebuilt `nn.Module` path for Grad-CAM, since hooks on scripted internals are not clean. The head is `Dropout(0.4) → Linear(1024,256) → ReLU → Dropout(0.2) → Linear(256,5)` — note the second dropout is **0.2**, not the 0.4 in `model_meta.json`; `strict=True` load was verified against the checkpoint's `state_dict` key, and outputs match TorchScript to 0.0 absolute difference.

Preprocessing: `crop_circle` (bounding-box crop of non-black pixels, `tol=10`) → `cv2.resize(224,224)` → ImageNet normalize. Label = `argmax(softmax)`; also expose `expected_severity = Σ i·p_i` for a smoother UI meter. TTA (hflip/vflip/both, prob-mean) behind a **query flag**, default off — torch here is a **CPU-only build** (`2.15.0+cpu`, no CUDA support in the wheel), so 4× TTA is a visible latency cost.

> Two honest unknowns: the shipped DenseNet was **not** trained by any notebook in this repo (notebook 04 trains three other models and was only run through one epoch), so the exact eval preprocessing (Ben Graham applied or not) and the TTA combination rule are unrecoverable. `ml/eval_retinopathy.py` resolves this empirically — score the labelled APTOS train split under each candidate preprocessing and pick the one reproducing the claimed 0.8175 acc / 0.894 QWK, then record the choice. It also recovers the missing per-class metrics and confusion matrix. The acc 0.82 vs weighted-F1 0.68 gap means weak Mild/Severe performance; the UI must disclose it.

Models load **once at startup** into a registry (the voting ensemble is 41 MB) and are served from a bounded thread pool so a slow CPU forward pass cannot block the event loop.

## Phase 4 — Postgres schema

`users` (role enum patient/clinician/admin), `patient_profiles`, `profile_answers` (one row per answer, versioned — `answered_at`, never overwritten, so history is real), `assessments` (tier, probability, threshold, label, contributing factors JSONB, `created_at` → **this table is the dashboard trend**), `dr_scans` (image path, class, confidence, per-class probs, expected severity, Grad-CAM path), `medical_reports` (form fields + optional PDF), `glucose_readings`, `news_articles`, `forum_topics`/`forum_posts`/`post_likes`, `quiz_questions`/`quiz_attempts`/`streaks`, `game_scores`, `question_bank` (admin-authored mirror of the graph's `Question` nodes), `notifications` (drives the "1 new profile question" alert), `audit_log`. Alembic from the start.

Uploaded images and PDFs go to a local volume via a storage abstraction, with content-type **and** magic-byte validation, a size cap, and generated filenames — never the client's. Uploads are treated as untrusted input.

## Phase 5 — Neo4j: graph schema, adaptive questions, personalization

*(Detailed schema, selection algorithm and Cypher are specified in the section the design pass produced — see "Graph design" below.)*

## Phase 6 — API

`/api/v1/` with JWT (argon2 hashes, short access token + refresh), role dependencies, and ownership checks on every patient-scoped route — a clinician may read assigned patients, a patient only themselves, enforced in a dependency rather than per-handler. Rate-limit auth and upload routes.

Key routes: `POST /auth/{register,login,refresh}` · `GET/PATCH /profile` · `GET /questions/next` (the adaptive pick) · `POST /questions/{id}/answer` (→ recompute → new timeline point) · `POST /assessments/run` · `GET /assessments/timeline` · `POST /scans` (fundus upload → DR result) · `GET /scans/{id}/explain` (Grad-CAM + graph-linked explanation) · `POST /reports` (unlocks the clinical tier) · `GET /dashboard` (one aggregated payload per the template's widgets) · `GET /insights/{cohort,recommendations}` · `/news` · `/forums` · `/quiz` · `/game/scores` · `/admin/*`.

The assistant endpoint is **retrieval over the Neo4j knowledge graph with templated responses — not an LLM**, unless you want to add one later; it answers from the patient's own facts and the graph, and every health output carries the "screening, not a diagnosis" disclaimer already written into the template.

## Phase 7 — Frontend

The template is a self-extracting bundler board file, not hand-written HTML. Extraction is **verified working**: line 572 holds a `__bundler/manifest` JSON of 13 gzip+base64 entries; each is itself a nested bundle whose inner `__bundler/template` holds the real source as `<x-dc>` markup plus a `data-dc-script` logic class. Total real source ≈ **385 KB**; the other 2.4 MB is React 18.3.1 UMD + a generated `dc-runtime` + three woff2 subsets, each duplicated 13×. Discard all of that — there are **zero images and zero data: URIs** in the file.

A one-off `ml/`-adjacent script (`tools/extract_template.py`) writes the 13 inner sources to `frontend/.template-src/` as a porting reference. Then port by hand, translating the directives: `{{expr}}` → JSX, `sc-camel-on-click` → `onClick` (any `sc-camel-*` → camelCase prop), `<sc-for list as>` → `.map()`, `<sc-if value>` → conditional, `<sc-raw-select>` → `<select>`, `<helmet>` → head.

**Design tokens → `tailwind.config.ts`.** The template has only four CSS custom properties (`--mx/--my` pointer parallax, `--lx/--ly` glow) — every colour is a hardcoded hex repeated inline, so the palette must be lifted into real tokens:

| token | value |
|---|---|
| `ink` / `ink-muted` / `ink-subtle` | `#0B1F33` / `#4B5B6E` / `#8493A6` |
| `surface` / `card` / `surface-alt` | `#F5F7FA` / `#FFFFFF` / `#EEF2F7` |
| `border` / `border-strong` | `#DCE3EC` / `#B6C2D1` |
| `primary` / `primary-hover` / `primary-tint` | `#1657C4` / `#0F3F92` / `#E8F0FC` |
| `navy` / `navy-deep` | `#0B1F33` / `#081A2E` |
| `success` (in-range) / `success-tint` / `success-bright` | `#0F766E` / `#E3F4F1` / `#3FC4B4` |
| `danger` / `danger-text` / `danger-tint` | `#C2283A` / `#8E1626` / `#FCEBED` |
| `warning` / `warning-text` | `#FDF0DF` / `#8A3F06` |

Fonts `Instrument Serif` (headings, 400) + `Plus Jakarta Sans` (UI, 400–800), self-hosted once. Radii 10 (buttons/rows) / 14 (cards) / 999 (pills); shadow `0 1px 2px rgba(11,31,51,.05)` base, `0 16px 40px rgba(11,31,51,.08)` raised; `.lift:hover` → `translateY(-6px) rotateX(2deg)`. Keep the template's accessibility work as-is — `:focus-visible` 3px outline, 44px targets, the ARIA roles on the data tables and the `role="alertdialog"` modal — and keep its `@media (prefers-reduced-motion: reduce)` reset. No dark mode (the template has none); the navy areas are deliberate, not a theme.

Charts are hand-authored inline SVG in the template with no chart library. Rebuild them as small typed components (`LineChart`, `RiskGauge`, `ConfidenceMeter`) that take real data and keep the template's `aria-label` descriptions — do not pull in a chart library for three chart types.

All 13 pages are in scope: Landing, Sign in, Sign up, Dashboard, Question alert, Profile bot, Assistant + image check, Medical report, News, Forums, Quiz, Bloodstream Run, Admin. Navigation is already real per-page links (`Dashboard.dc.html` etc.), so it maps 1:1 onto React Router routes. Gaps to add, which the template lacks: a **toast system**, a **settings/profile-edit page**, a **dedicated retinopathy upload screen** (today it is an attach button inside the Assistant chat), and the **risk gauge**. Replace the hardcoded mock data throughout — the dashboard's "112 mg/dL", "78% time in range", the 9-point glucose polyline, the 5 profile questions, 5 forum threads, 6 news articles, 3 quiz questions, 5 admin rows — with API data, and fill the authoring placeholders (`[ARTICLE SUMMARY…]`, `[AUTHOR] · [DATE]`, `[MAX SIZE]`, `[YOUR ORGANISATION] · [CONTACT]`).

## Phase 8 — Seed, run, verify

`make seed` loads the graph schema + question bank + knowledge graph + interventions, then synthesizes demo patients (sampled from real NHANES rows so cohorts are realistic) across all three roles, plus news/forum/quiz content. `make up` brings the stack up; `make train` regenerates the lifestyle model and SHAP file.

---

## Verification

1. `docker compose up` → `/health` reports Postgres + Neo4j + both model tiers loaded; `/docs` renders.
2. **Parity test (critical):** a pytest asserting the API's clinical-tier probability matches a direct `pkg['model'].predict_proba(pkg['preprocessor'].transform(df))` call on the same input to within 1e-9. This is what catches the `1.0`/`2.0`-vs-`True` and column-order traps, which otherwise fail silently rather than erroring.
3. **Risk responsiveness test:** submit a sequence of profile answers and assert the lifestyle probability actually changes and the timeline gains a point per answer — the specific failure this plan exists to prevent. Also assert the clinical tier stays `null` until a Medical Report supplies HbA1c, then populates.
4. **Retinopathy accuracy test:** run `ml/eval_retinopathy.py` over a labelled APTOS subset and assert the chosen preprocessing reproduces ≈0.82 accuracy / ≈0.89 QWK. If no candidate does, the preprocessing is still wrong — fail loudly rather than ship a miscalibrated endpoint.
5. **Adaptive engine test:** with an empty profile, assert `/questions/next` returns a high-information-value question (an `hba1c`-adjacent or family-history item), that answered questions are not re-asked before their TTL, that stale ones return, and that repeated calls vary (tie-break randomness).
6. **Graph tests** against a real Neo4j: cohort query returns demo neighbours; recommendations return a traceable path; the DR explanation links the predicted stage back to the patient's own risk drivers.
7. **Authorization tests:** patient A cannot read patient B's profile, scans, reports or timeline; a patient cannot reach `/admin/*`; a clinician only sees assigned patients.
8. End-to-end in the browser: register → profile bot answers → dashboard trend moves → upload a fundus image → DR result + Grad-CAM → submit a medical report → clinical badge unlocks → cohort and recommendation panels populate → admin publishes a question → the alert modal appears for the patient.

---

## Risks

- **Leakage must not be laundered into the product.** Never present 0.9623 AUC as predictive accuracy. The README and the UI state what each tier does and does not mean.
- **Silent feature-encoding failures.** `handle_unknown='ignore'` turns every mistake into a plausible-looking number instead of an error. Verification step 2 is the guard; it is not optional.
- **Unrecoverable DR training provenance.** Mitigated by empirical recovery (step 4) rather than assumption. If the original Kaggle/Colab notebook can be retrieved, it settles both unknowns definitively.
- **CPU-only inference.** DenseNet-121 forward passes and the 41 MB voting ensemble on CPU, with TTA off by default, bounded thread pool, and warm model loading at startup.
- **Clinical safety framing.** Every health-facing output carries the screening-not-diagnosis disclaimer the template already drafted; nothing in the UI tells a user they do or do not have diabetes.

---

## Graph design

One coherent graph covers all four requested scopes. The spine is
`Patient → Answer → Question → Feature → RiskFactor → {Condition, Intervention}`,
which is what makes the pieces interlock: the same `Feature` node that a question fills is the node a model attributes risk to, the node that evidences a risk factor, and therefore the node from which a recommendation path starts.

### Node labels

| Label | Properties | Mirrors Postgres? |
|---|---|---|
| `Patient` | `id` (uuid, = `patient_profiles.id`), `age_group`, `gender`, `risk_band`, `created_at` | yes — traversal keys only, no PII |
| `Question` | `id`, `code`, `text`, `topic`, `answer_type` (`single`/`multi`/`number`/`text`), `options` (list), `unit`, `min`, `max`, `ttl_days` (null = never stale), `information_value` (0–1), `tier` (`lifestyle`/`clinical`/`both`), `is_active`, `alert_on_publish`, `order_hint` | yes — `question_bank` |
| `Feature` | `name`, `kind` (`numeric`/`categorical`), `unit`, `tier`, `information_value`, `nhanes_code` | no — graph-native |
| `Answer` :`Event` | `id`, `value_raw`, `value_norm`, `answered_at`, `source` (`signup`/`bot`/`report`/`admin`) | yes — `profile_answers` |
| `Assessment` :`Event` | `id`, `tier`, `probability`, `threshold`, `label`, `band`, `created_at` | yes — `assessments` |
| `Scan` :`Event` | `id`, `dr_class`, `severity` (0–4), `confidence`, `created_at` | yes — `dr_scans` |
| `RiskFactor` | `code`, `name`, `category` (`metabolic`/`lifestyle`/`demographic`/`clinical`), `modifiable` (bool), `description` | no |
| `Condition` | `code`, `name`, `icd10`, `description` | no |
| `Complication` | `code`, `name`, `stage` (int, null if unstaged), `description` | no |
| `Symptom` | `code`, `name` | no |
| `Medication` | `code`, `name`, `drug_class` | no |
| `Intervention` | `code`, `name`, `category` (`diet`/`activity`/`screening`/`sleep`/`smoking`/`clinical`), `effort` (`low`/`medium`/`high`), `evidence_level` (`A`/`B`/`C`), `description` | no |
| `Content` | `id`, `kind` (`article`/`quiz`/`tip`), `title`, `slug` | yes — `news_articles` / `quiz_questions` |

The shared `:Event` label on `Answer`/`Assessment`/`Scan` is what makes scope (d) work: one `MATCH (p)-[:RECORDED]->(e:Event)` returns the whole patient history in order, whatever its kind.

### Relationships

```
(Patient)   -[:RECORDED]->            (Event)                      // Answer | Assessment | Scan
(Event)     -[:FOLLOWS]->             (Event)                      // per-patient chronological chain
(Answer)    -[:TO]->                  (Question)
(Question)  -[:FILLS]->               (Feature)
(Assessment)-[:DRIVEN_BY {shap, direction, rank}]-> (Feature)      // per-assessment attribution
(Patient)   -[:HAS_FACTOR {value, severity, since, derived_from}]-> (RiskFactor)
(Feature)   -[:EVIDENCES {rule, threshold}]->       (RiskFactor)
(RiskFactor)-[:INCREASES_RISK_OF {strength}]->      (Condition)
(RiskFactor)-[:MITIGATED_BY {expected_effect, evidence_level}]->  (Intervention)
(Intervention)-[:EXPLAINED_BY]->      (Content)
(Condition) -[:LEADS_TO {typical_onset_years}]->    (Complication)
(Complication)-[:NEXT_STAGE]->        (Complication)               // No_DR → Mild → … → Proliferate_DR
(Condition) -[:TREATED_BY]->          (Medication)
(Condition) -[:PRESENTS]->            (Symptom)
(Scan)      -[:INDICATES]->           (Complication)
(Patient)   -[:SIMILAR_TO {score, computed_at}]->  (Patient)       // materialized, see below
```

### Constraints and indexes (`app/graph/schema.cypher`)

```cypher
CREATE CONSTRAINT patient_id      IF NOT EXISTS FOR (n:Patient)      REQUIRE n.id   IS UNIQUE;
CREATE CONSTRAINT question_code   IF NOT EXISTS FOR (n:Question)     REQUIRE n.code IS UNIQUE;
CREATE CONSTRAINT feature_name    IF NOT EXISTS FOR (n:Feature)      REQUIRE n.name IS UNIQUE;
CREATE CONSTRAINT riskfactor_code IF NOT EXISTS FOR (n:RiskFactor)   REQUIRE n.code IS UNIQUE;
CREATE CONSTRAINT condition_code  IF NOT EXISTS FOR (n:Condition)    REQUIRE n.code IS UNIQUE;
CREATE CONSTRAINT compl_code      IF NOT EXISTS FOR (n:Complication) REQUIRE n.code IS UNIQUE;
CREATE CONSTRAINT interv_code     IF NOT EXISTS FOR (n:Intervention) REQUIRE n.code IS UNIQUE;
CREATE CONSTRAINT med_code        IF NOT EXISTS FOR (n:Medication)   REQUIRE n.code IS UNIQUE;
CREATE CONSTRAINT answer_id       IF NOT EXISTS FOR (n:Answer)       REQUIRE n.id   IS UNIQUE;
CREATE CONSTRAINT assessment_id   IF NOT EXISTS FOR (n:Assessment)   REQUIRE n.id   IS UNIQUE;
CREATE CONSTRAINT scan_id         IF NOT EXISTS FOR (n:Scan)         REQUIRE n.id   IS UNIQUE;

CREATE INDEX question_active  IF NOT EXISTS FOR (n:Question)   ON (n.is_active, n.tier);
CREATE INDEX event_time       IF NOT EXISTS FOR (n:Event)      ON (n.created_at);
CREATE INDEX answer_time      IF NOT EXISTS FOR (n:Answer)     ON (n.answered_at);
CREATE INDEX assessment_tier  IF NOT EXISTS FOR (n:Assessment) ON (n.tier, n.created_at);
CREATE INDEX patient_band     IF NOT EXISTS FOR (n:Patient)    ON (n.risk_band, n.age_group);
```

### Question-bank model

Each `Question` is generated from `ml/nhanes_mapping.py`, so the graph cannot drift from the model. `answer_type` + `options` + `min`/`max` drive both the bot UI and the Pydantic validator; `FILLS` names the feature the answer populates.

Answer normalization (`value_raw` → `value_norm`) is where the model's conventions are enforced, once, in `services/questions.py`:

- `single` on a Yes/No question → `"Yes"` ⇒ `1.0`, `"No"` ⇒ `2.0`, `"Not sure"` ⇒ `None` (so the imputer handles it, matching NHANES 7/9 → `NaN`).
- `single` on an enum → the NHANES integer (`WHQ030`: Overweight ⇒ `1.0`, Underweight ⇒ `2.0`, About right ⇒ `3.0`).
- `number` → float, range-validated against `min`/`max`.
- `text` → stored for the record, `value_norm = None`; free text never reaches a feature vector.
- `multi` → a list; only used for non-feature profiling questions (e.g. symptoms), which attach to `Symptom` nodes rather than a `Feature`.

Derived features (`bmi_x_age`, `sugar_per_cal`, …) have **no** `Question` and are never asked; they are computed in `app/ml/features.py` from their parents. Categorical bins (`bmi_category`, `age_group`, `bp_category`) likewise — they are derived, not asked.

**Staleness TTL by category**, set on each `Question`:

| category | `ttl_days` | why |
|---|---|---|
| `gender`, `ethnicity`, `family_diabetes`, `ever_smoked` | `null` | immutable or monotonic — never re-asked |
| `age` | 365 | |
| diet recall (`calories`, `sugar_g`, `fiber_g`) | 7 | a 24-hour recall is stale within a week |
| activity (`vigorous_work`, `vigorous_recreation`), `sleep_trouble` | 30 | |
| `systolic_bp`, `diastolic_bp` | 30 | |
| `bmi`, `waist_cm`, `weight_perception` | 90 | |
| conditions (`has_hypertension`, `heart_failure`, `coronary_disease`) | 365 | |
| labs (`hba1c`, `total_cholesterol`, `creatinine`, `uric_acid`) | 180 | normally arrive via Medical Report, not the bot |

### Selection algorithm

```
score = information_value × need × jitter

need  = 1.0                                        if never answered
      = 0.7 × min(1, (age_days − ttl_days) / ttl_days)   if answered and age_days > ttl_days
      = 0.0                                        if fresh, or ttl_days IS NULL and answered

jitter = 0.85 + 0.30 × rand()
```

`need` makes a never-answered question always outrank a merely-stale one of equal value; `jitter` of ±15% reshuffles only near-ties, so the sequence feels varied without ever asking something low-value first. Returns a small batch (default 3) so the bot can queue questions.

```cypher
// app/graph/repositories/questions.cypher — next_questions
MATCH (q:Question)
WHERE q.is_active AND q.tier IN $tiers
OPTIONAL MATCH (p:Patient {id: $patient_id})-[:RECORDED]->(a:Answer)-[:TO]->(q)
WITH q, max(a.answered_at) AS last_answered
WITH q, last_answered,
     CASE WHEN last_answered IS NULL THEN null
          ELSE duration.inDays(last_answered, datetime()).days END AS age_days
WITH q, last_answered, age_days,
     CASE
       WHEN last_answered IS NULL                  THEN 1.0
       WHEN q.ttl_days IS NULL                     THEN 0.0
       WHEN age_days > q.ttl_days
         THEN 0.7 * (CASE WHEN toFloat(age_days - q.ttl_days) / q.ttl_days > 1.0
                          THEN 1.0 ELSE toFloat(age_days - q.ttl_days) / q.ttl_days END)
       ELSE 0.0
     END AS need
WHERE need > 0
RETURN q.code AS code, q.text AS text, q.topic AS topic,
       q.answer_type AS answer_type, q.options AS options,
       q.unit AS unit, q.min AS min, q.max AS max,
       need, q.information_value AS iv,
       q.information_value * need * (0.85 + 0.30 * rand()) AS score,
       last_answered IS NULL AS is_new
ORDER BY score DESC
LIMIT $limit;
```

The Python wrapper in `services/questions.py` runs this in a read transaction, filters by `tier` (clinical-tier lab questions are only offered to a patient who has started a Medical Report), and falls back to a fixed `order_hint` ordering if the graph is unreachable — the bot degrades rather than breaking.

### Getting SHAP into the graph

`information_value` is a normalized mean |SHAP| per **source feature**, written onto both `Feature` and the `Question` that fills it.

`ml/explain.py`:

1. `shap.TreeExplainer` does **not** accept a `VotingClassifier`. But all four sub-estimators (RF, GB, XGB, LGBM) *are* tree models, so explain each one separately on the transformed matrix and average the SHAP values with equal weights — which is exactly what `voting='soft'` does to their probabilities. Validate by checking the summed SHAP + base value reconstructs the ensemble's mean prediction.
2. Aggregate from encoded columns back to source features: take `preprocessor.get_feature_names_out()`, map each one-hot column to its parent (`hba1c_category_Normal` → `hba1c_category`), and **sum** mean |SHAP| across a parent's columns. Without this, a 4-level categorical is diluted across 4 columns and systematically under-ranked.
3. Fold derived features back onto their askable parents — `hba1c_x_waist` contributes to both `hba1c` and `waist_cm` — so a question inherits the value of everything it unlocks. This is what correctly ranks `waist_cm` above `uric_acid`.
4. Normalize to 0–1, write `models/lifestyle/feature_importance.json`, and have `make seed` / `make train` push it into the graph with a single `UNWIND … MERGE` so re-training re-ranks the question bank automatically.

**Fallback** if the SHAP step is slow or fails: mean of the sub-estimators' normalized `feature_importances_` (the figures already recovered — `hba1c` 0.229, `family_diabetes_1.0` 0.027, `bmi_x_age` 0.026 …), with the same aggregation. The engine must never block on SHAP; `information_value` has a seeded default for every question.

Computed **offline at training time**, not per request. Per-assessment attribution is separate: `services/risk.py` computes per-patient SHAP for the top ~8 features at assessment time and writes them as `DRIVEN_BY {shap, direction, rank}`, which is what the dashboard's "what's driving your risk" panel and the clinician view read.

### Personalization queries

**"Patients like you"** — cohort comparison. `SIMILAR_TO` is materialized by a nightly job (Jaccard over shared `HAS_FACTOR` plus same `age_group`/`gender`) because an on-the-fly all-pairs comparison does not scale; the read query is then cheap:

```cypher
MATCH (me:Patient {id: $patient_id})-[s:SIMILAR_TO]->(peer:Patient)
WITH me, peer, s.score AS sim ORDER BY sim DESC LIMIT 50
MATCH (peer)-[:RECORDED]->(a:Assessment {tier: 'lifestyle'})
WITH me, peer, sim, a ORDER BY a.created_at DESC
WITH me, peer, sim, head(collect(a)) AS latest
OPTIONAL MATCH (me)-[:RECORDED]->(ma:Assessment {tier: 'lifestyle'})
WITH sim, latest, ma ORDER BY ma.created_at DESC
WITH collect({sim: sim, p: latest.probability})[0..50] AS peers,
     head(collect(ma.probability)) AS my_prob
RETURN my_prob,
       size(peers)                                            AS cohort_size,
       reduce(t = 0.0, x IN peers | t + x.p) / size(peers)     AS cohort_mean,
       my_prob - reduce(t = 0.0, x IN peers | t + x.p) / size(peers) AS delta;
```

A second query returns the factors **over-represented in the cohort but absent in the patient**, which is the honest version of a "people like you also…" insight.

**Recommendations with a traceable path** — the path is the point: it is returned, not just the answer, so the UI can render *"your waist measurement → central adiposity → waist-targeted activity"*.

```cypher
MATCH (p:Patient {id: $patient_id})-[h:HAS_FACTOR]->(rf:RiskFactor {modifiable: true})
MATCH path = (rf)-[m:MITIGATED_BY]->(i:Intervention)
OPTIONAL MATCH (i)-[:EXPLAINED_BY]->(c:Content)
OPTIONAL MATCH (p)-[:RECORDED]->(a:Assessment {tier: 'lifestyle'})-[d:DRIVEN_BY]->(f:Feature)-[:EVIDENCES]->(rf)
WITH rf, i, m, h, collect(DISTINCT c {.id, .kind, .title, .slug}) AS content,
     coalesce(max(abs(d.shap)), 0.0) AS attribution,
     [n IN nodes(path) | labels(n)[0] + ':' + coalesce(n.name, n.code)] AS trace
RETURN i.code AS code, i.name AS name, i.category AS category,
       i.effort AS effort, i.evidence_level AS evidence,
       rf.code AS because_of, rf.name AS because_of_name,
       m.expected_effect AS expected_effect, content, trace,
       attribution * m.expected_effect *
         (CASE i.effort WHEN 'low' THEN 1.0 WHEN 'medium' THEN 0.8 ELSE 0.6 END) AS priority
ORDER BY priority DESC LIMIT 6;
```

Ranking by the patient's own SHAP attribution × expected effect × an effort discount is what makes this personalized rather than a static tip list. `modifiable: true` is essential — never recommend an action against an unmodifiable factor like ethnicity or family history.

**Explaining a DR scan** by linking the stage back to the patient's own risk drivers:

```cypher
MATCH (p:Patient {id: $patient_id})-[:RECORDED]->(s:Scan {id: $scan_id})-[:INDICATES]->(comp:Complication)
OPTIONAL MATCH (comp)-[:NEXT_STAGE]->(next:Complication)
OPTIONAL MATCH (cond:Condition)-[l:LEADS_TO]->(comp)
OPTIONAL MATCH (p)-[:HAS_FACTOR]->(rf:RiskFactor)-[ir:INCREASES_RISK_OF]->(cond)
OPTIONAL MATCH (rf)-[:MITIGATED_BY]->(i:Intervention)
RETURN s.dr_class AS stage, s.severity AS severity, s.confidence AS confidence,
       comp.description AS what_it_means,
       next.name AS next_stage, l.typical_onset_years AS typical_onset_years,
       collect(DISTINCT {factor: rf.name, modifiable: rf.modifiable,
                         strength: ir.strength}) AS your_drivers,
       collect(DISTINCT i.name)[0..4] AS what_you_can_do;
```

**Risk-evolution timeline** — the `:Event` chain makes this one traversal across all three event kinds:

```cypher
MATCH (p:Patient {id: $patient_id})-[:RECORDED]->(e:Event)
WHERE e.created_at >= datetime() - duration({days: $days})
OPTIONAL MATCH (e)-[:TO]->(q:Question)
OPTIONAL MATCH (e)-[d:DRIVEN_BY]->(f:Feature)
WITH e, labels(e) AS ls, q,
     collect({feature: f.name, shap: d.shap, direction: d.direction})[0..5] AS drivers
RETURN [l IN ls WHERE l <> 'Event'][0] AS kind,
       coalesce(e.created_at, e.answered_at) AS at,
       e.probability AS probability, e.band AS band, e.tier AS tier,
       e.dr_class AS dr_class, q.text AS question, drivers
ORDER BY at;
```

### Answer → recompute → timeline flow

On `POST /questions/{code}/answer`, in order:

1. Validate against the `Question` node's `answer_type` / `options` / `min` / `max`.
2. Normalize to `value_norm` per the rules above; insert a **new** `profile_answers` row in Postgres (never an update — history is the product).
3. Rebuild the patient's full feature frame from the latest answer per feature, recompute derived features and bins.
4. Run the **lifestyle** model → probability, threshold, label, band. Run the **clinical** model only if `hba1c` is present and fresh; otherwise its result is `null` and the UI shows the tier as locked.
5. Compute per-patient SHAP for the top features.
6. Write the `assessments` row (this is the dashboard trend point) and the `dr_scans`-style audit entry.
7. Project into Neo4j in one write transaction: `MERGE` the `Answer` and `Assessment` nodes, link `RECORDED`, chain `FOLLOWS` from the previous event, write `DRIVEN_BY` edges, and re-derive `HAS_FACTOR` edges from the `Feature)-[:EVIDENCES]->(RiskFactor` rules (e.g. `bmi >= 30` ⇒ `obesity`, `systolic_bp >= 130` ⇒ `hypertension`, `family_diabetes = 1.0` ⇒ `family_history`). Update `Patient.risk_band`.
8. Enqueue the next question batch and, if a high-value question is newly due, insert a `notifications` row — this is what fires the template's `role="alertdialog"` "1 new profile question" popup.

Steps 3–7 run in a background task with the API returning the new assessment immediately; the graph projection is idempotent (`MERGE` on ids) so a retry is safe. **If Neo4j is down the answer still persists and the risk still recomputes** — only personalization degrades. That is the one-way dependency the architecture needs.

**Profile completeness** (the template's "4 of 5 questions" tile) is derived, not stored:
`completeness = Σ information_value over answered-and-fresh questions ÷ Σ information_value over all active questions`, reported both as that weighted percentage (for the progress bar) and as a plain `answered / total` count (for the label). Weighting by information value means answering a high-value question visibly moves the bar — a count alone would not.

### Seeding

- **Question bank** — generated from `ml/nhanes_mapping.py` into `app/graph/seed/questions.cypher` by a script, never hand-written, plus `information_value` from `feature_importance.json`. It also seeds the `Feature` nodes and the `FILLS` edges.
- **Knowledge graph** — a hand-authored, reviewed `app/graph/seed/knowledge.cypher`: type 1 / type 2 / gestational / prediabetes `Condition`s; the five retinopathy stages as `Complication`s chained by `NEXT_STAGE` and matching the model's exact class order `[No_DR, Mild, Moderate, Severe, Proliferate_DR]`; nephropathy, neuropathy, cardiovascular disease; symptoms; drug classes (metformin, sulfonylureas, GLP-1, SGLT2, insulin). Every clinical claim carries an `evidence_level` and a source note, and nothing in it is generated by a model.
- **Interventions + `EVIDENCES` rules** — `app/graph/seed/interventions.cypher`, each `MITIGATED_BY` edge carrying `expected_effect` and `evidence_level`.
- **Demo patients** — `make seed` samples ~200 real NHANES adult rows, synthesizes users/profiles/answers/assessments from them, then runs the `SIMILAR_TO` job. Sampling real rows rather than inventing numbers is what makes "patients like you" return a plausible cohort on day one and keeps the demo honest about the underlying distribution. Three accounts are created for the three roles, with the clinician assigned a subset of the demo patients.

### Graph-specific risks

- **Two sources of truth.** Mitigated by the rule that Postgres owns records and the graph is rebuildable (`make reproject`), with graph writes idempotent and never the only copy of anything.
- **`SIMILAR_TO` cost.** All-pairs is quadratic; it is a nightly batch over `HAS_FACTOR` sets restricted to the same `age_group`/`gender` bucket, not a request-time computation.
- **Cohort privacy.** Cohort queries return aggregates only, with a minimum cohort size (refuse to report below ~20 peers) so an individual cannot be re-identified from a comparison. `Patient` nodes hold no name, email or free text.
- **Stale `information_value`.** Re-training changes the ranking; `make train` always re-pushes it, and the value is stamped with the model version the question bank was ranked against.
- **Over-asking.** A per-session cap (default 3) and a per-question cooldown stop the engine from re-asking a stale diet question every day; `need` is capped at 0.7 for stale items precisely so unanswered questions always come first.

