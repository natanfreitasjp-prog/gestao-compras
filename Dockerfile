# Imagem de PRODUÇÃO: front-end compilado + API Django num só contêiner.
# A mesma imagem roda a API (padrão), o worker e o beat do Celery e as migrações,
# mudando só o comando. Veja DEPLOY.md.
#
#   docker build -t gestao-compras .

# 1) Front-end
FROM node:22-alpine AS front
WORKDIR /front
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# 2) API
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080
WORKDIR /app

# Bibliotecas do WeasyPrint (relatórios em PDF)
RUN apt-get update && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./
COPY --from=front /front/dist ./frontend_dist
# Arquivos estáticos do admin/DRF; a chave aqui é só para o comando rodar no build.
RUN DJANGO_SECRET_KEY=somente-para-o-build python manage.py collectstatic --noinput

RUN useradd --create-home app && chown -R app /app
USER app

EXPOSE 8080
CMD ["sh", "-c", "exec gunicorn config.wsgi:application --bind 0.0.0.0:${PORT} --workers ${GUNICORN_WORKERS:-3} --timeout 120 --access-logfile -"]
