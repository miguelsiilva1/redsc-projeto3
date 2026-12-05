# T1.2 — Conectividade IPv6 ULA ✅

**Data:** 2026-12-05 · **Origem:** `fd00:20::51` (VLAN 20) · **Destino:** `fd00:10::50` (VLAN 10)

```bash
ping -6 -c3 fd00:10::50
timeout 5 bash -c 'echo > /dev/tcp/fd00:10::50/8883'
```

| Evidência | Resultado |
|---|---|
| `F3-01 …png` (metade de baixo) | `3 packets transmitted, 3 received, 0% packet loss`, `ttl=63` (um salto: a OPNsense) · TCP 8883 por IPv6: **aberto** |

`ttl=63` confirma que o pacote foi encaminhado por um router (64 − 1): passa pela OPNsense, não há atalho L2 entre VLANs.

**Critério:** respostas ICMPv6 sem perdas através da OPNsense → **PASS**.
