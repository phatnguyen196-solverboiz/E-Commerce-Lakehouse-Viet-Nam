FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml crawlkit.yaml README.md LICENSE ./
COPY adapters ./adapters
COPY dbt_tiki ./dbt_tiki
COPY tiki_lakehouse ./tiki_lakehouse
RUN pip install --no-cache-dir .

VOLUME ["/app/data"]
ENTRYPOINT ["tiki-lh"]
CMD ["--help"]
