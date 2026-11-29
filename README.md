# GlucoSphere

Two-tier diabetes risk scoring, retinopathy screening, and Neo4j-driven
personalisation — a FastAPI + Postgres + Neo4j backend behind a React frontend
built to the supplied design template.

> A screening and self-tracking tool built on public research datasets. **Not a
> medical device.** It has not been clinically validated and must not be used to
> diagnose, rule out, or decide treatment for any condition.

---

## Quick start

`make` is optional — every target below is also given as a raw command, because
GNU Make is not installed on Windows by default.

```bash
cp .env.example .env     # set SECRET_KEY before exposing anything
docker compose up -d --build        # or: make up
```

### Recommended on a machine with a small system drive

Docker stores its disk image on `C:` by default, and the API image is large
(Torch alone unpacks to several GB). If `C:` is short on space the build dies
mid-install with `rpc error: ... EOF`, and it can take the running containers
with it.

Either move Docker Desktop's disk image to a roomier drive (Settings →
Resources → Advanced → Disk image location), or run the **databases in Docker
and the API natively**, which needs no image build and is otherwise identical:

```bash
docker compose up -d postgres neo4j

# once
PYTHONPATH=backend:ml python -m app.seed --create-tables

# then
PYTHONPATH=backend:ml python -m uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
```

On Windows PowerShell, set the variables first:

```powershell
$env:PYTHONPATH="backend;ml"
python -m app.seed --create-tables
python -m uvicorn app.main:app --reload --port 8000
```

| | |
|---|---|
| Web | http://localhost:5173 |
| API docs | http://localhost:8000/docs |
| Health | http://localhost:8000/health |
| Neo4j browser | http://localhost:7474 |

The API seeds itself on first boot — question bank, knowledge graph, ~160 demo
patients built from real NHANES rows, and content. That takes a few minutes
because each demo patient runs a real assessment. To re-run it by hand:
`docker compose exec api python -m app.seed` (or `make seed`).

The demo population is large on purpose: cohort comparisons are withheld below
20 peers **in the same age and sex bucket**, so a smaller population leaves that
feature permanently invisible. Set `DEMO_PATIENTS` lower for a faster, less
complete seed.

**Demo accounts** — password `glucose123` for all three:

| role | email |
|---|---|
| patient | `amira@example.com` |
| clinician | `dr.said@example.com` |
| admin | `admin@example.com` |

Data and models are **not in git** (100 MB+). Place them at `data/nhanes/*.csv`,
`data/aptos2019-blindness-detection/`, and `models/clinical/`,
`models/retinopathy/`. `make train` produces `models/lifestyle/`.

---

## The problem this solves

The shipped `diabetes_model_v3.pkl` cannot drive a trackable risk score. HbA1c
and its one-hot categories carry roughly **45%** of its importance, so with no
lab values the imputer pins half the signal to "healthy" and every user
collapses to the base rate — a flat line on a dashboard meant to respond.

Worse, its target is *"has a doctor told you that you have diabetes?"* while one
of its features encodes *"HbA1c is in the diabetic range"*. Its reported 0.962
AUC is partly tautological.

So there are **two tiers**:

| tier | inputs | role |
|---|---|---|
| **lifestyle** (trained here) | demographics, questionnaire, diet, self-reported measurements. **No labs.** | the tracked score — recomputed on every answer, drives the trend |
| **clinical** (`v3`) | all 37 features including labs | a separate verified reading, **locked** until a medical report supplies HbA1c |

The lifestyle model reaches **0.8755 test ROC AUC** on 5,592 NHANES adults with
no leakage. Answering five profile questions moves a real score from 0.109 to
0.290.

Retinopathy screening reproduces the training notebook's figures: **~0.82
accuracy, 0.88–0.89 quadratic kappa**, with weak recall on mild disease. That
only holds with the notebook's exact preprocessing (filter at full resolution,
then resize); getting the order wrong drops accuracy to 0.20.

**[docs/MODELS.md](docs/MODELS.md) has the full measurements, the recovery
method, and the encoding traps.** Read it before changing anything in
`app/ml/`.

---

## Architecture

```
┌──────────┐   REST    ┌──────────────┐  SQLAlchemy  ┌────────────┐
│  React   │ ────────▶ │   FastAPI    │ ───────────▶ │ Postgres   │  source of truth
│  Vite    │           │              │              └────────────┘
│          │           │  ┌────────┐  │   Bolt       ┌────────────┐
└──────────┘           │  │ models │  │ ───────────▶ │   Neo4j    │  derived projection
                       │  └────────┘  │              └────────────┘
                       └──────────────┘
```

