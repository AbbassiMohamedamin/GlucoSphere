# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/srv/backend:/srv/ml

WORKDIR /srv

# libgomp is required by lightgbm/xgboost; libglib/libgl by opencv.
RUN apt-get update && apt-get install -y --no-install-recommends \
      libgomp1 libglib2.0-0 libgl1 curl \
    && rm -rf /var/lib/apt/lists/*

# Torch is the single biggest layer, so install the CPU wheel on its own first:
# it then stays cached across every change to the rest of the dependencies.
RUN pip install --index-url https://download.pytorch.org/whl/cpu \
      torch==2.15.0 torchvision==0.29.2

COPY backend/pyproject.toml /srv/backend/pyproject.toml
RUN pip install --no-deps -e /srv/backend 2>/dev/null || true \
 && pip install \
      "fastapi==0.162.0" "uvicorn[standard]==0.54.0" "pydantic==2.14.2" \
      "pydantic-settings==2.7.1" "python-multipart==0.0.20" \
      "sqlalchemy==2.0.36" "alembic==1.14.0" "psycopg[binary]==3.2.3" \
      "neo4j==5.27.0" "groq==1.7.0" "pyjwt==2.10.1" "argon2-cffi==23.1.0" \
      "scikit-learn==1.9.1" "xgboost==3.4.1" "lightgbm==4.7.0" \
      "shap==0.54.1" "numpy==2.5.5" "pandas==3.0.5" \
      "opencv-python-headless==4.11.0.86" "pillow==13.0.0"

COPY backend /srv/backend
COPY ml /srv/ml

RUN useradd --create-home --uid 10001 app \
 && mkdir -p /srv/backend/storage \
 && chown -R app:app /srv/backend/storage
USER app

EXPOSE 8000
CMD ["sh", "-c", "python -m app.entrypoint && exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
