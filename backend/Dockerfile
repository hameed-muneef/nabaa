FROM python:3.12-slim

WORKDIR /srv/nabaa
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend backend
COPY pipeline pipeline

ENV PYTHONPATH=/srv/nabaa/pipeline:/srv/nabaa/backend
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "backend"]
