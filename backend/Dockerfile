# syntax=docker/dockerfile:1

FROM python:3.12-slim

# Don't write .pyc files, and stream logs straight to the container output.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first so this layer is cached across builds.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of the project.
COPY . .

# Prepare static files (Django admin), then serve with gunicorn.
RUN python manage.py collectstatic --noinput

EXPOSE 8000

# Use $PORT when provided (Koyeb/Render set it), default to 8000 locally.
CMD ["sh", "-c", "gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8000}"]
