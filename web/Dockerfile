FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PPA_CLOUD=1 PORT=8080 TZ=Asia/Seoul
COPY requirements.txt requirements-cloud.txt ./
RUN python -m pip install --no-cache-dir -r requirements-cloud.txt
COPY backend/ ./backend/
COPY server.py ./
USER 10001:10001
CMD ["sh", "-c", "exec python -m uvicorn server:app --host 0.0.0.0 --port \"$PORT\" --no-access-log --no-proxy-headers"]
