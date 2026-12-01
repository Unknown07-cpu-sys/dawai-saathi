# Dawai Saathi - one container, one command:  docker compose up --build
# Open http://localhost:3000 afterwards. No secret key and no .env file are needed.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install the libraries first, so Docker can reuse this step when only our own code changes
COPY requirements.txt .
RUN pip install -r requirements.txt

# Our own code
COPY app ./app
COPY tests ./tests
COPY pytest.ini README.md Dockerfile docker-compose.yml .env.example ./

# The SQLite database lives here (docker-compose.yml keeps it in a named volume)
RUN mkdir -p /app/data

# Adds the fictional demo elder on first start, so the voice phone works immediately
ENV SEED_DEMO_DATA=1
EXPOSE 3000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3000"]
