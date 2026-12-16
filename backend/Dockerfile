FROM python:3.12.16-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

EXPOSE 8000
# Apply migrations before serving (single-instance compose deployment).
# --timeout 60: one message can wait for extraction (up to 25 s) and then the follow-up questions or
# the explanation (up to 16 s with the fallback model); gunicorn's default 30 s would cut it off.
# docs.gunicorn.org/en/stable/settings.html#timeout
# gthread 3 workers x 4 threads (2026-12-16, before the SSAFY-wide release): a message mostly waits
# on the LLM, so 2 sync workers served only 2 people at once. Measured locally with a 3 s LLM:
# 8 simultaneous messages finished in 12.0 s before, 3.1 s after; memory 145 -> 205 MiB (limit 512).
# docs.gunicorn.org/en/stable/settings.html#threads , #worker-class
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers 3 --threads 4 --timeout 60"]
