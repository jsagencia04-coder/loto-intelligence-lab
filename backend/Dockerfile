FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
# Pré-gera o universo de combinações (cache ~13 MB) na imagem
RUN python -c "from app.engine.probability import universe_masks; universe_masks(25, 15)"
# Distribuições teóricas exatas do Science Engine (enumeração completa) pré-calculadas na imagem
RUN python -c "from app.science.theory import warm; print(warm())"
RUN useradd -r -u 10001 app && chown -R app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"
CMD ["sh", "scripts/start.sh"]
