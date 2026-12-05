#!/usr/bin/env python3
"""
Testes do buffer/store-and-forward sem dependências externas.

Os módulos paho e azure.iot.device são substituídos por stubs, por isso corre com
python3 puro:   python3 bridge/tests/test_buffer.py
"""
import json
import math
import os
import sys
import tempfile
import threading
import time
import types
import unittest

# --- stubs dos SDKs (antes de importar bridge) ------------------------------
paho = types.ModuleType("paho")
paho_mqtt = types.ModuleType("paho.mqtt")
paho_client = types.ModuleType("paho.mqtt.client")
paho_client.MQTTv311 = 4
paho_client.Client = object
paho.mqtt, paho_mqtt.client = paho_mqtt, paho_client

azure = types.ModuleType("azure")
azure_iot = types.ModuleType("azure.iot")
azure_dev = types.ModuleType("azure.iot.device")


class StubMessage:
    def __init__(self, data):
        self.data = data
        self.content_type = None
        self.content_encoding = None
        self.message_id = None
        self.custom_properties = {}


azure_dev.Message = StubMessage
azure_dev.IoTHubDeviceClient = object
azure.iot, azure_iot.device = azure_iot, azure_dev

sys.modules.update({
    "paho": paho, "paho.mqtt": paho_mqtt, "paho.mqtt.client": paho_client,
    "azure": azure, "azure.iot": azure_iot, "azure.iot.device": azure_dev,
})
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import bridge  # noqa: E402

bridge.log.disabled = True  # testes silenciosos


# --- duplos de teste ---------------------------------------------------------
class FakeClient:
    """Simula o IoTHubDeviceClient: 'online' controla se o envio funciona."""

    def __init__(self, hub):
        self.hub = hub

    def connect(self):
        if not self.hub.online:
            raise ConnectionError("sem rota")

    def send_message(self, msg):
        if self.hub.hang:
            time.sleep(5)
        if not self.hub.online:
            raise ConnectionError("ligação caiu")
        self.hub.received.append(msg)

    def shutdown(self):
        pass


class FakeHub:
    def __init__(self):
        self.online = True
        self.hang = False
        self.received = []

    def factory(self):
        return FakeClient(self)

    def seqs(self):
        return [json.loads(m.data)["seq"] for m in self.received]


class Clock:
    def __init__(self, t=1_765_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def make_cfg(db, **over):
    os.environ.pop("IOTHUB_CONNECTION_STRING", None)
    cfg = bridge.Config()
    cfg.conn_str = "HostName=hub.azure-devices.net;DeviceId=nos-embebidos-porto-01;SharedAccessKey=abc="
    cfg.iothub_host = "hub.azure-devices.net"
    cfg.device_id = "nos-embebidos-porto-01"
    cfg.db_path = db
    cfg.send_timeout = 1.0
    for k, v in over.items():
        setattr(cfg, k, v)
    return cfg


def feed_station(agg, kind, station, name, values, obs="2026-12-05T10:00:00Z", upd=None):
    upd = upd or bridge.iso(bridge.utcnow())
    base = f"fiware/{kind}/{station}"
    agg.on_message(f"{base}/local", name)
    agg.on_message(f"{base}/latitude", "41.14611")
    agg.on_message(f"{base}/longitude", "-8.60917")
    agg.on_message(f"{base}/dateObserved", obs)
    agg.on_message(f"{base}/last_mqtt_update", upd)
    for f, v in values.items():
        agg.on_message(f"{base}/{f}", str(v))


def feed_porto(agg, obs="2026-12-05T10:00:00Z"):
    """Volume realista: 5 meteo, 17 ruído, 13 qualidade do ar (nomes do Porto)."""
    for i in range(5):
        feed_station(agg, "weather", f"estacao_meteo_{i}", f"Estação Meteorológica {i}",
                     {"temperature": 14.3 + i, "relativeHumidity": 81.5, "windSpeed": 9.0}, obs)
    for i in range(17):
        feed_station(agg, "noise", f"rua_de_santa_catarina_{i}", f"Rua de Santa Catarina {i}",
                     {"LAeq": 61.2 + i}, obs)
    for i in range(13):
        feed_station(agg, "airquality", f"praca_da_liberdade_{i}", f"Praça da Liberdade {i}",
                     {"temperature": 15.1, "pm25": 7.4 + i, "pm10": 12.9, "no2": 23.15,
                      "co": 0.3, "aqi": 2}, obs)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "buffer.db")
        self.cfg = make_cfg(self.db)
        self.clock = Clock()
        self.hub = FakeHub()
        self.bridge = bridge.Bridge(self.cfg, client_factory=self.hub.factory)
        self.bridge.sender.clock = self.clock
        self.bridge.wan.set_state(True)

    def tearDown(self):
        try:
            self.bridge.store.close()
        except Exception:
            pass
        self.tmp.cleanup()

    def drain(self, max_steps=200):
        out = []
        for _ in range(max_steps):
            st = self.bridge.sender.step()
            out.append(st)
            if st in ("idle", "offline", "budget", "failed", "backoff"):
                break
        return out


