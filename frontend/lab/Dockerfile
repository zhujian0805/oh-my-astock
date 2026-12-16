FROM public.ecr.aws/docker/library/python:3.13-slim-bookworm

WORKDIR /app
COPY azure_api.py market.py rotation.py ./
USER 65534:65534
EXPOSE 8080
CMD ["python", "-B", "azure_api.py"]
