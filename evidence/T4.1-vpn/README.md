# T4.1 — Acesso WAN ao Grafana via VPN (split tunnel) ✅

**Data:** 2026-12-05 · **Cliente:** telemóvel em **5G** (Wi-Fi desligado) com a app WireGuard · **Servidor:** OPNsense `wg-redsc` (UDP 51820)

| Evidência | O que mostra |
|---|---|
| `F4-01 …jpg` (OPNsense › VPN › WireGuard › Status) | peer `telemovel-miguel` com endpoint `148.69.x.x` (rede móvel, fora de casa), handshake recente, ~9 MB enviados |
| `F4-02 …png` (telemóvel) | barra de estado em **5G**, browser em `http://10.10.10.50:3000`, Grafana com sessão iniciada |

Caminho: telemóvel (5G) → internet → router Vodafone `178.166.9.80:51820` (port forward UDP) → OPNsense WAN `192.168.1.194` → túnel `10.99.0.2` → regra `Grafana VPN` → k3s-node `10.10.10.50:3000`.

**Split tunnel:** `AllowedIPs = 10.10.10.0/24, fd00:10::/64` → só o tráfego para a VLAN 10 entra no túnel; o resto do telemóvel continua a sair pelos dados móveis.

**Critério:** Grafana carrega via túnel VPN cifrado → **PASS**.
