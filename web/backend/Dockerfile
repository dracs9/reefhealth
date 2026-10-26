# Backend + worker image. Build context: repo root.
FROM python:3.13-slim

ARG WITH_SURFPERCH=0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PYTHONPATH=/repo:/repo/web/backend \
    TF_CPP_MIN_LOG_LEVEL=3

# libsndfile: audio decoding. Pango/HarfBuzz + fonts: WeasyPrint PDF export.
RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-inter fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Runtime deps of the reefhealth/reef_ai code paths the web app uses. The repo's
# pyproject pins CUDA torch, which a CPU container doesn't need, so the core is
# put on PYTHONPATH instead of being pip-installed.
RUN pip install --no-cache-dir numpy scipy pandas librosa soundfile scikit-learn \
    xgboost matplotlib pyyaml openpyxl tqdm

COPY web/backend/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
RUN if [ "$WITH_SURFPERCH" = "1" ]; then \
      pip install --no-cache-dir tensorflow-cpu==2.21.0 tensorflow-hub==0.16.1 ; fi

WORKDIR /repo
COPY reefhealth /repo/reefhealth
COPY reef_ai /repo/reef_ai
COPY web/backend /repo/web/backend
WORKDIR /repo/web/backend

EXPOSE 8000
