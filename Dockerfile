FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    WEB_GENIE_PRODUCTION=1 \
    PORT=8000

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py accounts.py history.py website.py ./
COPY demo/ demo/
COPY static/ static/
COPY templates/ templates/

USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD python -c "import os; from http.client import HTTPConnection; probe = HTTPConnection('127.0.0.1', int(os.environ['PORT']), timeout=3); probe.request('GET', '/healthz'); raise SystemExit(probe.getresponse().status != 200)"

CMD ["gunicorn", "--workers=2", "--threads=2", "--timeout=210", "--access-logfile=-", "app:create_app()"]
