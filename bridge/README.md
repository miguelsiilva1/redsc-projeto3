# Ponte MQTT → Azure IoT Hub · Fase 4

Subscreve a telemetria urbana do emulador FIWARE no Mosquitto (VLAN 10, MQTTS com TLS mútuo) e
envia-a para o **Azure IoT Hub F1** (`francecentral`, porque a subscrição Azure for Students não permite spaincentral; device `nos-embebidos-porto-01`) em JSON
compacto. Quando a WAN falha, guarda tudo num **buffer SQLite persistente** (PVC) e reenvia em
lote quando a ligação volta. Daí segue para o **Azure Data Explorer** e o **Grafana Cloud**.

| Ficheiro | Conteúdo |
|---|---|
| [`bridge.py`](bridge.py) | a ponte (agregação, outbox SQLite, monitor da WAN, envio, `/healthz`) |
| [`requirements.txt`](requirements.txt) | `azure-iot-device==2.14.0`, `paho-mqtt==1.6.1` |
| [`kustomization.yaml`](kustomization.yaml) | `kubectl apply -k bridge/` — gera o ConfigMap com o código |
| [`k8s/`](k8s) | `pvc.yaml` (256 Mi `local-path`), `deployment.yaml` |
| [`adx/`](adx) | KQL: tabelas, mapeamento, update policy, consultas Grafana, verificação T4.2 |
| [`tests/test_buffer.py`](tests/test_buffer.py) | testes do buffer com stubs dos SDKs — `python3 bridge/tests/test_buffer.py` |
| [`Dockerfile`](Dockerfile) | alternativa opcional (imagem própria); o deploy normal não precisa |

## Arquitetura

```
 ct-sensor-fiware (VLAN 20)                       k3s-node (VLAN 10) · namespace redsc
 emulador FIWARE ──MQTTS/IPv6──►  Mosquitto :8883 (mTLS)
                                       │ fiware/# (retained, ~60 s/estação)
                                       ▼
                       ┌──────────── azure-bridge (pod) ─────────────┐
                       │ paho: TLS mútuo, CN azure-bridge            │
                       │   └► último valor por (tipo, estação, campo)│
                       │ a cada 300 s: snapshot (FIELDS, dedupe)     │
                       │   └► INSERT outbox (SQLite, PVC) ◄── 1.º    │
                       │ sender: mais antigo primeiro ──► apaga só   │
                       │   após confirmação do IoT Hub               │
                       │ monitor WAN: TCP <hub>:8883 a cada 10 s     │
                       │ :8080 /healthz /readyz                      │
                       └───────────────────┬─────────────────────────┘
                                           │ MQTT/TLS 8883 via OPNsense (WAN)
                                           ▼
             Azure IoT Hub F1 ──built-in endpoint──► ADX: TelemetryRaw ─update policy─► Telemetry
                                                                                          │
                                                                              Grafana Cloud ◄┘
```

## Decisões de desenho

**Quota F1.** O F1 permite 8000 mensagens/dia, contadas em blocos de 512 B, e faz throttling.
Reencaminhar cada publicação MQTT seria inviável:

| | Cálculo | Por dia |
|---|---|---|
| Ingénuo (1 publicação = 1 mensagem) | (5 meteo × 10 + 13 ar × 14 + 17 ruído × 6) = 334 tópicos/min × 1440 | **≈ 481 000** |
| Esta ponte, pior caso (todas as 35 estações mudam sempre) | 2 mensagens/snapshot (3842 B + 2353 B) = 8 + 5 = **13 chunks** × 288 snapshots | **3744 chunks** (47 % do F1) |
| Sem alterações nos dados (só refresh de 30 min) | 13 chunks × 48 | 624 chunks |
| Orçamento configurado (`DAILY_BUDGET`) | margem de 2000 para testes e `az iot` manuais | 6000 chunks |

Os 13 chunks por snapshot vêm do teste `test_split_respects_max_bytes_and_quota_math`, com 35
estações de nomes realistas. Um chunk = ⌈(corpo + propriedades) / 512⌉; as propriedades
(`content_type`, `content_encoding`, `message_id`, `schema`) estimam-se por excesso (~130 B). Por
isso `MAX_MSG_BYTES=3900`: uma mensagem cheia ocupa exatamente 8 chunks (4000 B já dariam 9).

**Agregação e deduplicação.** Em memória fica o último valor de cada `(tipo, estação, campo)`. Cada
snapshot inclui só os campos de `FIELDS` (temperatura e humidade meteo, `LAeq`, temperatura, PM2.5,
PM10 e NO₂ da qualidade do ar) e só as estações que:
- estão frescas, com `last_mqtt_update` há menos de `STALE_AFTER` (15 min). Usa-se o timestamp do
  emulador e não a hora de receção, porque os retained chegam todos de uma vez no arranque;