**Postgres owns every record. Neo4j is a rebuildable projection** (plus the
question bank and knowledge graph, which are graph-native). Graph nodes
mirroring a row carry only its id and the properties needed to traverse.

The practical consequence: **when Neo4j is down, answers still persist and risk
still recomputes** — only personalisation degrades. `make reproject` rebuilds
the whole graph from Postgres, so losing it is never losing data.

```
├─ ml/                 training; nhanes_mapping.py is the single source of truth
├─ backend/app/
│  ├─ ml/              model registry, feature building, DR inference, Grad-CAM
│  ├─ graph/           driver, schema.cypher, seeds, repositories
│  ├─ services/        risk, questions, assistant, storage
│  └─ api/v1/          76 endpoints
├─ frontend/src/
│  ├─ template/              GENERATED views, page CSS and the template's own JS
│  ├─ components/template/   TopBar, PageStyle, the Glu guide
│  └─ pages/                 one wrapper per screen: real data into a view
├─ tools/              template extractor and compiler
└─ docs/MODELS.md
```

### One source of truth for features

`ml/nhanes_mapping.py` declares every feature once: NHANES code, dtype, unit,
valid range, imputer fallback, the human-readable question, its options, and how
fast the answer goes stale. The trainer, the API's Pydantic schemas, the feature
builder and the Neo4j question bank are all generated from it, so a field cannot
drift between layers.

### The adaptive question engine

Selection runs as Cypher:

```
score = information_value × need × jitter

need   = 1.0                                          never answered
       = 0.7 × min(1, (age_days − ttl) / ttl)          answered but stale
       = 0.0                                          fresh, or never stale
jitter = 0.85 + 0.30 × rand()
```

`information_value` is mean |SHAP| per source feature, recomputed on every
retrain. Capping stale `need` at 0.7 guarantees an unanswered question always
outranks a stale one of equal value — the bot never re-asks yesterday's diet
recall while family history is still blank. The ±15% jitter reshuffles near-ties
so the sequence feels varied, never enough to promote a trivial question.

TTLs match what the answer measures: a 24-hour diet recall goes stale in 7 days;
family history never expires and is never re-asked.

When the graph is unreachable the same formula runs in Postgres, and the API
reports `source: "postgres"` so a degraded engine is visible rather than silent.

### The graph

One graph, four concerns, deliberately interlocked:

```
Patient ─RECORDED→ (Answer│Assessment│Scan):Event ─FOLLOWS→ …
Answer  ─TO→ Question ─FILLS→ Feature ─EVIDENCES→ RiskFactor
Assessment ─DRIVEN_BY{shap}→ Feature
RiskFactor ─MITIGATED_BY{expected_effect}→ Intervention ─EXPLAINED_BY→ Content
RiskFactor ─INCREASES_RISK_OF→ Condition ─LEADS_TO→ Complication ─NEXT_STAGE→ …
Scan ─INDICATES→ Complication
Patient ─SIMILAR_TO{score}→ Patient
```

The spine is what makes it work: the same `Feature` node a question fills is the
node the model attributes risk to, the node that evidences a risk factor, and so
the node a recommendation path starts from. Recommendations are ranked by the
patient's **own** SHAP attribution × expected effect × an effort discount, and
return the path so the UI can show *why*. Only `modifiable: true` factors are
matched, so the app can never suggest changing your age or family history.

Cohort comparisons return aggregates only and are **withheld below 20 peers**,
so a comparison cannot identify an individual.

---

## The frontend is the template

`template/Diabetes Platform Template(1).html` is a self-extracting board file:
2.5 MB, of which only ~370 KB is real source. The rest is React UMD, a generated
runtime and three woff2 subsets, each duplicated once per page.

```bash
python tools/extract_template.py   # -> frontend/.template-src/, 13 readable pages
python tools/template_to_tsx.py    # -> frontend/src/template/*.view.tsx
```

`template_to_tsx.py` compiles each page's markup to a React view, so the app
renders the template's own markup rather than a hand copy. Its directives
(`{{expr}}`, `sc-for`, `sc-if`, `sc-camel-*`) become JSX. Wherever the template
shows sample data, `tools/template_overlays.py` swaps in a placeholder with an
exact-match edit. An edit that no longer matches fails the build instead of
being skipped. The landing slider and Bloodstream Run use the template's own
JavaScript, which runs unchanged through a small `DCLogic` adapter. Each
`src/pages/*.tsx` only fetches data and passes it to its view. **Do not edit
`src/template/`; change the overlays and re-run the compiler.**

