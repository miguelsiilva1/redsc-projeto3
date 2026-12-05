# K3s — nó `k3s-node` (VM 401, VLAN 10)

| | |
|---|---|
| Versão | K3s v1.37.2+k3s1 · Ubuntu 22.04 (cloud-init) |
| Nó | `10.10.10.50` · `fd00:10::50` |
| Pods | `10.42.0.0/16` · `fd42::/56` |
| Services | `10.43.0.0/16` · `fd43::/112` |
| Namespace | `redsc` |

## 1. Instalação (dual-stack)

```bash
sudo mkdir -p /etc/rancher/k3s
sudo cp install/config.yaml /etc/rancher/k3s/config.yaml
curl -sfL https://get.k3s.io | sh -
kubectl get node k3s-node -o jsonpath='{.spec.podCIDRs}{"\n"}'   # ["10.42.0.0/24","fd42::/64"]
```

## 2. Secrets (não versionados)

```bash
kubectl create namespace redsc

# Certificados do broker — gerados por tls/gen-certs.sh
kubectl -n redsc create secret generic mosquitto-certs \
  --from-file=ca.crt=out/ca.crt \
  --from-file=server.crt=out/mosquitto.crt \
  --from-file=server.key=out/mosquitto.key

# Password do admin do Grafana (não fica no histórico da shell)
read -s -p "Password admin do Grafana: " GPW; echo
kubectl -n redsc create secret generic grafana-admin --from-literal=password="$GPW"; unset GPW
```

## 3. Aplicar

```bash
kubectl apply -k .
kubectl -n redsc get pods,pvc,svc -o wide
```

| Componente | Exposição | Persistência | Probes |
|---|---|---|---|
| Mosquitto | `[fd00:10::50]:8883` (mTLS) · `1883` só ClusterIP | PVC 1 Gi | exec `mosquitto_sub $SYS/broker/uptime` |
| Grafana | `http://10.10.10.50:3000` | PVC 1 Gi | HTTP `/api/health` |