- mudaram desde o último envio (`dateObserved` ou valores) **ou** não são enviadas há mais de
  `REFRESH_INTERVAL` (30 min), para manter as séries do Grafana contínuas.

Se nada mudou, o snapshot é omitido e não gasta quota. Os snapshots ficam alinhados ao relógio
(:00, :05, …), o que dá bins limpos no ADX.

**Formato da mensagem** (chaves curtas, UTF-8 sem escapes, `content_type=application/json`,
`content_encoding=utf-8`, `message_id=<device>-<seq>`):

```json
{"ts":"2026-12-05T10:05:00Z","device":"nos-embebidos-porto-01","seq":1234,"part":[1,2],
 "readings":[{"k":"noise","s":"bolhao","n":"Bolhão","lat":41.14611,"lon":-8.60917,
              "obs":"2026-12-05T10:00:00Z","v":{"LAeq":69.6}}]}
```

Agrupar por estação (`v` com vários campos) evita repetir nome, coordenadas e `obs` em cada valor e
poupa cerca de 40 % face a uma leitura por campo. A tabela plana `Telemetry` é reconstruída no
ADX pela update policy ([`adx/03-update-policy.kql`](adx/03-update-policy.kql)).

**Store-and-forward (write-ahead).** O snapshot é gravado no SQLite (`outbox`, `synchronous=FULL`,
WAL) **antes** de qualquer envio. O sender envia do mais antigo para o mais recente e só apaga a
linha depois de o `send_message` confirmar. Uma queda da WAN ou um reinício do pod não perde dados.
A entrega é *at-least-once*: se um envio expira mas chegou ao Hub, é repetido. O `seq` permite
detetar perdas e duplicados no ADX.
- Monitor da WAN: TCP ao `HostName` da connection string, porta 8883, timeout 3 s, a cada 10 s.
  Qualquer exceção do SDK também marca a WAN como em baixo.
- O SDK é criado com `connection_retry=False` e cada operação corre com `SEND_TIMEOUT` (30 s).
  Com `link_down` os pacotes desaparecem sem RST e uma chamada síncrona podia bloquear sem fim.
- Reenvio em lote com 1 mensagem/s (`FLUSH_PACING`), para não bater no throttling do F1.
  Depois de uma falha há backoff exponencial de 5 a 60 s.
- Orçamento diário persistido (tabela `budget`, dia UTC, como a quota do Hub). Acima dele as
  mensagens **ficam adiadas** no buffer até às 00:00 UTC; não são descartadas.
- Limite de disco: `MAX_BUFFER_ROWS=20000` (≈ 35 dias no pior caso). Acima disso descartam-se as
  mais antigas, com log `ERROR`.

**Health.** `/healthz` (liveness) verifica o ciclo principal, as threads e o SQLite. `/readyz`
verifica só o SQLite. **Nenhum depende da WAN** nem do MQTT, porque a ponte está saudável enquanto
guarda no buffer, e o paho reconecta-se sozinho. Ambos devolvem JSON:
`{mqtt_connected, wan_up, buffer_len, sent_today_chunks, daily_budget, last_seq, last_snapshot, …}`.

**Deploy sem imagem própria.** O `python:3.12-slim` corre o `bridge.py` a partir de um ConfigMap
gerado pelo kustomize. O initContainer instala as dependências **no PVC**, em `/data/deps/<hash do
requirements>`, e só vai ao PyPI quando o `requirements.txt` muda. Assim o pod também arranca
durante um corte da WAN. Corre como UID 1000, com root filesystem só de leitura e sem capabilities.

> **paho-mqtt 1.6.1, não 2.x:** o `azure-iot-device` 2.14.0 declara `paho-mqtt>=1.6.1,<2.0.0`. Os
> dois não podem coexistir no mesmo ambiente com o paho 2.1.0. O `bridge.py` deteta a versão e usa
> `CallbackAPIVersion.VERSION2` se existir, por isso funciona com ambas.

## Configuração (variáveis de ambiente)

