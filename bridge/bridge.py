#!/usr/bin/env python3
"""
Ponte MQTT (Mosquitto, VLAN 10) -> Azure IoT Hub (F1) com store-and-forward.

Fluxo:
  1. Subscreve fiware/# no Mosquitto por MQTTS (TLS mútuo, CN azure-bridge) e guarda em
     memória o último valor de cada (tipo, estação, campo).
  2. A cada PUBLISH_INTERVAL constrói um snapshot só com os campos de FIELDS, das estações
     frescas e que mudaram (ou que não são enviadas há REFRESH_INTERVAL).
  3. O snapshot é escrito PRIMEIRO no SQLite (outbox, write-ahead) e só depois enviado.
     A linha só é apagada depois de o IoT Hub confirmar o envio -> sem perdas em quedas
     da WAN nem em reinícios do pod (o SQLite está num PVC).
  4. Um monitor testa a WAN (TCP ao <HostName>:8883 do IoT Hub). Quando volta, o backlog
     é reenviado em lote, do mais antigo para o mais recente, com cadência limitada (F1).
  5. Orçamento diário em chunks de 512 B (contador persistido); acima do limite, adia.

Garantia: entrega at-least-once. Cada mensagem leva um `seq` monotónico (persistido) e
message_id = <device>-<seq>, o que permite detetar falhas e duplicados no ADX.
"""

import json
import logging
import math
import os
import re
import signal
import socket
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import paho.mqtt.client as mqtt
from azure.iot.device import IoTHubDeviceClient, Message

log = logging.getLogger("bridge")

CHUNK_BYTES = 512  # unidade de faturação do IoT Hub F1
SCHEMA = "redsc.v1"
DEFAULT_FIELDS = (
    "weather:temperature,weather:relativeHumidity,noise:LAeq,"
    "airquality:temperature,airquality:pm25,airquality:pm10,airquality:no2"
)
# Campos de metadados que guardamos sempre (para além dos de FIELDS)
META_FIELDS = {"local", "latitude", "longitude", "dateObserved", "last_mqtt_update"}


# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
def _env(name, default=None, cast=str):
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return cast(raw.strip())


def parse_connection_string(cs):
    """'HostName=x;DeviceId=y;SharedAccessKey=z' -> dict (sem validar a chave)."""
    parts = {}
    for item in cs.split(";"):
        if "=" in item:
            k, v = item.split("=", 1)  # a chave SAS termina em '=' — só cortar no primeiro
            parts[k.strip()] = v.strip()
    return parts


def parse_fields(spec):
    """'weather:temperature,noise:LAeq' -> {'weather': ['temperature'], 'noise': ['LAeq']}"""
    out = {}
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        if ":" not in item:
            raise ValueError(f"FIELDS: entrada inválida '{item}' (formato tipo:campo)")
        kind, field = item.split(":", 1)
        out.setdefault(kind.strip(), [])
        if field.strip() not in out[kind.strip()]:
            out[kind.strip()].append(field.strip())
    return out


