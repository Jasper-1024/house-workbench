FROM python:3.11-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN python -m pip install --no-cache-dir --disable-pip-version-check \
    Scrapy==2.13.4 \
    fake-useragent==2.2.0 \
    scrapy-redis==0.9.1 \
    selenium==3.0.0

WORKDIR /workspace

COPY containers/house_spider/validate_house_spider.py /opt/validate_house_spider.py
COPY containers/house_spider/collect_tj_fang_house_spider.py /opt/collect_tj_fang_house_spider.py

ENTRYPOINT ["python"]
CMD ["/opt/validate_house_spider.py"]
