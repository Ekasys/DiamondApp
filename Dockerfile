FROM python:3.12-slim

WORKDIR /app

# Install system deps needed by psycopg2-binary and lightgbm
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc && \
    rm -rf /var/lib/apt/lists/*

# Copy full project and install (needed for pyproject.toml-based install)
COPY . .
RUN pip install --no-cache-dir .

ENV PYTHONPATH=/app

EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
