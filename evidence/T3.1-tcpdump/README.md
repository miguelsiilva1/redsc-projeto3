# T3.1 — Ingestão FIWARE só por IPv6 ULA ✅

**Data:** 2026-12-05 · **Onde:** LXC 402, interface `eth0`

```bash
# reinicia o emulador durante a captura para apanhar ligação + handshake TLS + publicação
(sleep 2; docker restart fiware-mqtt >/dev/null) &
timeout 25 tcpdump -ni eth0 -w /root/T3.1-fiware-ipv6.pcap 'host fd00:10::50 or net 10.10.10.0/24'
tcpdump -nr /root/T3.1-fiware-ipv6.pcap | head -18
tcpdump -nr /root/T3.1-fiware-ipv6.pcap ip6 | wc -l   # 72
tcpdump -nr /root/T3.1-fiware-ipv6.pcap ip  | wc -l   # 0
```

| Evidência | O que mostra |
|---|---|
| `F3-03 …png` | Fecho da ligação antiga (FIN/RST) e abertura da nova: SYN → SYN-ACK → ACK, depois o handshake TLS (ClientHello 1507 B, certificado do servidor ~4 KB). Tudo `fd00:20::51 ↔ fd00:10::50.8883`. **72 pacotes IPv6, 0 IPv4.** |
| `F3-04 …png` | No k3s-node, `mosquitto_sub -t 'fiware/#'` recebe os dados reais do Porto Digital (ruído `LAeq`, coordenadas, `dateObserved`). |

O filtro do tcpdump incluía de propósito `net 10.10.10.0/24`: se houvesse algum pacote IPv4 para a VLAN 10 teria sido
capturado. Não houve nenhum. O conteúdo MQTT vai cifrado (porta 8883, TLS), por isso no tcpdump só se veem tamanhos.

**Critério:** tráfego MQTT visível exclusivamente com endereços IPv6 ULA → **PASS**.

> A captura `.pcap` fica no LXC (`/root/T3.1-fiware-ipv6.pcap`) — pode abrir-se no Wireshark para mostrar o handshake TLS 1.3.
