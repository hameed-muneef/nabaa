# صورة واحدة للخدمة والعامل: نفس الكود، وأمر تشغيل مختلف.
# التطبيق يُبنى هنا لا على جهاز أحد: الـweb يخدم dist من نفس الأصل، فلا CORS
# بين التطبيق والـAPI ولا نطاق ثانٍ يُضبط.

# --- مرحلة بناء الواجهة ---
FROM node:22-slim AS web
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html vite.config.ts tsconfig.json ./
COPY src ./src
COPY public ./public
COPY scripts ./scripts
RUN npm run build

# --- مرحلة التشغيل ---
FROM python:3.11-slim
WORKDIR /app
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/sql ./sql
COPY pipeline ./pipeline
# خط الإنتاج نفسه: العامل يستدعيه، ولا نسخة ثانية منه في الصورة.
ENV PYTHONPATH=/app/pipeline
# الواجهة المبنية تُخدم من نفس الخدمة على /
COPY --from=web /web/dist ./dist
ENV NABAA_STATIC_DIR=/app/dist

EXPOSE 8000
# PORT يضبطه Render؛ والافتراضي 8000 للتشغيل المحلي.
CMD ["sh", "-c", "python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
