# Bateria de testes

| ID | Teste | Estado | Evidência |
|---|---|---|---|
| T1.1 | Bloqueio IPv4 inter-VLAN | ✅ | [evidence/T1.1-ipv4-block](../evidence/T1.1-ipv4-block) |
| T1.2 | Conectividade IPv6 ULA | ✅ | [evidence/T1.2-ipv6-ula](../evidence/T1.2-ipv6-ula) |
| T2.1 | Auto-healing do Mosquitto sem perda de dados | ✅ | [evidence/T2.1-auto-healing](../evidence/T2.1-auto-healing) |
| T3.1 | Ingestão FIWARE só por IPv6 ULA (tcpdump) | ✅ | [evidence/T3.1-tcpdump](../evidence/T3.1-tcpdump) |
| T4.1 | Acesso WAN ao Grafana via VPN (split tunnel) | ✅ | [evidence/T4.1-vpn](../evidence/T4.1-vpn) |
| T4.2 | Resiliência da ponte Azure (store-and-forward) | ✅ | [evidence/T4.2-store-and-forward](../evidence/T4.2-store-and-forward) |

## T1.1 — Bloqueio IPv4 inter-VLAN ✅
- **Onde:** `ct-sensor-fiware` (VLAN 20) → `ping -c3 10.10.10.50` e TCP 8883 por IPv4
- **Resultado:** 100% packet loss, TCP bloqueado · *Live View* da OPNsense: `block` na interface IOT, regra `Bloquear IPv4`

## T1.2 — Conectividade IPv6 ULA ✅
- **Onde:** `ct-sensor-fiware` → `ping -6 -c3 fd00:10::50` e TCP 8883 por IPv6
- **Resultado:** 0% loss, `ttl=63` (um salto, a OPNsense) · porta 8883 aberta

## T2.1 — Auto-healing ✅
```bash
M="-h fd00:10::50 -p 8883 --cafile ca.crt --cert fiware-sensor.crt --key fiware-sensor.key"
mosquitto_pub $M -t teste/persistente -m "antes do delete $(date +%T)" -r -q 1
kubectl -n redsc delete pod -l app=mosquitto
kubectl -n redsc get pods -l app=mosquitto -w
mosquitto_sub $M -t teste/persistente -v -C 1 -W 5
```
- **Resultado:** pod novo `1/1 Running` em ~12 s · `teste/persistente antes do delete 16:06:55` recuperado do PVC.

## T3.1 — Ingestão só IPv6 ✅
- **Onde:** LXC 402 → `tcpdump -ni eth0 'host fd00:10::50 or net 10.10.10.0/24'` durante um `docker restart fiware-mqtt`
- **Resultado:** 72 pacotes `fd00:20::51 ↔ fd00:10::50.8883` (SYN, handshake TLS, dados) · **0 pacotes IPv4** · dados a chegar ao broker

## T4.1 — VPN ✅
- **Onde:** telemóvel em 5G → WireGuard (split tunnel) → `http://10.10.10.50:3000`
- **Resultado:** handshake de `148.69.x.x` (rede móvel) na OPNsense · Grafana com sessão iniciada no telemóvel

## T4.2 — Store-and-forward ✅
- **Onde:** Proxmox → `link_down=1` na `net0` (WAN) da VM 400 durante 3 min, com snapshots de 1 min
- **Resultado:** `WAN DOWN` em 3 s · seq 21–23 guardados no SQLite · `WAN UP` → reenvio em lote em 3 s · no ADX seq 19–25 sem buracos, 1 cópia cada
