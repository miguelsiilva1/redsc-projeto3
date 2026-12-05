# T4.2 — Resiliência da ponte Azure (store-and-forward) ✅

**Data:** 2026-12-05 · **Corte:** WAN da OPNsense (VM 400, `net0` em `vmbr0`) com `link_down=1` durante **3 min**

Preparação (snapshots de 1 em 1 min durante o teste, para o corte apanhar vários):
```bash
kubectl -n redsc set env deploy/azure-bridge PUBLISH_INTERVAL=60 REFRESH_INTERVAL=60
# no fim: PUBLISH_INTERVAL=300 REFRESH_INTERVAL=1800
```

| Hora (UTC) | O que aconteceu | Evidência |
|---|---|---|
| 13:57:01 | `Enviado seq=20` (normal) | F4-13 |
| 13:57:32 | `qm set 400 --net0 '…,link_down=1'` — WAN cortada | F4-12 |
| 13:57:35 | `WAN DOWN (gaierror …) — a guardar no buffer` (deteção em 3 s) | F4-13 |
| 13:58 / 13:59 / 14:00 | snapshots `seq=21`, `22`, `23` **guardados no buffer** (n=1, 2, 3) | F4-13 |
| 14:00:33 | `link_down` removido — WAN volta | F4-12 |
| 14:00:35 | `WAN UP — a reenviar 3 mensagens em lote` → seq 21, 22, 23 enviados → `buffer vazio` (3 s) | F4-13 |
| 14:01:12 | os três chegam ao ADX juntos: atraso 3:12, 2:12 e 1:12 | F4-14 |

Verificação no ADX (`TelemetryRaw`): **seq 19 a 25 todos presentes, 1 cópia cada, 22 leituras por snapshot** — nenhum buraco
na sequência nem nos minutos do corte. O campo `ts` é a hora do snapshot na ponte (não muda com o reenvio), por isso os
gráficos do Grafana Cloud não mostram lacuna.

```kusto
TelemetryRaw
| where ts between (datetime(2026-12-05 13:55:00) .. datetime(2026-12-05 14:02:00))
| summarize copias = count(), leituras = sum(array_length(readings)), chegada_adx = min(ingestion_time()) by seq, snapshot = ts
| extend atraso = chegada_adx - snapshot
| order by seq asc
```

**Critério:** sem perdas no Azure após reatar a WAN → **PASS**.
