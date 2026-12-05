# WireGuard na OPNsense (Fase 4 · Nível A)

## Instância
| Campo | Valor |
|---|---|
| Nome / device | `wg-redsc` / `wg0` |
| Porta | UDP **51820** |
| Endereços do túnel | `10.99.0.1/24`, `fd00:99::1/64` |
| Chaves | geradas na OPNsense (a privada fica só na OPNsense) |

## Peer
| Nome | Endereços | Keepalive |
|---|---|---|
| `telemovel-miguel` | `10.99.0.2/32`, `fd00:99::2/128` | 25 s |

Criado com **VPN › WireGuard › Peer generator**: a OPNsense gera o par de chaves do cliente no browser, mostra a
configuração em QR code (lido pela app WireGuard) e guarda só a chave **pública**.

Configuração do cliente (sem a chave privada):
```ini
[Interface]
PrivateKey = <gerada no peer generator, só no telemóvel>
Address    = 10.99.0.2/32, fd00:99::2/128

[Peer]
PublicKey           = <chave pública da instância wg-redsc>
Endpoint            = 178.166.9.80:51820
AllowedIPs          = 10.10.10.0/24, fd00:10::/64   # split tunnel
PersistentKeepalive = 25
```

## Port forward no router Vodafone
`UDP 51820 (público) → 192.168.1.194:51820` (OPNsense WAN). Confirmado que o IP WAN do router é o IP público
(`178.166.9.80`), ou seja, **sem CGNAT**.

## Firewall
| Seq | Interface | Proto | Origem | Destino | Porta | Descrição |
|---|---|---|---|---|---|---|
| 114 | WAN | IPv4 UDP | any | WAN address | 51820 | WireGuard |
| 120 | WireGuard | IPv4+IPv6 TCP | `VPN_CLIENTES` | `K3S_NODE` | 3000 | Grafana VPN |
| 121 | WireGuard | IPv4 ICMP | `VPN_CLIENTES` | `K3S_NODE` | — | Ping VPN |
| 122 | WireGuard | IPv6 ICMP | `VPN_CLIENTES` | `K3S_NODE` | — | Ping VPN |

Alias `VPN_CLIENTES` = `10.99.0.0/24`, `fd00:99::/64`. Tudo o resto vindo da VPN cai no *default deny*
(ex.: SSH ao k3s-node, VLAN 20, GUI da OPNsense).

Não é preciso NAT: o k3s-node tem a OPNsense como gateway, por isso as respostas para `10.99.0.0/24` voltam pelo túnel.