The port keeps the template's own conventions rather than reinterpreting them:

* **No CSS framework.** The template styles everything with inline `style`
  attributes plus a small per-page `<style>` block, so the app does too.
  Tailwind was removed; its preflight fought the template's explicit values.
* **Per-page CSS, not one global sheet.** Several template pages reuse the same
  class names (`.bob`, `.ring`, `.draw`, `.flow`) with *different* keyframes.
  Concatenating them would let the last page loaded silently redefine every
  earlier page's animation, so `<PageStyle>` mounts exactly one block at a time
  and removes it on unmount — which is also how the game page gets its dark
  `body` background without leaking it into the rest of the app.

Everything the template specifies is preserved: the 46px Instrument Serif
headings, the 36px extrabold KPI numbers, the staggered `.08s` tile entrance,
the `4px 14px 14px 14px` chat bubbles, the `999 1 560px` column ratios, the
`:focus-visible` ring, the 44px targets, the ARIA table roles and the
`prefers-reduced-motion` reset.

Additions the template does not have, built from its own card, type and chart
language:

* **Risk card** on the dashboard: a gauge, the trend since your first answer,
  and "what affects my score" in plain words.
* **Eye-photo check** in the assistant: a scanning animation, the grade, the
  confidence for each grade, a Grad-CAM heat map and an "explain this" button.
* **Glu, the guide**: a "Need help?" button on every signed-in page. It explains
  the current page, can walk you through it with a spotlight tour, and answers
  questions about the platform. It opens by itself on your first visit.
* **Photos** in news and forums. The seed photos are CC0 images from Openverse,
  with credits in `backend/app/seed_media/credits.json`. Uploads are re-encoded
  server-side, which strips EXIF and GPS data.

### Explainable AI: "Why my score"

The **Why my score** page (`/explain`, also linked from the dashboard risk card)
opens up the lifestyle model:

* **What moves your score**: per-person SHAP values from the four tree models,
  split into what raises and what lowers the score. The members do not share an
  output scale, so bars show *relative* influence and never claim
  percentage points. Inputs you cannot change (age, family history) are marked.
* **What could bring it down**: each realistic healthy change (waist, blood
  pressure, exercise, fibre, sugar…) is scored on the real model with every other
  answer kept the same. Only changes that actually lower the score are suggested.
* **Confounding warning**: survey data has reverse causation (people already
  diagnosed eat less, lose weight, take blood pressure medicine). When the model
  scores a healthy change *higher*, the page explains why instead of suggesting
  the unhealthy direction.
* **Try it yourself**: sliders re-run the model live (`POST
  /assessments/what-if`). Nothing is saved.
* **Explain it in plain words**: the AI summarises the results. Only the score
  and factor names are sent.
* **Model card**: data, target, AUC, recall and precision in plain numbers, and
  limits.

SHAP explainers are built once at startup (about 15 s, in the background), so a
full explanation takes about 1 s afterwards. Eye photos are explained separately,
with Grad-CAM heat maps in the Assistant.

### The AI quiz (Learn)

Every round is new. With a Groq key, `POST /quiz/round` asks the model for 8
questions on the chosen theme and difficulty. It is given the reviewed quiz bank
and knowledge-graph facts as source material, and the player's last 40 questions
to avoid. Each question is then validated:

* A malformed question (bad options, an out-of-range answer index, a missing
  reason for an option) is dropped, never repaired by guessing.
* Near-repeats of the player's recent questions are dropped by word overlap and
  spelling similarity.
* Options are shuffled on the server.
* Each question gets a photo from `seed_media/quiz` (CC0, credits in
  `credits.json`).

Questions are stored per player and checked on the server, so the answer never
reaches the browser before you choose.

**Gameplay:** 3 hearts, combo multipliers (x2 after 3 right in a row, x3 after
5), one **plot twist** myth-buster mid-round worth double, and a
**double-or-nothing** offer before the final question.

**Explainability after every answer:** why the right answer is right, a short
reason for *each* option, a "Did you know?" twist fact, and whether the question
was written by AI or comes from the reviewed bank. Without an AI key, rounds are
drawn from the reviewed bank.

### The AI assistant (Groq)

