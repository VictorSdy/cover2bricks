# ─── Cover2Bricks — Multi-stage Dockerfile ─────────────────────────────
# Stage 1: Build the Vue.js frontend
FROM node:22-alpine AS frontend-builder

WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --silent

COPY frontend/ .
RUN npx vite build --logLevel warn

# Stage 2: Python backend + static frontend
FROM python:3.12-slim-bookworm

WORKDIR /app

# Python deps (numpy/scikit-image bundle their OpenMP runtime via pip)
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Backend code
COPY backend/ ./backend/

# Built frontend from stage 1
COPY --from=frontend-builder /app/frontend/dist/ ./frontend/dist/

EXPOSE 8000

WORKDIR /app/backend
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]