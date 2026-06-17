# Face Recognition Attendance System — container image
FROM python:3.12-slim

# System libraries required by OpenCV (libGL + glib) at runtime.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=5000 \
    FLASK_DEBUG=0 \
    # Keep the database on a mountable volume so data survives container restarts.
    DB_PATH=/app/data/attendance.db

WORKDIR /app

# Install Python dependencies first (better layer caching).
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application code, templates, static assets and trained model.
COPY . .

# Folder for the SQLite database (mount a volume here to persist it).
RUN mkdir -p /app/data

EXPOSE 5000

# Simple, dependency-free start. The app initialises the DB and seeds the
# default admin/student accounts on boot.
CMD ["python", "main.py"]
