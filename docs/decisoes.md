# Decisões técnicas e problemas resolvidos

## Arquitetura

| Decisão | Porquê |
|---|---|
| Gamas `10.10.10.0/24` / `10.20.20.0/24` em vez das do guião | `192.168.1.0/24` é a rede de casa (WAN) |
| Disco virtual de 100 GB dedicado + LVM-thin `redsc-p3` | `local-lvm` só tinha 12,7 GB livres; isola o projeto dos outros |
| `vmbr2` VLAN-aware sem NIC física | um switch 802.1Q interno: OPNsense em trunk, VMs em portas de acesso (`tag=`) |
| Firewall do Proxmox desligado nas NICs das VMs | um único ponto de decisão (OPNsense); evita diagnóstico ambíguo |
| k3s-node em VM (não LXC) | K3s em LXC exige contentor privilegiado e ajustes ao kernel |
| k3s-node por imagem cloud + cloud-init | reproduzível, sem instalador interativo; login só por chave SSH |
| K3s sem Traefik | não há ingress HTTP; os serviços usam `LoadBalancer` (ServiceLB) |
| MQTTS com TLS mútuo e CA própria | identidade dos clientes por certificado (CN = utilizador), sem passwords |
| Probes do Mosquitto por `mosquitto_sub $SYS` | verifica o protocolo MQTT, não só a porta |

## OPNsense

| Decisão | Porquê |
|---|---|
| Domínio `redsc.home.arpa` | reservado para redes privadas (RFC 8375) |
| **Split DNS**: `isep.ipp.pt` → `193.136.60.10`, resto → `8.8.8.8` | o DNS do ISEP é autoritativo para o seu domínio mas não faz recursão para clientes fora do ISEP |
| IOT → internet só para `!RFC1918` | a VLAN 20 sai para a internet (apt, docker pull) sem alcançar redes privadas |
| Aliases `K3S_NODE`, `RFC1918` | um nome para IPv4+IPv6; regras legíveis |

## Problemas encontrados

| Problema | Causa | Solução |
|---|---|---|
| OPNsense com `192.168.1.1` na rede de casa | atribuição por defeito `LAN = vtnet0` (+ DHCP) | reatribuir: WAN `vtnet0`, LAN `vtnet1_vlan10`, OPT1 `vtnet1_vlan20` |
| Sem acesso à GUI pela WAN mesmo com regra | *Block private networks* corre antes das regras do utilizador | `pfctl -d` → regra WAN restrita → desligar *Block private networks* → Apply |
| Bloqueio EDGE → IOT nunca avaliado | a sequência das regras é **global**; os "allow LAN" por defeito tinham seq 1 e 11 | mover os defeitos para 100/110 |
| PC de casa não chega à VLAN 10 | o gateway por defeito (router Vodafone) não conhece `10.10.10.0/24` | **bypass**: rota estática `10.10.10.0/24 via 192.168.1.194` + regras WAN :22/:3000 |
| Ligações pela WAN cortadas | `reply-to` devolve as respostas pelo gateway da WAN e não direto ao PC | desligar `reply-to` nessas regras |
| Traefik instalado apesar de `disable` | YAML `-traefik` (sem espaço) é texto, não item de lista | `- traefik` + `systemctl restart k3s` |
| Logs do Mosquitto cheios de `OpenSSL Error: unexpected eof` | probe TCP no 8883 abre e fecha sem handshake TLS | probe `exec` com `mosquitto_sub` no 1883 |
