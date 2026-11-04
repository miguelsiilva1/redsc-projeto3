# REDSC — 3º Projeto: Infraestruturas de Redes Virtuais Híbridas

ISEP · LETI · Redes e Sistemas de Comunicações
Autor: Miguel Silva

Infraestrutura IoT virtualizada em Proxmox VE: OPNsense com VLANs 802.1Q, cluster K3s dual-stack
com Mosquitto e Grafana (auto-healing), emulador FIWARE do Porto Digital a publicar por MQTTS
estritamente sobre IPv6 ULA, ponte Python para Azure IoT Hub com store-and-forward e dashboard
no Grafana Cloud alimentado a partir do Azure.

**Nível alvo: A** (K3s com auto-healing, VPN WireGuard na OPNsense, inter-LAN só IPv6 ULA,
MQTTS com CA própria, ponte Azure com store-and-forward).

## Arquitetura

| Instância | Tipo | VLAN | IPv4 | IPv6 ULA | Função |
|---|---|---|---|---|---|
| opnsense | VM | trunk | WAN DHCP · 10.10.10.1 · 10.20.20.1 | fd00:10::1 · fd00:20::1 | Router inter-VLAN, firewall, WireGuard |
| k3s-node | VM Ubuntu | 10 (Edge) | 10.10.10.50/24 | fd00:10::50/64 | K3s: Mosquitto, Grafana, InfluxDB, Telegraf, ponte Azure |
| ct-sensor-fiware | LXC Ubuntu 22.04 | 20 (IoT) | 10.20.20.51/24 | fd00:20::51/64 | Emulador FIWARE Porto Digital |
| mgmt-client | VM Ubuntu | 10 (Edge) | 10.10.10.99/24 | fd00:10::99/64 | Estação de gestão (fallback nível B) |

As gamas do guião (192.168.1.0/24) foram substituídas porque colidem com a rede doméstica onde
está a WAN da OPNsense. O guião indica que as gamas são meramente indicativas.

```
 Mac (faculdade) ──WireGuard──┐          Azure IoT Hub ──> Azure Data Explorer ──> Grafana Cloud
                              │                 ▲
                         ┌────┴─────┐           │ (WAN)
                         │ OPNsense │───────────┘
                         └──┬────┬──┘
             VLAN 10 (Edge) │    │ VLAN 20 (IoT)
   ┌────────────────────────┴┐  ┌┴──────────────────────┐
   │ k3s-node  fd00:10::50   │  │ ct-sensor-fiware       │
   │  Mosquitto 1883/8883 ◄──┼──┼── MQTTS só IPv6 ULA    │
   │  Telegraf → InfluxDB    │  │  fd00:20::51           │
   │  Grafana local :3000    │  └────────────────────────┘
   │  Ponte Azure (SQLite)   │     IPv4 inter-VLAN bloqueado
   └─────────────────────────┘
```

## Estrutura prevista do repositório

| Pasta | Conteúdo |
|---|---|
| `docs/` | Plano de endereçamento, regras de firewall, plano de testes |
| `opnsense/` | Notas de configuração e backups XML da OPNsense |
| `k3s/install/` | Configuração dual-stack do K3s |
| `k3s/manifests/` | Manifestos Kubernetes (Mosquitto, Grafana, InfluxDB, Telegraf) |
| `pki/` | Script de geração da CA própria e certificados TLS |
| `fiware-sensor/` | Adaptação do emulador FIWARE para LXC |
| `azure-bridge/` | Ponte MQTT → Azure IoT Hub com store-and-forward |
| `evidencias/` | Prints e capturas tcpdump dos testes |

## Fases

- [ ] **Fase 1** — VLANs 10/20 na OPNsense, routing, bloqueio IPv4 inter-VLAN
- [ ] **Fase 2** — Cluster K3s dual-stack e manifestos (Deployment, Service, PVC, probes)
- [ ] **Fase 3** — Emulador FIWARE na VLAN 20 sobre IPv6 ULA
- [ ] **Fase 4** — WireGuard na OPNsense, ponte Azure IoT Hub, Grafana Cloud
- [ ] **Fase 5** — Bateria de testes, tcpdump, relatório

## Testes

| ID | Teste | Estado |
|---|---|---|
| T1.1 | Bloqueio IPv4 inter-VLAN | ⬜ |
| T1.2 | Conectividade IPv6 ULA | ⬜ |
| T2.1 | Auto-healing Mosquitto | ⬜ |
| T3.1 | Ingestão FIWARE só IPv6 ULA | ⬜ |
| T4.1 | Acesso WAN ao Grafana via VPN | ⬜ |
| T4.2 | Resiliência da ponte Azure | ⬜ |
