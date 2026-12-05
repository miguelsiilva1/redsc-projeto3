# OPNsense 26.7 — VM 400 `opnsense-p3`

Hostname `opnsense-p3.redsc.home.arpa` · fuso `Europe/Lisbon`.

## Interfaces

| Interface | Dispositivo | IPv4 | IPv6 |
|---|---|---|---|
| WAN | `vtnet0` (`vmbr0`) | DHCP · `192.168.1.194/24` | DHCPv6 |
| EDGE | `vtnet1_vlan10` (`vmbr2`, tag 10) | `10.10.10.1/24` | `fd00:10::1/64` |
| IOT | `vtnet1_vlan20` (`vmbr2`, tag 20) | `10.20.20.1/24` | `fd00:20::1/64` |

WAN: *Block private networks* **desligado** (a WAN está numa rede privada) · *Block bogon networks* ligado.

## Aliases

| Nome | Tipo | Conteúdo |
|---|---|---|
| `K3S_NODE` | Host(s) | `10.10.10.50` · `fd00:10::50` |
| `RFC1918` | Network(s) | `10.0.0.0/8` · `172.16.0.0/12` · `192.168.0.0/16` |

## Regras (a primeira que corresponde ganha · sequência global)

| Seq | Interface | Ação | Família | Proto | Origem → Destino | Porto | Log | Teste |
|---|---|---|---|---|---|---|---|---|
| 5 | EDGE | block | IPv4 | any | EDGE net → IOT net | | ✔ | |
| 10 | IOT | block | IPv4 | any | IOT net → EDGE net | | ✔ | T1.1 |
| 20 | IOT | pass | IPv6 | ICMPv6 | IOT net → K3S_NODE | | | T1.2 |
| 30 | IOT | pass | IPv6 | TCP | IOT net → K3S_NODE | 8883 | ✔ | T3.1 |
| 40 | IOT | block | IPv6 | any | IOT net → EDGE net | | ✔ | |
| 50 | IOT | pass | IPv4 | TCP/UDP | IOT net → IOT address | 53 | | |
| 60 | IOT | pass | IPv4 | any | IOT net → !RFC1918 | | | |
| 100 | EDGE | pass | IPv4 | any | EDGE net → any | | | |
| 110 | EDGE | pass | IPv6 | any | EDGE net → any | | | |
| 111 | WAN | pass | IPv4 | TCP | 192.168.1.0/24 → WAN address | 443 | ✔ | gestão |
| 112 | WAN | pass | IPv4 | TCP | 192.168.1.0/24 → K3S_NODE | 22 | ✔ | reply-to off |
| 113 | WAN | pass | IPv4 | TCP | 192.168.1.0/24 → K3S_NODE | 3000 | ✔ | reply-to off |

Regras 112/113 + rota estática no PC (`route -p add 10.10.10.0 mask 255.255.255.0 192.168.1.194`)
= acesso da rede de casa à VLAN 10 (o router de casa não conhece `10.10.10.0/24`).

## DNS (Unbound)

Servidores do sistema: `8.8.8.8` (Google) · `193.136.60.10` (ISEP) · sem override por DHCP na WAN.

| Domínio | Encaminhado para | Porquê |
|---|---|---|
| `isep.ipp.pt` | `193.136.60.10` | autoritativo para o domínio do ISEP |
| (restante) | `8.8.8.8` | o DNS do ISEP não faz recursão para clientes fora da rede do ISEP |

## Backup

`config-backup.xml` = export de *System → Configuration → Backups*, **sanitizado** com
[`sanitize.py`](sanitize.py) (hashes de passwords e chaves privadas removidos). O original não é versionado.

```bash
python3 sanitize.py config-opnsense-p3.redsc.home.arpa-AAAAMMDDHHMMSS.xml config-backup.xml
```

## VPN

WireGuard com *split tunnel* — Fase 4.
