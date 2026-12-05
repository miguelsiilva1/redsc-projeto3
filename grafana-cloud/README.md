# grafana-cloud/ — Observabilidade global alimentada pelo Azure (Fase 4)

O dashboard do Grafana Cloud lê **só dados que estão no Azure** — nunca o K3s local.

```
ponte (K3s) ──MQTT/TLS──▶ Azure IoT Hub ──rota "para-adx"──▶ Event Hub "telemetria"
                                          └─rota "builtin"──▶ endpoint interno (monitor-events)
Event Hub ──data connection──▶ ADX (cluster gratuito redsc-p3, BD redsc)
                                  TelemetryRaw ──update policy──▶ Telemetry
Grafana Cloud ──Azure Monitor (App Registration)──▶ Log Analytics law-redsc-p3 ──adx()──▶ ADX
```

## Porque este caminho
| Problema | Solução |
|---|---|
| O cluster **gratuito** do ADX só aceita *data connections* de Event Hubs da própria subscrição (não lê o endpoint interno do IoT Hub) | Event Hubs **Basic** `ehns-redsc-p3-miguel` + rota de mensagens no IoT Hub |
| A fonte de dados *Azure Data Explorer* do Grafana é um **plugin Enterprise** (exige Cloud Pro/Advanced); a conta é **Free** | fonte de dados **Azure Monitor** (nativa, gratuita) + Log Analytics workspace vazio + função `adx()` do KQL, que consulta o ADX a partir do workspace |

## Recursos e permissões
| Recurso | Detalhe |
|---|---|
| App Registration | `grafana-cloud-redsc-p3` (só no tenant do ISEP) |
| Papéis no RG `rg-redsc-p3` | `Reader`, `Log Analytics Reader` |
| Papel no ADX | `.add database redsc viewers ('aadapp=<appId>;<tenant>')` — só leitura |
| Segredo da app | gerado pelo utilizador (`az ad app credential reset …`) e colado direto no Grafana — não está no Git |
| Fonte de dados | **Azure REDSC** (Azure Monitor · App Registration · subscrição Azure for Students) |

## Dashboard
`dashboard-porto-digital.json` — importar em *Dashboards › New › Import* (ajustar o `uid` da fonte de dados).

| Painel | Consulta (resumo) |
|---|---|
| Temperatura (°C) | `weather/temperature`, média por 5 min, uma série por estação |
| Humidade relativa (%) | `weather/relativeHumidity`, média por 5 min |
| Ruído LAeq (dB) | `noise/LAeq`, **média energética** `10·log10(avg(10^(L/10)))` por 15 min |
| PM2.5 (µg/m³) | `airquality/pm25`, média por 15 min |
| Último valor por estação | `arg_max(ts, value)` por estação e medida |
| Leituras no período | `count()` — útil no T4.2 |

Todas as consultas começam por
`adx('https://kvc-16pd7a38tgtc0mq0k9.northeurope.kusto.windows.net/redsc').Telemetry | where $__timeFilter(ts)`.
