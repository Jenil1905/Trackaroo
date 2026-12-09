FROM python:3.12-slim
WORKDIR /app
COPY agent/requirements.txt agent/requirements.txt
RUN pip install --no-cache-dir -r agent/requirements.txt
COPY schema/ schema/
COPY agent/*.py agent/
COPY agent/cockpit/ agent/cockpit/
COPY agent/landing/ agent/landing/
COPY ai-logs/06-live-predictions.jsonl ai-logs/
COPY dev/labelled/threads/ dev/labelled/threads/
COPY mock-tools/data/customers.json mock-tools/data/
EXPOSE 8000
CMD ["uvicorn", "agent.api:app", "--host", "0.0.0.0", "--port", "8000"]
