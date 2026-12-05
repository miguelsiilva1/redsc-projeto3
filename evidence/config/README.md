# Evidências de configuração

| Ficheiro | Mostra |
|---|---|
| F1-01 | Interfaces e IPs na consola da OPNsense |
| F1-02 | Regra de gestão na WAN |
| F1-03 / F1-04 | Regras da VLAN 20 (IOT) e da VLAN 10 (EDGE) |
| F1-05 | Hostname, fuso horário e DNS |
| F1-06 | Split DNS no Unbound |
| F1-07 | Aliases |
| F1-08 | Live View: ping bloqueado, gestão permitida |
| F2-01 | SSH ao k3s-node pela rota estática (bypass) |
| F2-02 | IPs, rota IPv6, internet e DNS no k3s-node |
| F2-03 | K3s em dual-stack (`podCIDRs`) |
| F2-04 | CA própria e certificados TLS |
| F2-05 | Mosquitto com PVC e Service dual-stack |
| F2-06 | Probes MQTT ao nível da aplicação |
| F2-07 | MQTTS por IPv6 com mTLS (e recusa sem certificado) |
| F2-08 / F2-09 | Grafana saudável e acessível a partir da torre |
| F3-02 | Emulador FIWARE ligado ao broker por MQTTS em IPv6 (`docker logs fiware-mqtt`) |
| F4-03 / F4-04 | Azure: spaincentral recusada pela política; regiões permitidas |
| F4-05 / F4-06 | IoT Hub F1, device, consumer group; telemetria a chegar (`monitor-events`) |
| F4-07 / F4-08 / F4-09 | ADX: tabelas e update policy; ligação ao Event Hub; dados na tabela `Telemetry` |
| F4-10 / F4-11 | Grafana Cloud: fonte Azure Monitor ligada; dashboard Porto Digital |
