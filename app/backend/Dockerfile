FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv/app

COPY app/backend /srv/app/app/backend

RUN python -m pip install --upgrade pip setuptools wheel \
    && pip install -e /srv/app/app/backend

WORKDIR /srv/app/app/backend

EXPOSE 8010

CMD ["house-workbench-backend", "serve", "--host", "0.0.0.0", "--port", "8010"]