Set `GROQ_API_KEY` in `.env` and the assistant streams answers from Groq
(`LLM_MODEL`, default `openai/gpt-oss-120b`). Without a key, or if a call fails,
it falls back to answers built from the reviewed knowledge graph. A badge on the
page says which one you are getting.

* Each request includes the matching reviewed facts from the graph, and the
  system prompt tells the model to stay within them and to never diagnose.
* Your profile, scores and latest scan grade are sent **only** when you tick
  "Use my profile". Images are never sent to Groq.
* There is a per-user rate limit (`LLM_MESSAGES_PER_10_MINUTES`, default 30).

**Safety guards** (`backend/app/services/guardrails.py`):

- *Input guard* - before the model is called. Instant rules catch crisis messages
  (answered with helpline numbers), prompt-injection attempts and off-topic requests
  such as writing code; clear health questions pass straight through. Anything the
  rules cannot decide goes to Groq's policy classifier `openai/gpt-oss-safeguard-20b`
  with the last few turns, so follow-ups stay in scope. If it is slow (over 5 s) the
  message is let through and the next layers still apply.
- *Output guard* - the reply is released a sentence at a time, and each sentence is
  checked first: no code, no leaked instructions, no medicine doses, no diagnosis
  ("you have diabetes"), no contact details. The guard model then reviews the
  finished reply. A broken rule replaces the whole answer with a safe one, and the
  chat shows "Safety filter".
- Settings: `GUARD_MODEL`, `GUARD_TIMEOUT_S`, `GUARD_REVIEW_OUTPUT`.

## Commands

```bash
make up / down / logs / ps     # stack
make seed                      # questions, knowledge graph, demo patients
make reproject                 # rebuild Neo4j from Postgres
make migrate                   # alembic upgrade head

make dataset                   # row counts and missingness, both tiers
make train                     # retrain lifestyle model + SHAP
make eval-dr                   # re-derive DR preprocessing and real metrics
make test                      # 45 backend tests
make lint
```

### Developing without Docker

```bash
# API (needs postgres + neo4j, or point DATABASE_URL at SQLite)
PYTHONPATH=backend:ml python -m uvicorn app.main:app --reload

# Web — Vite proxies /api to :8000, so CORS never applies in dev
cd frontend && npm run dev
```

---

## Tests

45 tests. The ones that matter:

| file | what it protects |
|---|---|
| `test_parity.py` | the API's probability equals a direct `predict_proba` to 1e-12, for both tiers — plus each silent-encoding trap |
| `test_risk_flow.py` | the score actually moves as questions are answered, the timeline grows, the clinical tier stays locked without HbA1c |
| `test_questions_engine.py` | high-value questions first, no re-asking, stale answers return, selection varies but never inverts the ranking |
| `test_auth.py` | one patient cannot read another's data; login does not reveal which emails exist; refresh tokens rotate |

The parity suite is not optional. `handle_unknown="ignore"` means a bad encoding
produces a plausible number rather than an exception, so without it a corrupted
score looks exactly like a correct one.

---

## Security notes

- Argon2 password hashes; short-lived access tokens with rotating refresh
  tokens stored as SHA-256 fingerprints so logout can revoke them.
- Ownership is enforced in a FastAPI dependency, not per handler, so a new
  patient-scoped endpoint cannot forget the check. Clinicians see only assigned
  patients; an unauthorised read returns 404, not 403, so the endpoint cannot
  probe which ids exist.
- Uploads are validated by **magic bytes**, not the declared content type,
  capped while streaming, and stored under generated filenames.
- With an API key, the assistant's answers come from Groq, grounded in
  reviewed graph facts. A language model can still phrase something wrongly,
  so every answer is labelled as AI-written and as general information. Without
  a key, answers are templated from the reviewed graph and cannot invent a
  claim. Profile data leaves the server only after an explicit opt-in.
- Uploaded photos are re-encoded to JPEG, which drops all metadata, including
  location.

**Known trade-off:** tokens live in `localStorage`, which keeps the SPA
stateless against a separately deployed API at the cost of XSS exposure that
httpOnly cookies would avoid. Move to cookies plus CSRF protection before this
carries real patient data.

---

## Datasets

- **NHANES** (CDC, public domain) — demographics, examination, labs, diet,
  questionnaire. Target `DIQ010`.
- **APTOS 2019 Blindness Detection** (Kaggle) — 3,662 labelled fundus images
  across five retinopathy grades, 9.4:1 imbalance.

Both are survey/competition research data. Neither represents a clinical
population under screening conditions, which is part of why the measured numbers
should be read as upper bounds rather than expected field performance.
