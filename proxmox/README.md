# Proxmox VE

Proxmox VE 9.2.2 a correr em VMware Workstation (nested, flag `svm` presente) · 4 vCPU · 19,5 GB RAM.

## Organização

| Item | Valor |
|---|---|
| Storage do projeto | `redsc-p3` — LVM-thin num disco virtual de 100 GB dedicado (PV → VG → thin pool) |
| Pool | `REDSC-P3` (separado de `SEINF`, `REDSC-P2`, `AISAFE`) |
| IDs | 4xx |
| Bridge WAN | `vmbr0` — rede de casa `192.168.1.0/24` (Proxmox em `192.168.1.200`) |
| Bridge do projeto | `vmbr2` — VLAN-aware, sem NIC física ([network-vmbr2.conf](network-vmbr2.conf)) |

## Instâncias

| ID | Nome | Tipo | Rede | Config |
|---|---|---|---|---|
| 400 | opnsense-p3 | VM (FreeBSD) | `vmbr0` (WAN) + `vmbr2` trunk | [vm-400-opnsense.conf](vm-400-opnsense.conf) |
| 401 | k3s-node | VM (Ubuntu 22.04 cloud-init) | `vmbr2` tag 10 | [vm-401-k3s-node.conf](vm-401-k3s-node.conf) |
| 402 | ct-sensor-fiware | LXC (Ubuntu 22.04) | `vmbr2` tag 20 | Fase 3 |

## Salvaguardas

- `vzdump` do projeto 2 antes de qualquer alteração.
- Snapshots: `f1_vlans_regras` (VM 400), `f2_base` (VM 401, antes do K3s).