class Config:
    def __init__(self):
        self.mqtt_host = _env("MQTT_HOST", "mosquitto.redsc.svc.cluster.local")
        self.mqtt_port = _env("MQTT_PORT", 8883, int)
        self.mqtt_ca = _env("MQTT_CA", "/certs/ca.crt")
        self.mqtt_cert = _env("MQTT_CERT", "/certs/tls.crt")
        self.mqtt_key = _env("MQTT_KEY", "/certs/tls.key")
        self.mqtt_topic = _env("MQTT_TOPIC", "fiware/#")
        self.mqtt_client_id = _env("MQTT_CLIENT_ID", "azure-bridge")

        self.conn_str = _env("IOTHUB_CONNECTION_STRING", "")
        cs = parse_connection_string(self.conn_str)
        self.iothub_host = cs.get("HostName", "")
        self.device_id = _env("DEVICE_ID", cs.get("DeviceId", "nos-embebidos-porto-01"))

        self.db_path = _env("DB_PATH", "/data/buffer.db")
        self.publish_interval = _env("PUBLISH_INTERVAL", 300, int)
        self.fields = parse_fields(_env("FIELDS", DEFAULT_FIELDS))
        self.daily_budget = _env("DAILY_BUDGET", 6000, int)
        self.max_msg_bytes = _env("MAX_MSG_BYTES", 3900, int)  # 3900 + propriedades < 8 x 512
        self.check_interval = _env("CHECK_INTERVAL", 10, int)
        self.check_timeout = _env("CHECK_TIMEOUT", 3.0, float)
        self.check_port = _env("CHECK_PORT", 8883, int)
        self.send_timeout = _env("SEND_TIMEOUT", 30.0, float)
        self.flush_pacing = _env("FLUSH_PACING", 1.0, float)
        self.refresh_interval = _env("REFRESH_INTERVAL", 1800, int)
        self.stale_after = _env("STALE_AFTER", 900, int)
        self.max_buffer_rows = _env("MAX_BUFFER_ROWS", 20000, int)
        self.health_port = _env("HEALTH_PORT", 8080, int)
        self.log_level = _env("LOG_LEVEL", "INFO").upper()

    def validate(self):
        errors = []
        if not self.conn_str:
            errors.append("IOTHUB_CONNECTION_STRING não definida")
        elif not self.iothub_host:
            errors.append("IOTHUB_CONNECTION_STRING sem HostName=")
        for p in (self.mqtt_ca, self.mqtt_cert, self.mqtt_key):
            if not os.path.isfile(p):
                errors.append(f"ficheiro TLS em falta: {p}")
        if self.publish_interval < 10:
            errors.append("PUBLISH_INTERVAL demasiado baixo (< 10 s)")
        if self.max_msg_bytes < 1024:
            errors.append("MAX_MSG_BYTES demasiado baixo (< 1024)")
        return errors


# ---------------------------------------------------------------------------
# Utilitários
# ---------------------------------------------------------------------------
def utcnow():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(s):
    """ISO 8601 com ou sem 'Z' / fração -> datetime UTC (None se inválido)."""
    if not s:
        return None
    try:
        s = s.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def to_number(s):
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    if math.isnan(v) or math.isinf(v):
        return None
    return v


