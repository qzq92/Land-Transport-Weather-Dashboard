# Generate the LTA camera ID-to-location map at build time. Keep its PDF parser
# and temporary environment out of the API's production environment.
FROM python:3.12-slim-bookworm AS camera-mapping

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/mapping-venv

WORKDIR /mapping

COPY docker/scripts/requirements-camera-mapping.txt ./scripts/requirements-camera-mapping.txt
RUN uv venv /opt/mapping-venv \
    && uv pip install --python /opt/mapping-venv/bin/python \
        -r scripts/requirements-camera-mapping.txt

COPY backend/features/land_transport/road/update_camera_mapping.py ./backend/features/land_transport/road/update_camera_mapping.py
COPY data/lta_camera_id_mapping.json ./data/lta_camera_id_mapping.json
# Refresh the mapping from the official DataMall guide's camera appendix.
ADD https://datamall.lta.gov.sg/content/dam/datamall/datasets/LTA_DataMall_API_User_Guide.pdf /tmp/LTA_DataMall_API_User_Guide.pdf
RUN /opt/mapping-venv/bin/python backend/features/land_transport/road/update_camera_mapping.py \
    --pdf /tmp/LTA_DataMall_API_User_Guide.pdf \
    --output /mapping/data/lta_camera_id_mapping.json


# Build the locked production environment separately so build tools and caches
# are not copied into the final image.
FROM python:3.12-slim-bookworm AS builder

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /uvx /bin/

# Compile installed dependencies during sync; keep uv's target environment and
# cache-to-environment copy behavior explicit.
ENV PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /app

# Install dependencies before source code to preserve this layer across app edits.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project


# The runtime image contains only the app environment, source, and required data.
FROM python:3.12-slim-bookworm AS runtime

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Run the service as a fixed, unprivileged identity.
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app app

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app backend ./backend
# Keep only the generated map and static station inputs in the runtime image.
COPY --from=camera-mapping --chown=app:app /mapping/data/lta_camera_id_mapping.json ./data/lta_camera_id_mapping.json
COPY --chown=app:app data/speed_camera.json ./data/speed_camera.json
COPY --chown=app:app data/MRTLRTStations.json ./data/MRTLRTStations.json

USER app

EXPOSE 8000

# Probe the configured API prefix; the start period allows application startup.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; prefix=os.getenv('BACKEND_API_PREFIX', '/api/v1'); urllib.request.urlopen(f'http://127.0.0.1:8000{prefix}/health/ready', timeout=3)"]

# Use behind trusted proxies only: '*' trusts forwarded headers from every peer.
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
