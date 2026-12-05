# TLS — CA própria e mTLS

```
REDSC P3 CA (RSA 4096, 10 anos)
├── mosquitto      serverAuth · SAN fd00:10::50, 10.10.10.50, mosquitto, mosquitto.redsc.svc.cluster.local
├── fiware-sensor  clientAuth · LXC na VLAN 20
└── azure-bridge   clientAuth · ponte para o Azure IoT Hub
```

`./gen-certs.sh` cria tudo em `out/` (ignorado pelo git).

| Ficheiro | Vai para |
|---|---|
| `ca.crt` | broker e todos os clientes |
| `ca.key` | **fica só na máquina onde foi gerada** |
| `mosquitto.crt/.key` | Secret `mosquitto-certs` no K3s |
| `fiware-sensor.crt/.key` | LXC `ct-sensor-fiware` |
| `azure-bridge.crt/.key` | ponte Azure |

Teste (sem certificado de cliente a ligação tem de cair):

```bash
M="-h fd00:10::50 -p 8883 --cafile ca.crt --cert fiware-sensor.crt --key fiware-sensor.key"
mosquitto_sub $M -t 'teste/#' -v -C 1 & sleep 2
mosquitto_pub $M -t teste/ola -m 'MQTTS por IPv6 OK'; wait
mosquitto_pub -h fd00:10::50 -p 8883 --cafile ca.crt -t teste/ola -m x   # Error: The connection was lost.
```
