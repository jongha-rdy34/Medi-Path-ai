# ER producer (T60, @ley-21). Build context: pipeline/
#   docker compose --env-file .env -f infra/docker-compose.yml --profile core --profile pipeline up --build er-producer
FROM python:3.12-slim
WORKDIR /app
COPY kafka/requirements.txt kafka/requirements.txt
RUN pip install --no-cache-dir -r kafka/requirements.txt
COPY kafka/__init__.py kafka/er_producer.py kafka/
USER nobody
CMD ["python", "-m", "kafka.er_producer"]