def dumps(obj):
    """JSON compacto; ensure_ascii=False porque UTF-8 'Bolhão' gasta menos bytes que \\u00e3."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def message_id(device_id, seq):
    return f"{device_id}-{seq}"


def estimate_chunks(payload_bytes, msg_id):
    """Chunks de 512 B que o IoT Hub vai contar: corpo + propriedades (estimativa por excesso)."""
    props = (
        len("application/json") + len("utf-8") + len(msg_id)
        + len("schema") + len(SCHEMA) + 64  # margem para nomes de propriedades de sistema
    )
    return max(1, math.ceil((payload_bytes + props) / CHUNK_BYTES))


def call_with_timeout(fn, timeout, *args, **kwargs):
    """Corre fn numa thread daemon; TimeoutError se não terminar a tempo.

    O SDK síncrono pode bloquear muito tempo quando a WAN cai sem RST (link_down): os
    pacotes simplesmente desaparecem. Uma thread presa é abandonada (daemon)."""
    box = {}

    def runner():
        try:
            box["result"] = fn(*args, **kwargs)
        except BaseException as e:  # noqa: BLE001 — propagado abaixo
            box["error"] = e

    t = threading.Thread(target=runner, name=f"call-{getattr(fn, '__name__', 'fn')}", daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise TimeoutError(f"{getattr(fn, '__name__', 'operação')} excedeu {timeout:.0f} s")
    if "error" in box:
        raise box["error"]
    return box.get("result")


# ---------------------------------------------------------------------------
# Buffer persistente (SQLite)
# ---------------------------------------------------------------------------
class Store:
    """Outbox write-ahead + contadores persistentes (seq, orçamento diário)."""

    def __init__(self, path):
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        self.path = path
        self.lock = threading.RLock()
        # Uma ligação partilhada entre threads, serializada pelo lock
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")  # o commit só retorna depois do fsync
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS outbox (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at  TEXT    NOT NULL,
                seq         INTEGER NOT NULL,
                payload     TEXT    NOT NULL,
                chunks      INTEGER NOT NULL,
                attempts    INTEGER NOT NULL DEFAULT 0,
                last_error  TEXT
            );
            CREATE TABLE IF NOT EXISTS meta (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS budget (
                day     TEXT PRIMARY KEY,   -- AAAA-MM-DD em UTC (a quota do IoT Hub reinicia às 00:00 UTC)
                chunks  INTEGER NOT NULL
            );
            """
        )

    # -- transações ---------------------------------------------------------
    def _tx(self):
        store = self

        class _Tx:
            def __enter__(self_inner):
                store.lock.acquire()
                store.db.execute("BEGIN IMMEDIATE")
                return store.db

            def __exit__(self_inner, exc_type, exc, tb):
                try:
                    store.db.execute("ROLLBACK" if exc_type else "COMMIT")
                finally:
                    store.lock.release()
                return False

        return _Tx()

    # -- outbox -------------------------------------------------------------
    def enqueue_many(self, build_payloads, created_at):
        """Reserva seqs e insere todas as partes de um snapshot numa só transação.

        build_payloads(first_seq) -> lista de (payload_str, chunks). Devolve os seqs."""
        with self._tx() as db:
            row = db.execute("SELECT value FROM meta WHERE key='seq'").fetchone()
            last = int(row[0]) if row else 0
            items = build_payloads(last + 1)
            seqs = []
            for i, (payload, chunks) in enumerate(items):
                seq = last + 1 + i
                db.execute(
                    "INSERT INTO outbox(created_at, seq, payload, chunks) VALUES (?,?,?,?)",
                    (created_at, seq, payload, chunks),
                )
                seqs.append(seq)
            if seqs:
                db.execute(
                    "INSERT INTO meta(key,value) VALUES('seq',?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (str(seqs[-1]),),
                )
            return seqs

    def oldest(self):
        with self.lock:
            r = self.db.execute(
                "SELECT id, seq, payload, chunks, attempts FROM outbox ORDER BY id LIMIT 1"
            ).fetchone()
        if not r:
            return None
        return {"id": r[0], "seq": r[1], "payload": r[2], "chunks": r[3], "attempts": r[4]}

    def delete(self, row_id):
        with self._tx() as db:
            db.execute("DELETE FROM outbox WHERE id=?", (row_id,))

    def mark_failed(self, row_id, error):
        with self._tx() as db:
            db.execute(
                "UPDATE outbox SET attempts=attempts+1, last_error=? WHERE id=?",
                (str(error)[:500], row_id),
            )

    def count(self):
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]

    def trim(self, max_rows):
        """Proteção do disco em quedas muito longas: descarta os mais antigos acima do limite."""
        with self._tx() as db:
            n = db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
            excess = n - max_rows
            if excess > 0:
                db.execute(
                    "DELETE FROM outbox WHERE id IN (SELECT id FROM outbox ORDER BY id LIMIT ?)",
                    (excess,),
                )
                return excess
        return 0

    def last_seq(self):
        with self.lock:
            row = self.db.execute("SELECT value FROM meta WHERE key='seq'").fetchone()
        return int(row[0]) if row else 0

    # -- orçamento diário ---------------------------------------------------
    def budget_used(self, day):
        with self.lock:
            row = self.db.execute("SELECT chunks FROM budget WHERE day=?", (day,)).fetchone()
        return row[0] if row else 0

    def ack(self, row_id, day, chunks):
        """Envio confirmado: apaga a linha e soma ao orçamento, atomicamente."""
        with self._tx() as db:
            db.execute("DELETE FROM outbox WHERE id=?", (row_id,))
            db.execute(
                "INSERT INTO budget(day,chunks) VALUES(?,?) "
                "ON CONFLICT(day) DO UPDATE SET chunks=chunks+excluded.chunks",
                (day, chunks),
            )
            # Só interessa o dia corrente; limpar histórico antigo
            db.execute("DELETE FROM budget WHERE day < ?", (
                (datetime.strptime(day, "%Y-%m-%d") - timedelta(days=7)).strftime("%Y-%m-%d"),
            ))

    def close(self):
        with self.lock:
            try:
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                self.db.close()


