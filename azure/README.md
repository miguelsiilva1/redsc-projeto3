# Azure — IoT Hub (Fase 4)

Criado no **Azure Cloud Shell** (Bash, sem conta de armazenamento), subscrição **Azure for Students** (ISEP).

```bash
az config set extension.use_dynamic_install=yes_without_prompt
az provider register -n Microsoft.Devices --wait
az group create -n rg-redsc-p3 -l spaincentral
az iot hub create -n redsc-p3-hub-miguel -g rg-redsc-p3 -l francecentral --sku F1 --partition-count 2
az iot hub device-identity create -n redsc-p3-hub-miguel -d nos-embebidos-porto-01
az iot hub consumer-group create --hub-name redsc-p3-hub-miguel -n adx      # leitor exclusivo para o ADX
```

| Recurso | Valor |
|---|---|
| Resource Group | `rg-redsc-p3` — **spaincentral** |
| IoT Hub | `redsc-p3-hub-miguel` — **F1** (8 000 mensagens/dia, 0,5 KB por mensagem) — **francecentral** |
| Device | `nos-embebidos-porto-01` — autenticação SAS (chave simétrica) |
| Consumer groups | `$Default`, `adx` |

## Porque francecentral e não spaincentral
A subscrição *Azure for Students* tem a política **Allowed resource deployment regions**, que só permite
`francecentral`, `switzerlandnorth`, `belgiumcentral`, `norwayeast` e `germanywestcentral`.
O `az iot hub create -l spaincentral` foi recusado com `RequestDisallowedByAzure` (prints F4-03 e F4-04).
O Resource Group ficou em spaincentral (é só metadado) e o IoT Hub na região permitida mais próxima de Portugal.

## Connection string (segredo — nunca no Git)
Obtida pelo próprio utilizador e colada diretamente num Secret do K3s, sem ficar no histórico da shell:

```bash
# Cloud Shell
az iot hub device-identity connection-string show -n redsc-p3-hub-miguel -d nos-embebidos-porto-01 -o tsv
# shell do Proxmox (o k3s-node é alcançado pelo qemu-guest-agent)
read -s -p "Connection string: " CS; echo
qm guest exec 401 -- k3s kubectl -n redsc create secret generic azure-iothub --from-literal=connection-string="$CS"; unset CS
```

O hostname devolvido é do formato novo `redsc-p3-hub-miguel.device.azure-devices.net`.

## Verificar a chegada das mensagens
```bash
az iot hub monitor-events -n redsc-p3-hub-miguel -d nos-embebidos-porto-01 --props sys anno
```

## Encaminhamento para o ADX (Event Hub)
O cluster **gratuito** do ADX só aceita ligações a Event Hubs da subscrição, por isso:

```bash
az eventhubs namespace create -g rg-redsc-p3 -n ehns-redsc-p3-miguel -l francecentral --sku Basic
az eventhubs eventhub create -g rg-redsc-p3 --namespace-name ehns-redsc-p3-miguel -n telemetria --partition-count 2 --retention-time-in-hours 24 --cleanup-policy Delete
az eventhubs eventhub authorization-rule create -g rg-redsc-p3 --namespace-name ehns-redsc-p3-miguel --eventhub-name telemetria -n iothub-envio --rights Send
EHCS=$(az eventhubs eventhub authorization-rule keys list … --authorization-rule-name iothub-envio --query primaryConnectionString -o tsv)
az iot hub message-endpoint create eventhub --hub-name redsc-p3-hub-miguel -g rg-redsc-p3 --en eh-telemetria --erg rg-redsc-p3 --connection-string "$EHCS"; unset EHCS
az iot hub message-route create --hub-name redsc-p3-hub-miguel -g rg-redsc-p3 --rn para-adx --source DeviceMessages --en eh-telemetria --enabled true --condition true
az iot hub message-route create --hub-name redsc-p3-hub-miguel -g rg-redsc-p3 --rn builtin  --source DeviceMessages --en events       --enabled true --condition true
```

A rota `builtin` é necessária porque, com uma rota própria, as mensagens deixam de ir para o endpoint interno.

| Recurso | Custo |
|---|---|
| IoT Hub F1, ADX free cluster, Log Analytics sem ingestão | 0 |
| Event Hubs **Basic** (1 TU) | pago pelo crédito Azure for Students (~10 % por mês) — **apagar depois da avaliação** |

Limpeza no fim: `az group delete -n rg-redsc-p3` (apaga tudo de uma vez).

## Azure Data Explorer
Cluster gratuito `redsc-p3` (`kvc-16pd7a38tgtc0mq0k9.northeurope`), base de dados `redsc`. Tabelas, mapping e update policy em
[`bridge/adx/`](../bridge/adx). Ligação de dados criada no assistente *Obter dados › Hubs de Eventos* com o mapping existente
`TelemetryRawMapping` (não deixar o assistente criar outro — propunha uma coluna `seq_1`).
