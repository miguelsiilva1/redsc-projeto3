FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY fiware-mqtt.py .

# -u: logs sem buffer (aparecem logo no docker logs)
ENTRYPOINT ["python", "-u", "fiware-mqtt.py"]
