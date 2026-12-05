# Plano de endereçamento

As gamas do guião são indicativas. A VLAN 10 do guião (`192.168.1.0/24`) colide com a rede de casa,
onde está a WAN da OPNsense: a mesma gama dos dois lados do router parte o routing.

## Redes

| Rede | VLAN | IPv4 | IPv6 ULA | Gateway |
|---|---|---|---|---|
| WAN (casa) | — | `192.168.1.0/24` (DHCP) | — | `192.168.1.1` |
| EDGE | 10 | `10.10.10.0/24` | `fd00:10::/64` | `10.10.10.1` · `fd00:10::1` |
| IOT | 20 | `10.20.20.0/24` | `fd00:20::/64` | `10.20.20.1` · `fd00:20::1` |
| Túnel WireGuard | — | `10.99.0.0/24` | `fd00:99::/64` | `10.99.0.1` · `fd00:99::1` |

## Hosts

| Host | ID | IPv4 | IPv6 ULA |
|---|---|---|---|
| Proxmox `pve` | — | `192.168.1.200` | — |
| OPNsense WAN | 400 | `192.168.1.194` | DHCPv6 (Vodafone) |
| OPNsense EDGE / IOT | 400 | `10.10.10.1` / `10.20.20.1` | `fd00:10::1` / `fd00:20::1` |
| k3s-node | 401 | `10.10.10.50` | `fd00:10::50` |
| ct-sensor-fiware | 402 | `10.20.20.51` | `fd00:20::51` |

## K3s (interno)

| | IPv4 | IPv6 |
|---|---|---|
| Pods | `10.42.0.0/16` | `fd42::/56` |
| Services | `10.43.0.0/16` | `fd43::/112` |

## Portos expostos

| Serviço | Onde | Porto | Quem chega |
|---|---|---|---|
| MQTTS (mTLS) | `[fd00:10::50]` | 8883/TCP | VLAN 20 só por IPv6 |
| Grafana | `10.10.10.50` | 3000/TCP | rede de casa (regra WAN) · VPN |
| SSH k3s-node | `10.10.10.50` | 22/TCP | rede de casa (regra WAN) |
| GUI OPNsense | `192.168.1.194` | 443/TCP | rede de casa |
| WireGuard | WAN | 51820/UDP | internet (Fase 4) |
