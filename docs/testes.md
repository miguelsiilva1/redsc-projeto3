# Bateria de testes

| ID | Teste | Estado | Evidência |
|---|---|---|---|
| T1.1 | Bloqueio IPv4 inter-VLAN | ⬜ Fase 3 | [evidence/T1.1-ipv4-block](../evidence/T1.1-ipv4-block) |
| T1.2 | Conectividade IPv6 ULA | ⬜ Fase 3 | [evidence/T1.2-ipv6-ula](../evidence/T1.2-ipv6-ula) |
| T2.1 | Auto-healing do Mosquitto sem perda de dados | ✅ | [evidence/T2.1-auto-healing](../evidence/T2.1-auto-healing) |
| T3.1 | Ingestão FIWARE só por IPv6 ULA (tcpdump) | ⬜ Fase 3 | [evidence/T3.1-tcpdump](../evidence/T3.1-tcpdump) |
| T4.1 | Acesso WAN ao Grafana via VPN (split tunnel) | ⬜ Fase 4 | [evidence/T4.1-vpn](../evidence/T4.1-vpn) |
| T4.2 | Resiliência da ponte Azure (store-and-forward) | ⬜ Fase 4 | [evidence/T4.2-store-and-forward](../evidence/T4.2-store-and-forward) |

## T1.1 — Bloqueio IPv4 inter-VLAN
- **Onde:** `ct-sensor-fiware` (VLAN 20) → `ping -c 4 10.10.10.50`
- **Esperado:** 100% packet loss · entrada `Bloquear IPv4` no *Live View* da OPNsense

## T1.2 — Conectividade IPv6 ULA
- **Onde:** `ct-sensor-fiware` → `ping -6 -c 4 fd00:10::50` · `traceroute -6 fd00:10::50`
- **Esperado:** 0% loss · primeiro salto `fd00:20::1`

## T2.1 — Auto-healing ✅
```bash
M="-h fd00:10::50 -p 8883 --cafile ca.crt --cert fiware-sensor.crt --key fiware-sensor.key"
mosquitto_pub $M -t teste/persistente -m "antes do delete $(date +%T)" -r -q 1
kubectl -n redsc delete pod -l app=mosquitto
kubectl -n redsc get pods -l app=mosquitto -w
mosquitto_sub $M -t teste/persistente -v -C 1 -W 5
```
- **Resultado:** pod novo `1/1 Running` em ~12 s · `teste/persistente antes do delete 16:06:55` recuperado do PVC.

## T3.1 — Ingestão só IPv6
- **Onde:** `k3s-node` → `sudo tcpdump -ni eth0 port 8883 -w t31.pcap`
- **Esperado:** só `fd00:20::51 ↔ fd00:10::50`, handshake TLS, nenhum IPv4 entre VLANs

## T4.1 — VPN
- **Onde:** Mac fora de casa → WireGuard (split tunnel) → `http://10.10.10.50:3000`

## T4.2 — Store-and-forward
- **Onde:** Proxmox → `link_down=1` na WAN da OPNsense durante 3 min → buffer cresce → reenvio em lote
