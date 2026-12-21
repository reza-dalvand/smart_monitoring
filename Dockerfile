FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# Iranian PyPI mirror (override with --build-arg if needed)
ARG PIP_INDEX_URL=https://mirror-pypi.runflare.com/simple
ARG PIP_TRUSTED_HOST=mirror-pypi.runflare.com
ENV PIP_INDEX_URL=${PIP_INDEX_URL} PIP_TRUSTED_HOST=${PIP_TRUSTED_HOST}

RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libgomp1 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-face.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Face deps are optional for now; flip to true when enabling face verification
ARG INSTALL_FACE=false
RUN if [ "$INSTALL_FACE" = "true" ]; then \
      apt-get update && apt-get install -y --no-install-recommends build-essential \
      && pip install --no-cache-dir cython \
      && pip install --no-cache-dir --no-build-isolation -r requirements-face.txt \
      && python -c "import insightface, onnxruntime; print('face deps OK')" \
      && rm -rf /var/lib/apt/lists/* ; \
    fi

COPY . .
RUN useradd -m app && mkdir -p /app/data /app/media /app/staticfiles /app/models \
    && chown -R app:app /app
USER app

EXPOSE 8010
ENTRYPOINT ["bash", "./entrypoint.sh"]