# --- testes ------------------------------------------------------------------
class TestAggregation(Base):
    def test_ignores_unrelated_topics_and_fields(self):
        agg = self.bridge.agg
        self.assertFalse(agg.on_message("homeassistant/sensor/x/config", "{}"))
        self.assertFalse(agg.on_message("fiware/location/x/state", "home"))
        self.assertFalse(agg.on_message("fiware/weather/x/windSpeed", "3"))
        self.assertTrue(agg.on_message("fiware/weather/x/temperature", "12.5"))

    def test_snapshot_shape_and_dedupe(self):
        feed_station(self.bridge.agg, "noise", "bolhao", "Bolhão", {"LAeq": 69.6})
        seqs = self.bridge.snapshot()
        self.assertEqual(len(seqs), 1)
        payload = json.loads(self.bridge.store.oldest()["payload"])
        self.assertEqual(payload["device"], "nos-embebidos-porto-01")
        r = payload["readings"][0]
        self.assertEqual((r["k"], r["s"], r["n"], r["v"]), ("noise", "bolhao", "Bolhão", {"LAeq": 69.6}))
        self.assertEqual(r["obs"], "2026-12-05T10:00:00Z")
        # Sem alterações -> segundo snapshot omitido (poupa quota)
        self.assertEqual(self.bridge.snapshot(), [])
        # Nova observação -> volta a enviar
        feed_station(self.bridge.agg, "noise", "bolhao", "Bolhão", {"LAeq": 70.1},
                     obs="2026-12-05T10:05:00Z")
        self.assertEqual(len(self.bridge.snapshot()), 1)

    def test_stale_station_excluded(self):
        old = "2026-01-01T00:00:00+00:00"
        feed_station(self.bridge.agg, "noise", "velha", "Velha", {"LAeq": 50}, upd=old)
        self.assertEqual(self.bridge.snapshot(), [])

    def test_split_respects_max_bytes_and_quota_math(self):
        feed_porto(self.bridge.agg)
        seqs = self.bridge.snapshot()
        rows, total_chunks, stations = [], 0, 0
        while True:
            row = self.bridge.store.oldest()
            if not row:
                break
            size = len(row["payload"].encode())
            self.assertLessEqual(size, self.cfg.max_msg_bytes)
            body = json.loads(row["payload"])
            self.assertEqual(body["part"][1], len(seqs))
            stations += len(body["readings"])
            total_chunks += row["chunks"]
            rows.append(size)
            self.bridge.store.delete(row["id"])
        self.assertEqual(stations, 35)
        per_day = total_chunks * (86400 // self.cfg.publish_interval)
        print(f"\n  [quota] 35 estações -> {len(rows)} mensagens {rows} B, "
              f"{total_chunks} chunks/snapshot, pior caso {per_day} chunks/dia "
              f"(limite F1 8000, orçamento {self.cfg.daily_budget})")
        self.assertLess(per_day, 8000)


class TestStoreAndForward(Base):
    def test_message_properties(self):
        feed_station(self.bridge.agg, "noise", "bolhao", "Bolhão", {"LAeq": 69.6})
        self.bridge.snapshot()
        self.assertEqual(self.drain()[-1], "idle")
        m = self.hub.received[0]
        self.assertEqual(m.content_type, "application/json")
        self.assertEqual(m.content_encoding, "utf-8")
        self.assertEqual(m.message_id, "nos-embebidos-porto-01-1")
        self.assertEqual(self.bridge.store.count(), 0)

    def test_wan_outage_no_loss_in_order(self):
        """T4.2 simulado: 3 min sem WAN -> buffer cresce -> lote ordenado sem perdas."""
        agg = self.bridge.agg
        self.hub.online = False
        self.bridge.wan.set_state(False, "teste")
        for i in range(4):  # snapshots durante a falha
            feed_station(agg, "noise", "bolhao", "Bolhão", {"LAeq": 60 + i},
                         obs=f"2026-12-05T10:0{i}:00Z")
            self.bridge.snapshot()
            self.assertEqual(self.drain(), ["offline"])
        self.assertEqual(self.bridge.store.count(), 4)

        # WAN volta (monitor), mas o primeiro envio ainda falha -> fica no buffer
        self.bridge.wan.set_state(True)
        self.assertEqual(self.drain(), ["failed"])
        self.assertEqual(self.bridge.store.count(), 4)
        self.assertEqual(self.bridge.store.oldest()["attempts"], 1)
        self.assertFalse(self.bridge.wan.up)

        # Recuperação real
        self.hub.online = True
        self.bridge.wan.set_state(True)
        self.clock.t += 120  # passa o backoff
        steps = self.drain()
        self.assertEqual(steps, ["sent"] * 4 + ["idle"])
        self.assertEqual(self.hub.seqs(), [1, 2, 3, 4])
        self.assertEqual(self.bridge.store.count(), 0)

    def test_survives_restart(self):
        self.hub.online = False
        self.bridge.wan.set_state(False, "teste")
        feed_station(self.bridge.agg, "noise", "bolhao", "Bolhão", {"LAeq": 61})
        self.bridge.snapshot()
        self.bridge.store.close()

        # "Pod" novo com o mesmo PVC
        b2 = bridge.Bridge(self.cfg, client_factory=self.hub.factory)
        self.bridge = b2
        b2.sender.clock = self.clock
        self.assertEqual(b2.store.count(), 1)
        self.assertEqual(b2.store.last_seq(), 1)
        feed_station(b2.agg, "noise", "bolhao", "Bolhão", {"LAeq": 62})
        self.assertEqual(b2.snapshot(), [2])           # seq continua após reinício
        self.hub.online = True
        b2.wan.set_state(True)
        b2.sender.step(); b2.sender.step()
        self.assertEqual(self.hub.seqs(), [1, 2])

    def test_send_timeout_keeps_row(self):
        self.hub.hang = True
        feed_station(self.bridge.agg, "noise", "bolhao", "Bolhão", {"LAeq": 61})
        self.bridge.snapshot()
        self.assertEqual(self.bridge.sender.step(), "failed")
        self.assertEqual(self.bridge.store.count(), 1)
        self.assertFalse(self.bridge.wan.up)

    def test_daily_budget_defers(self):
        self.bridge.cfg.daily_budget = 2
        for i in range(3):
            feed_station(self.bridge.agg, "noise", "bolhao", "Bolhão", {"LAeq": 60 + i},
                         obs=f"2026-12-05T10:0{i}:00Z")
            self.bridge.snapshot()
        steps = self.drain()
        self.assertEqual(steps, ["sent", "sent", "budget"])
        self.assertEqual(self.bridge.store.count(), 1)  # adiado, não perdido
        self.clock.t += 86400                          # dia seguinte (UTC)
        self.assertEqual(self.bridge.sender.step(), "sent")

    def test_trim_cap(self):
        self.bridge.cfg.max_buffer_rows = 2
        self.bridge.wan.set_state(False, "teste")
        for i in range(4):
            feed_station(self.bridge.agg, "noise", "bolhao", "Bolhão", {"LAeq": 60 + i},
                         obs=f"2026-12-05T10:0{i}:00Z")
            self.bridge.snapshot()
        self.assertEqual(self.bridge.store.count(), 2)
        self.assertEqual(self.bridge.store.oldest()["seq"], 3)

    def test_health_status(self):
        ok, body = self.bridge.status("/readyz")
        self.assertTrue(ok)
        self.bridge.wan.set_state(False, "teste")
        ok, body = self.bridge.status("/readyz")   # readiness não depende da WAN
        self.assertTrue(ok)
        self.assertFalse(body["wan_up"])
        for k in ("mqtt_connected", "wan_up", "buffer_len", "sent_today_chunks"):
            self.assertIn(k, body)


class StubPahoClient:
    def __init__(self, *a, **kw):
        self.kw, self.subs = kw, []

    def tls_set(self, **kw):
        self.tls = kw

    def reconnect_delay_set(self, **kw):
        pass

    def subscribe(self, topic, qos=0):
        self.subs.append((topic, qos))


class TestMqttAndHealth(Base):
    def test_callbacks_paho_v1_and_v2(self):
        paho_client.Client = StubPahoClient
        try:
            m = bridge.MqttIn(self.cfg, self.bridge.agg)
            self.assertEqual(m.client.tls["certfile"], self.cfg.mqtt_cert)
            m._on_connect(m.client, None, {}, 0)                  # assinatura v1
            self.assertTrue(m.connected)
            m._on_disconnect(m.client, None, 7)                   # v1
            self.assertFalse(m.connected)
            m._on_connect(m.client, None, {}, 0, None)            # v2
            m._on_disconnect(m.client, None, {}, 7, None)         # v2
            self.assertEqual(m.client.subs[0], ("fiware/#", 1))
            msg = types.SimpleNamespace(topic="fiware/noise/bolhao/LAeq", payload=b"69.6")
            m._on_message(m.client, None, msg)
            self.assertEqual(self.bridge.agg.stations[("noise", "bolhao")]["f"]["LAeq"], "69.6")
        finally:
            paho_client.Client = object

    def test_http_healthz(self):
        import socket as s
        import urllib.request
        with s.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        srv = bridge.start_health_server(port, self.bridge.status)
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=3) as r:
                body = json.loads(r.read())
                self.assertEqual(r.status, 200)
            self.assertEqual(body["status"], "ok")
            self.assertIn("sent_today_chunks", body)
        finally:
            srv.shutdown()
            srv.server_close()


class TestHelpers(unittest.TestCase):
    def test_connection_string_with_trailing_equals(self):
        cs = bridge.parse_connection_string("HostName=h.azure-devices.net;DeviceId=d;SharedAccessKey=a+b/c==")
        self.assertEqual(cs["SharedAccessKey"], "a+b/c==")
        self.assertEqual(cs["HostName"], "h.azure-devices.net")
        self.assertNotIn("a+b", bridge.redact("SharedAccessKey=a+b/c==;x=1"))

    def test_fields(self):
        f = bridge.parse_fields("weather:temperature, noise:LAeq,weather:temperature")
        self.assertEqual(f, {"weather": ["temperature"], "noise": ["LAeq"]})

    def test_chunks(self):
        self.assertEqual(bridge.estimate_chunks(10, "x"), 1)
        self.assertEqual(bridge.estimate_chunks(3900, "nos-embebidos-porto-01-123456"), 8)
        self.assertEqual(bridge.estimate_chunks(4000, "nos-embebidos-porto-01-123456"), 9)


if __name__ == "__main__":
    unittest.main(verbosity=2)
