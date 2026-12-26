FROM python:3.11-slim

WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# app وsql معًا: مشغّل المخطط يقرأ sql/ بمسار نسبي إلى app/، فلا يفترق المخططان.
COPY backend/app ./app
COPY backend/sql ./sql
# خط الإنتاج نفسه: العامل يستدعيه، ولا نسخة ثانية منه في الصورة.
COPY pipeline ./pipeline
ENV PYTHONPATH=/app/pipeline

EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