# ---------------------------------------------------------------------------
# Agregação dos tópicos fiware/<tipo>/<estação>/<campo>
# ---------------------------------------------------------------------------
class Aggregator:
    def __init__(self, fields, stale_after, refresh_interval, clock=time.time):
        self.fields = fields              # {tipo: [campos]}
        self.stale_after = stale_after
        self.refresh_interval = refresh_interval
        self.clock = clock
        self.lock = threading.Lock()
        self.stations = {}                # (tipo, estação) -> {"f": {campo: str}, "rx": epoch}
        self.last_sent = {}               # (tipo, estação) -> (fingerprint, epoch)
        self.rx_count = 0

    def on_message(self, topic, payload):
        parts = topic.split("/")
        if len(parts) < 4 or parts[0] != "fiware":
            return False
        kind, field = parts[1], parts[-1]
        station = "/".join(parts[2:-1])
        if kind not in self.fields:                       # ex.: fiware/location/... é ignorado
            return False
        if field not in self.fields[kind] and field not in META_FIELDS:
            return False
        with self.lock:
            st = self.stations.setdefault((kind, station), {"f": {}, "rx": 0.0})
            if payload == "":                              # retained apagado
                st["f"].pop(field, None)
            else:
                st["f"][field] = payload
            st["rx"] = self.clock()
            self.rx_count += 1
        return True

    def _fresh(self, st, now):
        """Estação fresca = last_mqtt_update (ou a receção) há menos de STALE_AFTER.

        Usa o timestamp do emulador porque os retained chegam todos 'agora' no arranque."""
        upd = parse_iso(st["f"].get("last_mqtt_update"))
        ref = upd.timestamp() if upd else st["rx"]
        return (now - ref) <= self.stale_after

    def collect(self):
        """Registos a enviar + fingerprints pendentes (só se confirmam após o INSERT)."""
        now = self.clock()
        records, pending = [], {}
        with self.lock:
            items = sorted(self.stations.items())
        for (kind, station), st in items:
            f = dict(st["f"])
            if not self._fresh(st, now):
                continue
            values = {}
            for name in self.fields[kind]:
                v = to_number(f.get(name))
                if v is not None:
                    values[name] = round(v, 2)
            if not values:
                continue
            obs = f.get("dateObserved")
            fp = (obs, tuple(sorted(values.items())))
            prev = self.last_sent.get((kind, station))
            if prev and prev[0] == fp and (now - prev[1]) < self.refresh_interval:
                continue                                   # igual ao último envio: poupa quota
            rec = {"k": kind, "s": station}
            if f.get("local"):
                rec["n"] = f["local"]
            lat, lon = to_number(f.get("latitude")), to_number(f.get("longitude"))
            if lat is not None and lon is not None:
                rec["lat"], rec["lon"] = round(lat, 5), round(lon, 5)
            dt = parse_iso(obs)
            if dt:
                rec["obs"] = iso(dt)
            rec["v"] = values
            records.append(rec)
            pending[(kind, station)] = (fp, now)
        return records, pending

    def commit(self, pending):
        self.last_sent.update(pending)

    def station_count(self):
        with self.lock:
            return len(self.stations)


def split_records(records, envelope, max_bytes):
    """Divide os registos em partes cujo JSON (com envelope) não excede max_bytes.

    O envelope é medido com seq/parte no pior caso para a conta nunca falhar."""
    probe = dict(envelope, seq=10**12, part=[99, 99], readings=[])
    base = len(dumps(probe).encode("utf-8"))
    parts, cur, cur_size = [], [], base
    for rec in records:
        size = len(dumps(rec).encode("utf-8")) + (1 if cur else 0)  # vírgula
        if cur and cur_size + size > max_bytes:
            parts.append(cur)
            cur, cur_size = [], base
            size -= 1
        if base + size > max_bytes:
            log.warning("Registo %s/%s com %d B excede MAX_MSG_BYTES; vai sozinho",
                        rec.get("k"), rec.get("s"), size)
        cur.append(rec)
        cur_size += size
    if cur:
        parts.append(cur)
    return parts


