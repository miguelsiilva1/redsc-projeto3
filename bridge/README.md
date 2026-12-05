# Ponte MQTT → Azure IoT Hub · Fase 4

Subscreve o Mosquitto e envia para o IoT Hub (F1, `spaincentral`), com buffer SQLite (store-and-forward)
quando a WAN falha. A connection string fica num `.env` fora do git (`.env.example` como modelo).
