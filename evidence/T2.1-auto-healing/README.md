# T2.1 — Auto-healing do Mosquitto sem perda de dados ✅

1. `mosquitto_pub -r -q 1` → mensagem retida guardada no PVC
2. `kubectl -n redsc delete pod -l app=mosquitto`
3. Pod novo `1/1 Running` em ~12 s (Deployment)
4. `mosquitto_sub` devolve `teste/persistente antes do delete 16:06:55`

![T2.1](F2-10%20T2.1%20auto-healing%20Mosquitto%20sem%20perda%20de%20dados.png)
