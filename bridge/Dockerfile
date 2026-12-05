# Alternativa à instalação no initContainer (ver README): imagem própria num registo.
#   docker build -t <registo>/azure-bridge:1 bridge/
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY bridge.py .

# Utilizador sem privilégios; /data é o volume do buffer SQLite
RUN useradd --uid 1000 --create-home bridge && mkdir -p /data && chown bridge:bridge /data
USER 1000
VOLUME ["/data"]
EXPOSE 8080

ENTRYPOINT ["python", "-u", "/app/bridge.py"]
