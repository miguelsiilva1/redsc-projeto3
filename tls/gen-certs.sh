#!/usr/bin/env bash
# CA própria do projeto + certificado do broker + certificados de cliente (mTLS).
# Saída em ./out/ (ignorado pelo git). A chave da CA nunca sai da máquina onde é gerada.
set -euo pipefail
cd "$(dirname "$0")"; mkdir -p out; cd out

# 1. Autoridade de certificação
openssl genrsa -out ca.key 4096
openssl req -x509 -new -key ca.key -sha256 -days 3650 \
  -subj "/C=PT/O=ISEP REDSC/CN=REDSC P3 CA" -out ca.crt

# 2. Broker — o SAN tem os endereços pelos quais os clientes o contactam
cat > mosquitto.ext <<EXT
basicConstraints=CA:FALSE
keyUsage=digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=IP:fd00:10::50,IP:10.10.10.50,DNS:mosquitto,DNS:mosquitto.redsc.svc.cluster.local
EXT
openssl genrsa -out mosquitto.key 2048
openssl req -new -key mosquitto.key -subj "/C=PT/O=ISEP REDSC/CN=mosquitto" -out mosquitto.csr
openssl x509 -req -in mosquitto.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
  -days 825 -sha256 -extfile mosquitto.ext -out mosquitto.crt

# 3. Clientes — o CN passa a ser o nome de utilizador no Mosquitto (use_identity_as_username)
for c in fiware-sensor azure-bridge; do
  printf "basicConstraints=CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=clientAuth\n" > "$c.ext"
  openssl genrsa -out "$c.key" 2048
  openssl req -new -key "$c.key" -subj "/C=PT/O=ISEP REDSC/CN=$c" -out "$c.csr"
  openssl x509 -req -in "$c.csr" -CA ca.crt -CAkey ca.key -CAcreateserial \
    -days 825 -sha256 -extfile "$c.ext" -out "$c.crt"
done

rm -f ./*.csr ./*.ext
chmod 600 ./*.key
openssl verify -CAfile ca.crt mosquitto.crt fiware-sensor.crt azure-bridge.crt
openssl x509 -in mosquitto.crt -noout -subject -ext subjectAltName