| Variável | Omissão | |
|---|---|---|
| `IOTHUB_CONNECTION_STRING` | — (Secret) | Primary Connection String do device |
| `MQTT_HOST` / `MQTT_PORT` | `mosquitto.redsc.svc.cluster.local` / `8883` | tem de constar do SAN do certificado do broker |
| `MQTT_CA` / `MQTT_CERT` / `MQTT_KEY` | `/certs/ca.crt` / `tls.crt` / `tls.key` | Secret `azure-bridge-certs` |
| `MQTT_TOPIC` | `fiware/#` | QoS 1 |
| `DB_PATH` | `/data/buffer.db` | PVC |
| `PUBLISH_INTERVAL` | `300` | segundos entre snapshots |
| `FIELDS` | `weather:temperature,weather:relativeHumidity,noise:LAeq,airquality:temperature,airquality:pm25,airquality:pm10,airquality:no2` | `tipo:campo,…` |
| `DAILY_BUDGET` | `6000` | chunks de 512 B por dia UTC |
| `MAX_MSG_BYTES` | `3900` | corpo máximo por mensagem |
| `CHECK_INTERVAL` / `CHECK_TIMEOUT` | `10` / `3` | monitor da WAN |
| `REFRESH_INTERVAL` / `STALE_AFTER` | `1800` / `900` | dedupe / frescura |
| `SEND_TIMEOUT` / `FLUSH_PACING` | `30` / `1.0` | envio / cadência do lote |
| `MAX_BUFFER_ROWS` | `20000` | limite do buffer |
| `LOG_LEVEL` | `INFO` | |

## Instalação (k3s-node)

Pré-requisitos no Azure: IoT Hub F1 `redsc-p3-hub-miguel` (francecentral; o Resource Group `rg-redsc-p3` está em spaincentral) e o device `nos-embebidos-porto-01`
(autenticação por chave simétrica). Copiar a *Primary Connection String* do device.

```bash
cd ~/redsc-p3/repo        # raiz do repositório (ajustar ao caminho real)

# 1) Certificado cliente da ponte (CN azure-bridge) — gerado por tls/gen-certs.sh
kubectl -n redsc create secret generic azure-bridge-certs \
  --from-file=ca.crt=$HOME/redsc-p3/pki/ca.crt \
  --from-file=tls.crt=$HOME/redsc-p3/pki/azure-bridge.crt \
  --from-file=tls.key=$HOME/redsc-p3/pki/azure-bridge.key

# 2) Connection string do device (read -s: não fica no histórico da shell nem no ecrã)
read -s -p "Primary Connection String: " CS; echo
kubectl -n redsc create secret generic azure-iothub --from-literal=connection-string="$CS"; unset CS

# 3) Deploy (ConfigMap gerado + PVC + Deployment)
kubectl apply -k bridge/
kubectl -n redsc rollout status deploy/azure-bridge --timeout=180s
kubectl -n redsc get pods,pvc -l app=azure-bridge -o wide
```

Para atualizar o código, editar `bridge.py` e repetir `kubectl apply -k bridge/`. O hash do
ConfigMap muda e o Deployment faz rollout sozinho.

## Verificação

```bash
# Logs: handshake TLS, WAN UP, snapshots e envios
kubectl -n redsc logs -f deploy/azure-bridge -c bridge

# Estado (a imagem slim não tem curl)
kubectl -n redsc exec deploy/azure-bridge -c bridge -- python -c \
  "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/healthz').read().decode())"

# Conteúdo do buffer
kubectl -n redsc exec deploy/azure-bridge -c bridge -- python -c \
  "import sqlite3; c=sqlite3.connect('/data/buffer.db'); print(c.execute('select count(*), min(seq), max(seq) from outbox').fetchone(), c.execute('select * from budget').fetchall())"
```

No PC, com a Azure CLI e a extensão `azure-iot`:

```bash
az iot hub monitor-events -n <hub> -d nos-embebidos-porto-01 --properties sys anno   # mensagens a chegar
az iot hub show-quota-metrics -n <hub>                                               # mensagens usadas hoje
```

Logs esperados em funcionamento normal:

```
… INFO  [MainThread] MQTT: a ligar a mosquitto.redsc.svc.cluster.local:8883 (TLS mútuo) e a subscrever fiware/#
… INFO  [wan] WAN UP — ligação ao IoT Hub <hub>.azure-devices.net:8883 disponível
… INFO  [paho]     MQTT: ligado (handshake TLS OK) — subscrito fiware/#
… INFO  [MainThread] Snapshot 2026-12-05T10:05:00Z: 35 estações em 2 mensagem(ns) seq=1..2 — buffer=2
… INFO  [sender] IoT Hub: ligado como nos-embebidos-porto-01
… INFO  [sender] Enviado seq=1 (8 chunks, 8/6000 hoje)
```

## ADX e Grafana Cloud

Correr pela ordem os scripts de [`adx/`](adx), no ADX Web UI, um comando de cada vez:
1. [`01-tabelas.kql`](adx/01-tabelas.kql) cria `TelemetryRaw` (mensagem bruta) e `Telemetry`
   (`ts, kind, station, name, field, value, observed, lat, lon`).