# ---------------------------------------------------------------------------
# Monitor da WAN
# ---------------------------------------------------------------------------
class WanMonitor:
    def __init__(self, host, port, timeout, store):
        self.host, self.port, self.timeout = host, port, timeout
        self.store = store
        self.up = None          # None = ainda desconhecido
        self.since = time.time()
        self.lock = threading.Lock()
        self.changed = threading.Event()

    def probe(self):
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout):
                return True, None
        except OSError as e:
            return False, f"{type(e).__name__}: {e}"

    def set_state(self, up, reason=""):
        with self.lock:
            if self.up == up:
                return
            prev, self.up, self.since = self.up, up, time.time()
        n = self.store.count()
        if up:
            if n:
                log.info("WAN UP — a reenviar %d mensagens em lote", n)
            else:
                log.info("WAN UP — ligação ao IoT Hub %s:%d disponível", self.host, self.port)
        else:
            log.warning("WAN DOWN (%s) — a guardar no buffer (n=%d)", reason or "sem resposta", n)
        self.changed.set()

    def report_failure(self, reason):
        self.set_state(False, reason)

    def run(self, stop, interval):
        while not stop.is_set():
            ok, err = self.probe()
            self.set_state(ok, err or "")
            stop.wait(interval)


# ---------------------------------------------------------------------------
# Envio para o IoT Hub
# ---------------------------------------------------------------------------
def default_client_factory(cfg):
    # connection_retry=False: preferimos falhar depressa e tratar a falha aqui (o buffer é
    # nosso); com retry ativo o send_message pode bloquear indefinidamente sem WAN.
    return IoTHubDeviceClient.create_from_connection_string(
        cfg.conn_str, connection_retry=False, keep_alive=60
    )


def build_message(payload, seq, device_id):
    msg = Message(payload)
    msg.content_type = "application/json"    # necessário para o ADX ler o corpo como JSON
    msg.content_encoding = "utf-8"
    msg.message_id = message_id(device_id, seq)
    msg.custom_properties["schema"] = SCHEMA
    return msg


class Sender:
    def __init__(self, cfg, store, wan, client_factory=None, clock=time.time, sleep=time.sleep):
        self.cfg, self.store, self.wan = cfg, store, wan
        self.factory = client_factory or (lambda: default_client_factory(cfg))
        self.clock, self.sleep = clock, sleep
        self.client = None
        self.retry_at = 0.0
        self.backoff = 5.0
        self.budget_warned_day = None
        self.flush = None          # {"n": enviados, "t0": início} durante um lote
        self.pending_flush = True  # backlog de um arranque anterior conta como lote
        self.last_ok = None
        self.wake = threading.Event()

    # -- cliente ------------------------------------------------------------
    def _ensure_client(self):
        if self.client is None:
            self.client = self.factory()
            call_with_timeout(self.client.connect, self.cfg.send_timeout)
            log.info("IoT Hub: ligado como %s", self.cfg.device_id)

    def _drop_client(self):
        c, self.client = self.client, None
        if c is not None:
            # shutdown pode bloquear sem rede: fazê-lo em segundo plano
            threading.Thread(target=lambda: _quiet(c.shutdown), name="iothub-shutdown",
                             daemon=True).start()

    def shutdown(self, timeout=5.0):
        c, self.client = self.client, None
        if c is not None:
            try:
                call_with_timeout(c.shutdown, timeout)
            except Exception as e:  # noqa: BLE001
                log.warning("IoT Hub: shutdown incompleto (%s)", e)

    # -- um passo do ciclo (testável sem threads) ----------------------------
    def step(self):
        """Tenta enviar a mensagem mais antiga. Devolve um estado curto:
        'idle', 'offline', 'backoff', 'budget', 'sent', 'failed'."""
        now = self.clock()
        if not self.wan.up:
            self.pending_flush = True
            return "offline"
        if now < self.retry_at:
            return "backoff"
        row = self.store.oldest()
        if row is None:
            self._end_flush()
            self.pending_flush = False
            return "idle"

        day = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")
        used = self.store.budget_used(day)
        if used + row["chunks"] > self.cfg.daily_budget:
            if self.budget_warned_day != day:
                self.budget_warned_day = day
                log.warning("Orçamento diário esgotado (%d/%d chunks) — %d mensagens adiadas "
                            "até às 00:00 UTC", used, self.cfg.daily_budget, self.store.count())
            return "budget"

        # Lote = backlog acumulado durante uma falha (ou herdado de um reinício)
        if self.pending_flush and self.flush is None:
            self.flush = {"n": 0, "t0": now}
        self.pending_flush = False
        try:
            self._ensure_client()
            msg = build_message(row["payload"], row["seq"], self.cfg.device_id)
            call_with_timeout(self.client.send_message, self.cfg.send_timeout, msg)
        except Exception as e:  # noqa: BLE001 — qualquer erro do SDK = sem entrega
            err = f"{type(e).__name__}: {e}"
            self.store.mark_failed(row["id"], err)
            self._drop_client()
            self.retry_at = now + self.backoff
            log.warning("Envio seq=%d falhou (%s); nova tentativa em %.0f s — buffer=%d",
                        row["seq"], err, self.backoff, self.store.count())
            self.backoff = min(self.backoff * 2, 60.0)
            self.pending_flush = True
            if "Credential" in type(e).__name__ or "Unauthorized" in type(e).__name__:
                log.error("IoT Hub recusou as credenciais — verificar o Secret azure-iothub")
            else:
                self.wan.report_failure(f"envio falhou: {type(e).__name__}")
            return "failed"

        self.store.ack(row["id"], day, row["chunks"])
        self.backoff = 5.0
        self.last_ok = now
        left = self.store.count()
        if self.flush is not None:
            self.flush["n"] += 1
            log.info("Reenvio em lote: seq=%d enviado (%d chunks) — faltam %d",
                     row["seq"], row["chunks"], left)
        else:
            log.info("Enviado seq=%d (%d chunks, %d/%d hoje)",
                     row["seq"], row["chunks"], used + row["chunks"], self.cfg.daily_budget)
        if left == 0:
            self._end_flush()
        return "sent"

    def _end_flush(self):
        if self.flush is not None:
            dt = self.clock() - self.flush["t0"]
            log.info("Lote concluído: %d mensagens enviadas em %.0f s — buffer vazio",
                     self.flush["n"], dt)
            self.flush = None

    def run(self, stop):
        while not stop.is_set():
            st = self.step()
            if st == "sent":
                if self.store.count() > 0:
                    stop.wait(self.cfg.flush_pacing)   # cadência no lote (throttling F1)
            elif st == "offline":
                self.wan.changed.wait(1.0)
                self.wan.changed.clear()
            elif st == "budget":
                stop.wait(30.0)
            else:  # idle / backoff / failed
                self.wake.wait(1.0)
                self.wake.clear()


