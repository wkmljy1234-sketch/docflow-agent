FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

RUN pip install --no-cache-dir torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt /app/requirements.txt
RUN grep -v '^torch==' requirements.txt | grep -v '^pytest' > /tmp/runtime-requirements.txt \
    && pip install --no-cache-dir -r /tmp/runtime-requirements.txt

COPY src /app/src
COPY scripts /app/scripts
COPY data /app/data

EXPOSE 8000
CMD ["sh", "-c", "python scripts/seed_db.py && uvicorn docflow_agent.api:app --host 0.0.0.0 --port 8000"]