2. [`02-mapping.kql`](adx/02-mapping.kql) cria o mapeamento JSON `TelemetryRawMapping`.
3. [`03-update-policy.kql`](adx/03-update-policy.kql) cria a função `ExpandTelemetry()` (dois
   `mv-expand`) e a update policy transacional.
4. Criar a *data connection* IoT Hub → tabela `TelemetryRaw`, formato JSON, mapeamento
   `TelemetryRawMapping`, num consumer group dedicado.
5. [`04-grafana.kql`](adx/04-grafana.kql) tem as consultas dos painéis de temperatura, humidade,
   ruído (média energética), PM2.5 e último valor por estação.

## Teste T4.2 — corte da WAN durante 3 min

**Critério:** nenhum dado perdido no Azure depois de a WAN voltar. **Evidência:** logs da ponte com
o buffer e o reenvio, mais as consultas ADX.

Com `PUBLISH_INTERVAL=300`, um corte de 3 min pode não apanhar nenhum snapshot. Durante o teste,
usar snapshots de 1 min sem dedupe (≈ 13 chunks/min, aceitável por pouco tempo):

```bash
# k3s-node
kubectl -n redsc set env deploy/azure-bridge PUBLISH_INTERVAL=60 REFRESH_INTERVAL=60
kubectl -n redsc rollout status deploy/azure-bridge
kubectl -n redsc logs -f deploy/azure-bridge -c bridge | tee ~/T4.2-bridge.log
```

```bash
# Proxmox (host) — WAN da OPNsense é a net0 da VM 400
qm config 400 | grep ^net0
#   net0: virtio=BC:24:11:xx:xx:xx,bridge=vmbr0,firewall=0
# Copiar a linha TODA (incluindo o MAC, senão o Proxmox gera outro) e acrescentar link_down=1:
date -u; qm set 400 --net0 'virtio=BC:24:11:xx:xx:xx,bridge=vmbr0,firewall=0,link_down=1'
sleep 180
date -u; qm set 400 --net0 'virtio=BC:24:11:xx:xx:xx,bridge=vmbr0,firewall=0,link_down=0'
```

Sequência esperada nos logs:

```
… WARNING [wan]        WAN DOWN (TimeoutError: timed out) — a guardar no buffer (n=0)
… WARNING [MainThread] WAN DOWN — snapshot 2026-12-05T10:12:00Z seq=41..42 guardado no buffer (n=2)
… WARNING [MainThread] WAN DOWN — snapshot 2026-12-05T10:13:00Z seq=43..44 guardado no buffer (n=4)
… WARNING [MainThread] WAN DOWN — snapshot 2026-12-05T10:14:00Z seq=45..46 guardado no buffer (n=6)
… INFO    [wan]        WAN UP — a reenviar 6 mensagens em lote
… INFO    [sender]     Reenvio em lote: seq=41 enviado (8 chunks) — faltam 5
…
… INFO    [sender]     Lote concluído: 6 mensagens enviadas em 6 s — buffer vazio
```

Se o SDK tinha um envio em curso quando a WAN caiu, aparece também
`Envio seq=… falhou (TimeoutError …); nova tentativa em 5 s`, e a mensagem continua no buffer.

Verificação no ADX ([`adx/05-verificacao-T4.2.kql`](adx/05-verificacao-T4.2.kql), com `t0`/`t1` à
volta do teste):
1. `em_falta = 0`: o `seq` é contínuo.
2. A consulta de lacunas devolve vazio.
3. A contagem por bin de 5 min (por `ts`, hora do snapshot) não tem buracos no intervalo do corte.
   O `atraso_max` desses bins mostra minutos, o que prova que os dados chegaram pelo reenvio em
   lote e não em direto.

No fim, repor a configuração normal:

```bash
kubectl apply -k bridge/        # volta a PUBLISH_INTERVAL=300 / REFRESH_INTERVAL=1800
```

Guardar o log, os prints do ADX e o `qm set` em [`evidence/T4.2-store-and-forward`](../evidence/T4.2-store-and-forward).

## Testes locais

```bash
python3 bridge/tests/test_buffer.py
```

Os testes não precisam de `pip`, porque `paho` e `azure.iot.device` são substituídos por stubs.
Cobrem a agregação, a dedupe, a frescura, a divisão por `MAX_MSG_BYTES` e as contas da quota. No
store-and-forward cobrem o corte da WAN com reenvio ordenado sem perdas, o reinício do pod com o
`seq` a continuar, o timeout do SDK, o orçamento diário, o limite do buffer, as propriedades da
`Message` e o `/healthz`. Também verificam os callbacks do paho v1 e v2.