def _quiet(fn):
    try:
        fn()
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------------------
# Cliente MQTT (compatível paho 1.6.x e 2.x)
# ---------------------------------------------------------------------------
class MqttIn:
    def __init__(self, cfg, aggregator):
        self.cfg, self.agg = cfg, aggregator
        self.connected = False
        self.ever_connected = False
        if hasattr(mqtt, "CallbackAPIVersion"):   # paho >= 2.0
            self.client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
                                      client_id=cfg.mqtt_client_id, clean_session=True,
                                      protocol=mqtt.MQTTv311)
        else:                                     # paho 1.6.x (exigido pelo azure-iot-device 2.x)
            self.client = mqtt.Client(client_id=cfg.mqtt_client_id, clean_session=True,
                                      protocol=mqtt.MQTTv311)
        # TLS mútuo: valida o servidor contra a CA do projeto (hostname incluído) e
        # apresenta o certificado azure-bridge (use_identity_as_username no broker)
        self.client.tls_set(ca_certs=cfg.mqtt_ca, certfile=cfg.mqtt_cert, keyfile=cfg.mqtt_key)
        self.client.reconnect_delay_set(min_delay=1, max_delay=60)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

    def start(self):
        log.info("MQTT: a ligar a %s:%d (TLS mútuo) e a subscrever %s",
                 self.cfg.mqtt_host, self.cfg.mqtt_port, self.cfg.mqtt_topic)
        self.client.connect_async(self.cfg.mqtt_host, self.cfg.mqtt_port, keepalive=60)
        self.client.loop_start()   # thread própria, com reconexão automática

    def stop(self):
        _quiet(self.client.disconnect)
        _quiet(self.client.loop_stop)

    # v1: (client, userdata, flags, rc) · v2: (client, userdata, flags, reason_code, properties)
    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if rc == 0:
            self.connected = self.ever_connected = True
            client.subscribe(self.cfg.mqtt_topic, qos=1)
            log.info("MQTT: ligado (handshake TLS OK) — subscrito %s", self.cfg.mqtt_topic)
        else:
            log.error("MQTT: ligação recusada (rc=%s)", rc)

    # v1: (client, userdata, rc) · v2: (client, userdata, flags, reason_code, properties)
    def _on_disconnect(self, client, userdata, *args):
        rc = args[0] if len(args) == 1 else (args[1] if len(args) > 1 else None)
        self.connected = False
        log.warning("MQTT: desligado (rc=%s) — a reconectar", rc)

    def _on_message(self, client, userdata, msg):
        try:
            payload = msg.payload.decode("utf-8", "replace").strip()
            self.agg.on_message(msg.topic, payload)
        except Exception:  # noqa: BLE001 — nunca matar a thread do paho
            log.exception("MQTT: erro a processar %s", msg.topic)


