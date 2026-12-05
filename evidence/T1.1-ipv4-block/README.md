# T1.1 — Bloqueio IPv4 inter-VLAN ✅

**Data:** 2026-12-05 · **Origem:** LXC 402 `ct-sensor-fiware` (10.20.20.51, VLAN 20) · **Destino:** k3s-node 10.10.10.50 (VLAN 10)

```bash
ping -c3 -W2 10.10.10.50
timeout 5 bash -c 'echo > /dev/tcp/10.10.10.50/8883'
```

| Evidência | Resultado |
|---|---|
| `F3-01 …png` (terminal) | `3 packets transmitted, 0 received, 100% packet loss` · TCP 8883 por IPv4: **bloqueado** |
| `F3-05 …jpg` (OPNsense › Firewall › Log Files › Live View, filtro `10.20.20.51`) | ICMP e TCP → 10.10.10.50:8883 com ação **block**, regra **Bloquear IPv4** na interface **IOT** |

**Critério:** pedido falha (100% packet loss) e aparece *block* nos logs da OPNsense → **PASS**.
