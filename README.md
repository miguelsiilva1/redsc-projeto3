# REDSC — 3.º Projeto · Infraestruturas de Redes Virtuais Híbridas

ISEP · LETI · Redes e Sistemas de Comunicações · Miguel Silva

Infraestrutura IoT virtualizada em **Proxmox VE**: **OPNsense** com VLANs 802.1Q, cluster **K3s dual-stack**
com Mosquitto e Grafana (auto-healing), emulador **FIWARE** do Porto Digital a publicar por **MQTTS
estritamente sobre IPv6 ULA**, ponte Python para o **Azure IoT Hub** com store-and-forward e dashboard
no **Grafana Cloud** alimentado a partir do Azure.

**Nível alvo: A** — K3s com auto-healing · VPN WireGuard na OPNsense · inter-VLAN só IPv6 ULA ·
MQTTS com CA própria · ponte Azure com store-and-forward.

## Topologia

```
 Mac (faculdade) ──WireGuard──┐           Azure IoT Hub ──> Grafana Cloud
                              │                  ▲
 PC torre ── rota estática ─┐ │                  │
                          ┌─┴─┴──────┐           │ WAN 192.168.1.194
                          │ OPNsense │───────────┘
                          │  VM 400  │
                          └──┬────┬──┘
              VLAN 10 · EDGE │    │ VLAN 20 · IOT
   ┌─────────────────────────┴┐  ┌┴─────────────────────────┐
   │ k3s-node (VM 401)        │  │ ct-sensor-fiware (LXC)   │
   │ 10.10.10.50 fd00:10::50  │  │ 10.20.20.51 fd00:20::51  │
   │  Mosquitto 8883 (mTLS) ◄─┼──┼── MQTTS só IPv6 ULA      │
   │  Grafana :3000           │  └──────────────────────────┘
   │  Ponte Azure (SQLite)    │     IPv4 inter-VLAN bloqueado
   └──────────────────────────┘
```

Gamas do guião ajustadas: `192.168.1.0/24` é a rede de casa (WAN). Ver [docs/enderecamento.md](docs/enderecamento.md).

## Estado

| Fase | Conteúdo | Estado |
|---|---|---|
| 0 | Proxmox: backup, storage dedicado `redsc-p3`, pools | ✅ |
| 1 | `vmbr2` VLAN-aware · OPNsense · VLANs 10/20 · regras inter-VLAN · split DNS | ✅ |
| 2 | k3s-node (cloud-init) · K3s dual-stack · CA própria · Mosquitto mTLS · Grafana · T2.1 | ✅ |
| 3 | LXC 402 na VLAN 20 · Docker · emulador FIWARE por MQTTS/IPv6 · T1.1 · T1.2 · T3.1 | ✅ |
| 4 | WireGuard (split tunnel) · IoT Hub F1 · ponte store-and-forward · Event Hub · ADX · Grafana Cloud · T4.1 · T4.2 | ✅ |
| 5 | Bateria de testes (T1.1–T4.2, todos PASS) e relatório | ✅ |

## Estrutura

| Pasta | Conteúdo |
|---|---|
| [`docs/`](docs) | endereçamento, decisões técnicas e problemas resolvidos, plano de testes |
| [`proxmox/`](proxmox) | bridge `vmbr2`, configuração das VMs 400 e 401 |
| [`opnsense/`](opnsense) | interfaces, regras, aliases, DNS, backup XML sanitizado |
| [`k3s/`](k3s) | `config.yaml` dual-stack, manifestos (Kustomize), instruções dos Secrets |
| [`tls/`](tls) | geração da CA própria e dos certificados (mTLS) |
| [`sensor/`](sensor) | emulador FIWARE no LXC (Fase 3) |
| [`azure/`](azure) | recursos Azure (IoT Hub, região, connection string) |
| [`bridge/`](bridge) | ponte MQTT → Azure IoT Hub (Fase 4) |
| [`grafana-cloud/`](grafana-cloud) | dashboard do Grafana Cloud (Fase 4) |
| [`evidence/`](evidence) | prints e capturas, uma pasta por teste + configuração |
| [`report/`](report) | relatório final |

## Reproduzir (resumo)

1. Proxmox: criar `vmbr2` ([proxmox/network-vmbr2.conf](proxmox/network-vmbr2.conf)) e as VMs ([proxmox/](proxmox)).
2. OPNsense: restaurar [opnsense/config-backup.xml](opnsense/config-backup.xml) e redefinir a password de root.
3. k3s-node: [k3s/README.md](k3s/README.md) — `config.yaml` antes de instalar, Secrets, `kubectl apply -k k3s/`.
4. Certificados: [tls/gen-certs.sh](tls/gen-certs.sh).

Segredos (chaves privadas, passwords, connection strings) **não** estão no repositório — ver [.gitignore](.gitignore).