# ---------------------------------------------------------------------------
# Health (/healthz liveness, /readyz readiness) — não dependem da WAN
# ---------------------------------------------------------------------------
class _DualStackServer(ThreadingHTTPServer):
    address_family = socket.AF_INET6
    daemon_threads = True

    def server_bind(self):
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        except OSError:
            pass
        super().server_bind()


def start_health_server(port, status_fn):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in ("/healthz", "/readyz", "/"):
                self.send_error(404)
                return
            ok, body = status_fn(self.path)
            data = (dumps(body) + "\n").encode()
            self.send_response(200 if ok else 503)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):  # probes a cada 10 s não enchem o log
            pass

    try:
        srv = _DualStackServer(("::", port), Handler)
    except OSError:                       # nó sem IPv6
        srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    threading.Thread(target=srv.serve_forever, name="health", daemon=True).start()
    return srv


# ---------------------------------------------------------------------------
# Aplicação
# ---------------------------------------------------------------------------
class Bridge:
    def __init__(self, cfg, client_factory=None):
        self.cfg = cfg
        self.stop = threading.Event()
        self.store = Store(cfg.db_path)
        self.agg = Aggregator(cfg.fields, cfg.stale_after, cfg.refresh_interval)
        self.wan = WanMonitor(cfg.iothub_host, cfg.check_port, cfg.check_timeout, self.store)
        self.sender = Sender(cfg, self.store, self.wan, client_factory)
        self.mqtt = None
        self.heartbeat = time.time()
        self.last_snapshot = None
        self.threads = []

    # -- snapshot -------------------------------------------------------------
    def snapshot(self):
        now = utcnow()
        records, pending = self.agg.collect()
        if not records:
            log.info("Snapshot %s: sem dados novos (%d estações conhecidas) — omitido",
                     iso(now), self.agg.station_count())
            return []
        envelope = {"ts": iso(now), "device": self.cfg.device_id}
        parts = split_records(records, envelope, self.cfg.max_msg_bytes)

        def build(first_seq):
            out = []
            for i, recs in enumerate(parts):
                seq = first_seq + i
                body = dict(envelope, seq=seq)
                if len(parts) > 1:
                    body["part"] = [i + 1, len(parts)]
                body["readings"] = recs
                payload = dumps(body)
                size = len(payload.encode("utf-8"))
                out.append((payload, estimate_chunks(size, message_id(self.cfg.device_id, seq))))
            return out

        seqs = self.store.enqueue_many(build, iso(now))
        self.agg.commit(pending)                 # só depois de estar no disco
        self.last_snapshot = iso(now)
        dropped = self.store.trim(self.cfg.max_buffer_rows)
        if dropped:
            log.error("Buffer acima de MAX_BUFFER_ROWS=%d: descartadas %d mensagens antigas",
                      self.cfg.max_buffer_rows, dropped)
        n = self.store.count()
        if self.wan.up:
            log.info("Snapshot %s: %d estações em %d mensagem(ns) seq=%d..%d — buffer=%d",
                     iso(now), len(records), len(seqs), seqs[0], seqs[-1], n)
        else:
            log.warning("WAN DOWN — snapshot %s seq=%d..%d guardado no buffer (n=%d)",
                        iso(now), seqs[0], seqs[-1], n)
        self.sender.wake.set()
        return seqs

    # -- health -------------------------------------------------------------
    def status(self, path):
        day = utcnow().strftime("%Y-%m-%d")
        try:
            buffer_len, used, db_ok = self.store.count(), self.store.budget_used(day), True
        except sqlite3.Error:
            buffer_len, used, db_ok = None, None, False
        body = {
            "mqtt_connected": bool(self.mqtt and self.mqtt.connected),
            "wan_up": bool(self.wan.up),
            "buffer_len": buffer_len,
            "sent_today_chunks": used,
            "daily_budget": self.cfg.daily_budget,
            "last_seq": self.store.last_seq() if db_ok else None,
            "last_snapshot": self.last_snapshot,
            "last_send_ok": iso(datetime.fromtimestamp(self.sender.last_ok, timezone.utc))
            if self.sender.last_ok else None,
        }
        if path == "/readyz":
            ok = db_ok
        else:  # liveness: ciclo principal e thread de envio vivos + SQLite acessível
            alive = all(t.is_alive() for t in self.threads)
            ok = db_ok and alive and (time.time() - self.heartbeat) < 120
        body["status"] = "ok" if ok else "fail"
        return ok, body

    # -- ciclo de vida ------------------------------------------------------
    def run(self):
        cfg = self.cfg
        log.info("Ponte MQTT -> Azure IoT Hub: device=%s hub=%s intervalo=%ds orçamento=%d "
                 "chunks/dia max_msg=%d B buffer=%s (pendentes=%d, último seq=%d)",
                 cfg.device_id, cfg.iothub_host, cfg.publish_interval, cfg.daily_budget,
                 cfg.max_msg_bytes, cfg.db_path, self.store.count(), self.store.last_seq())
        log.info("Campos: %s", ", ".join(f"{k}:{f}" for k, fs in cfg.fields.items() for f in fs))

        start_health_server(cfg.health_port, self.status)
        self.mqtt = MqttIn(cfg, self.agg)
        self.mqtt.start()
        for name, target in (("wan", lambda: self.wan.run(self.stop, cfg.check_interval)),
                             ("sender", lambda: self.sender.run(self.stop))):
            t = threading.Thread(target=target, name=name, daemon=True)
            t.start()
            self.threads.append(t)

        # Snapshots alinhados ao relógio (ex.: :00, :05, ...) — bins limpos no ADX.
        # O primeiro espera pelo menos 30 s para receber os retained do broker.
        iv = cfg.publish_interval
        next_at = max(math.ceil(time.time() / iv) * iv, time.time() + 30)
        while not self.stop.wait(1.0):
            self.heartbeat = time.time()
            if time.time() >= next_at:
                try:
                    self.snapshot()
                except Exception:  # noqa: BLE001
                    log.exception("Erro ao gerar snapshot")
                next_at += iv
                if next_at <= time.time():           # atrasado (ex.: suspensão) — realinhar
                    next_at = math.ceil(time.time() / iv) * iv
        self._shutdown()

    def _shutdown(self):
        log.info("A terminar: buffer=%d mensagens pendentes ficam no SQLite", self.store.count())
        if self.mqtt:
            self.mqtt.stop()
        for t in self.threads:
            t.join(timeout=min(self.cfg.send_timeout, 10.0))
        self.sender.shutdown()
        self.store.close()
        log.info("Terminado.")

    def request_stop(self, signum=None, frame=None):
        log.info("Sinal %s recebido — a parar", signum)
        self.stop.set()


def setup_logging(level):
    logging.Formatter.converter = time.gmtime
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s.%(msecs)03dZ %(levelname)-7s [%(threadName)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
        stream=sys.stdout,
    )
    # O SDK do Azure é muito verboso em INFO (reconexões, pipeline)
    for noisy in ("azure.iot.device", "paho"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def redact(cs):
    return re.sub(r"(SharedAccessKey=)[^;]+", r"\1***", cs)


def main():
    cfg = Config()
    setup_logging(cfg.log_level)
    errors = cfg.validate()
    if errors:
        for e in errors:
            log.error("Configuração: %s", e)
        return 2
    log.debug("Connection string: %s", redact(cfg.conn_str))
    bridge = Bridge(cfg)
    signal.signal(signal.SIGTERM, bridge.request_stop)
    signal.signal(signal.SIGINT, bridge.request_stop)
    bridge.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
