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
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2 --timeout 60"]
