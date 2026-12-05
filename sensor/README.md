# sensor/ — Emulador FIWARE na VLAN 20 (Fase 3)

Publica dados reais do **FIWARE da Porto Digital** (meteorologia, qualidade do ar, ruído) no Mosquitto do K3s,
**só por IPv6 ULA e com mTLS**.

| | |
|---|---|
| Onde corre | LXC 402 `ct-sensor-fiware` (Ubuntu 22.04, unprivileged, `nesting=1,keyctl=1`) |
| Rede | VLAN 20 IoT — `10.20.20.51/24`, `fd00:20::51/64` |
| Destino | `[fd00:10::50]:8883` (Service LoadBalancer do Mosquitto, VLAN 10) |
| Origem do código | [jcboliveira/mqtt-fiware-grafana](https://github.com/jcboliveira/mqtt-fiware-grafana) → `fiware-mqtt/` (solução 1: um só container) |

## O que foi alterado em relação ao original

O script original liga a `127.0.0.1:1883` sem TLS (constantes no código). Alterações mínimas (`alteracoes.diff`):

1. `MQTT_HOST` / `MQTT_PORT` passam a vir de **variáveis de ambiente** (o guião pede isto).
2. Se `MQTT_CA` estiver definido, o cliente faz **TLS com verificação do broker** (`CERT_REQUIRED`) e envia o
   **certificado de cliente** `fiware-sensor` — o broker tem `require_certificate true`.
3. `mqtt.Client(mqtt.CallbackAPIVersion.VERSION1)` explícito (compatível com paho-mqtt 2.x).
4. Versões fixadas em `requirements.txt` e `python -u` para os logs aparecerem logo.

Sem variáveis definidas, o comportamento é igual ao original.

## Porque `network_mode: host`

O Docker por omissão põe o container numa bridge **só IPv4** com NAT. Com `host`, o container usa diretamente a
interface do LXC, que tem o endereço `fd00:20::51` — assim a origem dos pacotes é o IPv6 ULA real da VLAN 20
(é isso que o T3.1 tem de mostrar no tcpdump).

## Como instalar (no LXC 402)

```bash
# 1. Docker (repositório oficial)
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# 2. Certificados (vêm do k3s-node, ~/redsc-p3/pki) — NÃO estão no Git
#    no host Proxmox, via qemu-guest-agent + pct push:
#    ca.crt, fiware-sensor.crt, fiware-sensor.key  ->  /opt/fiware-mqtt/certs/

# 3. Código
cp -r fiware-mqtt/* /opt/fiware-mqtt/
cd /opt/fiware-mqtt && docker compose up -d --build
docker logs -f fiware-mqtt
```

## Verificar

```bash
# no k3s-node: ver as mensagens a chegar ao broker
kubectl -n redsc exec deploy/mosquitto -- mosquitto_sub -h 127.0.0.1 -p 1883 -t 'fiware/#' -v -C 10

# no LXC: T3.1 — só IPv6 ULA no fio
tcpdump -ni eth0 host fd00:10::50
```
