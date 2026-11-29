# 저장소 맨 위 폴더에서:  docker build -f backend/Dockerfile -t pm25-api .
FROM python:3.12-slim
WORKDIR /app
COPY requirements-job.txt ./
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY forecaster forecaster
COPY artifacts artifacts
COPY backend backend
CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
