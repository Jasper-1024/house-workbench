FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir --disable-pip-version-check \
    Scrapy==2.13.4 \
    scrapy-redis==0.9.1

WORKDIR /workspace

COPY containers/shangdidaren_spider/collect_tj_fang_list.py /opt/collect_tj_fang_list.py

ENTRYPOINT ["python", "/opt/collect_tj_fang_list.py"]
