FROM public.ecr.aws/docker/library/python:3.13-slim-bookworm AS base

WORKDIR /app
COPY market.py rotation.py snapshots.py ./

FROM base AS collector
RUN pip install --no-cache-dir --only-binary=:all: duckdb==1.5.2
COPY refresh_market.py universe.py ./
USER 65534:65534
CMD ["python", "-B", "refresh_market.py"]

FROM base AS api
COPY azure_api.py ./
USER 65534:65534
EXPOSE 8080
CMD ["python", "-B", "azure_api.py"]
