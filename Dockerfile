# Dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install dependencies first for Docker layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=120 --retries=10 -r requirements.txt

# Copy the application code
COPY ./app ./app
# COPY .env .env configured in docker-compose.yml

# Expose the API port
EXPOSE 8000

# We use a script or command to run both Uvicorn and the Worker in production,
# or deploy them as two separate containers (API and Worker). 
# For App Runner (which expects a web server), we start the API:
CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]