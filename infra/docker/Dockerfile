# One image recipe for every Django service.
# Build from the repository root:  docker build -f infra/docker/Dockerfile --build-arg SERVICE=s2-parts .
FROM python:3.12-slim

ARG SERVICE
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# The seed commands read ../../contract/seed, so the layout inside the image mirrors the repository.
WORKDIR /srv/services/${SERVICE}

COPY services/${SERVICE}/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn==23.0.0

COPY services/${SERVICE}/ .
COPY contract/seed /srv/contract/seed
COPY infra/docker/entrypoint.py /entrypoint.py

ENTRYPOINT ["python", "/entrypoint.py"]
