#set page(
  paper: "a4",
  margin: (top: 3cm, bottom: 2.5cm, left: 3cm, right: 3cm),
)

// Define aqui os teus dados
#let report-title = "Relatório 3 de REDSC"
#let candidate-name = "Miguel Ângelo Ricardo Silva - 1241131"
#let degree-code = "LETI"
#let degree-name = "Licenciatura em Engenharia de Telecomunicações e Informática"
#let report-date = "Dezembro, 2026"
#set text(lang: "pt")

// --- INÍCIO DA CAPA ---
#align(center)[
  // 1. Cabeçalho Superior
  #smallcaps(text(size: 11pt)[Politécnico do Porto]) \
  #v(2pt)
  #smallcaps(text(size: 14pt, weight: "medium")[Instituto Superior de Engenharia do Porto])
  #v(4pt)
  #line(length: 100%, stroke: 0.6pt)

  #v(1fr)

  // 2. Título do Relatório
  #text(size: 20pt, weight: "bold")[#report-title]
  #v(6pt)
  #text(size: 12pt)[Infraestruturas de Redes Virtuais Híbridas]

  #v(1fr)

  // 3. Nome do Candidato
  #text(size: 14pt, weight: "bold")[#candidate-name]

  #v(1fr)

  // 4. Divisória com o Curso
  #grid(
    columns: (1fr, auto, 1fr),
    align: (center, center, center),
    line(length: 90%, stroke: 0.6pt),
    [#h(8pt) #degree-code #h(8pt)],
    line(length: 90%, stroke: 0.6pt)
  )
  #v(4pt)
  #text(size: 10.5pt)[#degree-name]

  #v(1fr)

  // 5. Logótipo do ISEP
  #image("isep_logo.png", width: 4.5cm)

  #v(1.5cm)

  // 6. Rodapé do Departamento e Data
  #smallcaps(text(size: 10pt)[Departamento de Engenharia Eletrotécnica]) \
  #v(2pt)
  #text(size: 10.5pt)[Instituto Superior de Engenharia do Porto]

  #v(1.5cm)
  #text(size: 10.5pt)[#report-date]
]
// --- FIM DA CAPA ---

#pagebreak()

// ==========================================================================================
// CONFIGURAÇÕES DO CORPO DO DOCUMENTO
// ==========================================================================================

// Ativa a numeração automática dos títulos (1., 1.1., etc.)
#set heading(numbering: "1.1")

// Reinicia a contagem de páginas para começar em 1 após a capa
#counter(page).update(1)
#set page(numbering: "1")

// ==========================================================================================
// ÍNDICE (Table of Contents)
// ==========================================================================================

#outline(
  title: [Índice],
  depth: 3,
  indent: auto
)

#pagebreak()

// ==========================================================================================
// CONTEÚDO DO RELATÓRIO
// ==========================================================================================

= Arquitetura
O projeto foi feito no Nível A e corre no Proxmox VE de casa (aninhado no VMware Workstation), no pool `REDSC-P3`. A OPNsense (VM 400) separa a VLAN 10 (Edge, com o K3s) da VLAN 20 (IoT, com o sensor). Entre VLANs o IPv4 está bloqueado e só passa IPv6 ULA para o broker. O código, os manifestos YAML, o backup da OPNsense e as evidências estão no repositório privado `miguelsiilva1/redsc-projeto3`.

#figure(
  table(
    columns: (auto, auto, auto, auto),
    align: (left, left, left, left),
    inset: 5pt,
    [*Rede*], [*IPv4*], [*IPv6 ULA*], [*Equipamentos*],
    [WAN (casa)], [`192.168.1.0/24`], [—], [OPNsense `.194` (DHCP)],
    [VLAN 10 · Edge], [`10.10.10.0/24`], [`fd00:10::/64`], [k3s-node `.50` · `::50`],
    [VLAN 20 · IoT], [`10.20.20.0/24`], [`fd00:20::/64`], [LXC sensor `.51` · `::51`],
    [VPN WireGuard], [`10.99.0.0/24`], [`fd00:99::/64`], [telemóvel `.2` · `::2`],
  ),
  caption: [Plano de endereçamento. A OPNsense é o gateway `.1` / `::1` de cada VLAN.]
) <tab:enderecamento>

= Fase 1 · Rede e OPNsense

#figure(
  image("F1-01.jpg", width: 90%),
  caption: [Consola da OPNsense: LAN (EDGE) na `vtnet1_vlan10` com `10.10.10.1/24` e `fd00:10::1/64`, OPT1 (IOT) na `vtnet1_vlan20` com `10.20.20.1/24` e `fd00:20::1/64`, e WAN por DHCP (`192.168.1.194`). As VLANs passam pela ponte `vmbr2` (VLAN-aware, sem placa física).]
) <fig:f1-01>

#figure(
  image("F1-05.jpg", width: 85%),
  caption: [Hostname `opnsense-p3`, domínio `redsc.home.arpa`, fuso horário de Lisboa e servidores DNS.]
) <fig:f1-05>

#figure(
  image("F1-06.jpg", width: 100%),
  caption: [_Split DNS_ no Unbound: `isep.ipp.pt` vai para o DNS do ISEP (`193.136.60.10`) e o resto para `8.8.8.8`.]
) <fig:f1-06>

#figure(
  image("F1-07.jpg", width: 100%),
  caption: [Aliases usados nas regras: `K3S_NODE` (`10.10.10.50`, `fd00:10::50`) e `RFC1918` (redes privadas). Mais tarde juntou-se `VPN_CLIENTES` para a VPN.]
) <fig:f1-07>

#figure(
  image("F1-03.jpg", width: 100%),
  caption: [Regras da VLAN 20 (IoT): IPv4 para a Edge bloqueado; para o k3s-node só passa ICMPv6 e MQTTS (TCP 8883) por IPv6; o resto do IPv6 para a Edge é bloqueado; DNS e internet permitidos.]
) <fig:f1-03>

#figure(
  image("F1-04.jpg", width: 100%),
  caption: [Regras da VLAN 10 (Edge): IPv4 para a VLAN 20 bloqueado.]
) <fig:f1-04>

#figure(
  image("F1-02.jpg", width: 100%),
  caption: [Regras da WAN: gestão da OPNsense (HTTPS) a partir da rede de casa.]
) <fig:f1-02>

#figure(
  image("F1-08.jpg", width: 100%),
  caption: [_Live View_ da firewall: a gestão (HTTPS) é permitida e o resto do tráfego vindo da WAN é bloqueado pela regra por omissão.]
) <fig:f1-08>

= Fase 2 · K3s na VLAN 10

#figure(
  image("F2-01.jpg", width: 85%),
  caption: [SSH da torre ao k3s-node através de uma rota estática (`route -p add 10.10.10.0 mask 255.255.255.0 192.168.1.194`) e de regras na WAN com _reply-to_ desativado, sem NAT. O ping da torre falha porque na WAN só estão abertos o SSH e o Grafana.]
) <fig:f2-01>

#figure(
  image("F2-02.jpg", width: 75%),
  caption: [k3s-node (VM 401, cloud-init): `10.10.10.50/24` e `fd00:10::50/64`, rota IPv6 por `fd00:10::1`, internet e DNS a funcionar.]
) <fig:f2-02>

#figure(
  image("F2-03.jpg", width: 85%),
  caption: [K3s instalado em _dual-stack_ (pods `10.42.0.0/16` + `fd42::/56`, serviços `10.43.0.0/16` + `fd43::/112`), sem Traefik.]
) <fig:f2-03>

#figure(
  image("F2-04.jpg", width: 80%),
  caption: [CA própria e certificados TLS: broker com SAN `fd00:10::50` e nomes do serviço; clientes `fiware-sensor` e `azure-bridge`.]
) <fig:f2-04>

#figure(
  image("F2-05.jpg", width: 80%),
  caption: [Mosquitto com PVC (`local-path`) e Service LoadBalancer _dual-stack_ (IPv6 primeiro) na porta 8883.]
) <fig:f2-05>

#figure(
  image("F2-06.jpg", width: 75%),
  caption: [_Liveness_ e _readiness probes_ ao nível da aplicação: subscrição a `$SYS/broker/uptime`.]
) <fig:f2-06>

#figure(
  image("F2-07.jpg", width: 75%),
  caption: [Teste MQTTS por IPv6 com mTLS (`require_certificate`): com certificado publica e recebe; sem certificado a ligação é recusada.]
) <fig:f2-07>

#figure(
  image("F2-08.jpg", width: 75%),
  caption: [Grafana com PVC, password num Secret e `/api/health` OK.]
) <fig:f2-08>

#figure(
  image("F2-09.jpg", width: 100%),
  caption: [Grafana acessível a partir da torre em `http://10.10.10.50:3000`.]
) <fig:f2-09>

= Fase 3 · Sensor FIWARE na VLAN 20
O sensor corre num LXC não privilegiado (CT 402, `nesting=1`, `keyctl=1`) com Docker, na VLAN 20 (`10.20.20.51`, `fd00:20::51`). O emulador do docente foi adaptado com variáveis de ambiente (`MQTT_HOST`, `MQTT_PORT`) e TLS com o certificado `fiware-sensor`. Usa `network_mode: host` para sair com o IPv6 ULA real do contentor.

#figure(
  image("F3-02.jpg", width: 100%),
  caption: [Emulador FIWARE ligado ao broker em `[fd00:10::50]:8883` por MQTTS, a ler as estações de ruído e qualidade do ar do Porto Digital.]
) <fig:f3-02>

= Fase 4 · VPN e cloud

== VPN WireGuard
Instância `wg-redsc` na OPNsense (UDP 51820, túnel `10.99.0.1/24`, `fd00:99::1/64`) com o peer do telemóvel criado no _Peer generator_ (QR code). É _split tunnel_: `AllowedIPs = 10.10.10.0/24, fd00:10::/64`. O router de casa reencaminha UDP 51820 para a OPNsense. Pela VPN só se chega ao Grafana (TCP 3000) e ao ping do k3s-node. O teste está em @fig:t41a e @fig:t41b.

== Azure IoT Hub

#figure(
  image("F4-03.jpg", width: 100%),
  caption: [A subscrição _Azure for Students_ recusa recursos em `spaincentral` (`RequestDisallowedByAzure`).]
) <fig:f4-03>

#figure(
  image("F4-04.jpg", width: 75%),
  caption: [Regiões permitidas pela política. O IoT Hub foi criado em `francecentral`, a mais próxima; o Resource Group ficou em `spaincentral`.]
) <fig:f4-04>

#figure(
  image("F4-05.jpg", width: 100%),
  caption: [IoT Hub `redsc-p3-hub-miguel` (F1), dispositivo `nos-embebidos-porto-01` (SAS) e _consumer group_ `adx`.]
) <fig:f4-05>

#figure(
  image("F4-06.jpg", width: 100%),
  caption: [Telemetria a chegar ao IoT Hub (`az iot hub monitor-events`): JSON com `content_type: application/json` e leituras reais do Porto Digital.]
) <fig:f4-06>

A ponte Python corre no K3s e liga-se ao Mosquitto por mTLS (certificado `azure-bridge`). Para caber na quota do F1 (8 000 mensagens/dia), junta as leituras e envia um resumo de 5 em 5 minutos (≈ 3 700 _chunks_/dia no pior caso). Cada resumo é gravado primeiro num _buffer_ SQLite no PVC e só é apagado depois de o IoT Hub confirmar a receção (_store-and-forward_).

== Azure Data Explorer
O cluster gratuito do ADX só aceita ligações a Event Hubs da subscrição, por isso o IoT Hub encaminha as mensagens para um Event Hub Basic (rota `para-adx`), mantendo também a rota `builtin`.

#figure(
  image("F4-07.jpg", width: 100%),
  caption: [Base de dados `redsc`: tabela `TelemetryRaw`, mapeamento JSON e _update policy_ que expande cada mensagem para a tabela `Telemetry` (uma linha por valor).]
) <fig:f4-07>

#figure(
  image("F4-08.jpg", width: 100%),
  caption: [Ligação de dados do Event Hub `telemetria` à tabela `TelemetryRaw`.]
) <fig:f4-08>

#figure(
  image("F4-09.jpg", width: 100%),
  caption: [Leituras FIWARE na tabela `Telemetry`: temperatura, humidade, PM2.5, PM10 e NO₂ por estação.]
) <fig:f4-09>

== Grafana Cloud
O plugin _Azure Data Explorer_ do Grafana é Enterprise (só nos planos pagos). Por isso o Grafana Cloud usa a fonte de dados nativa _Azure Monitor_, com uma App Registration só de leitura, e consulta o ADX através de um Log Analytics workspace vazio com a função `adx()`. Os dados vêm só do Azure.

#figure(
  image("F4-10.jpg", width: 90%),
  caption: [Fonte de dados _Azure Monitor_ ligada com sucesso.]
) <fig:f4-10>

#figure(
  image("F4-11.jpg", width: 100%),
  caption: [Dashboard _REDSC P3 · Porto Digital (Azure)_: temperatura, humidade, ruído LAeq (média energética), PM2.5 e último valor por estação.]
) <fig:f4-11>

= Bateria de testes

#figure(
  table(
    columns: (auto, 1fr, auto, auto),
    align: (center, left, left, center),
    inset: 5pt,
    [*ID*], [*Teste*], [*Evidência*], [*Resultado*],
    [T1.1], [Bloqueio IPv4 inter-VLAN], [@fig:t11a, @fig:t11b], [PASS],
    [T1.2], [Conectividade IPv6 ULA], [@fig:t11a], [PASS],
    [T2.1], [_Auto-healing_ do Mosquitto], [@fig:t21], [PASS],
    [T3.1], [Ingestão FIWARE só por IPv6 ULA], [@fig:t31a, @fig:t31b], [PASS],
    [T4.1], [Acesso WAN ao Grafana via VPN], [@fig:t41a, @fig:t41b], [PASS],
    [T4.2], [Resiliência da ponte Azure], [@fig:t42a, @fig:t42b, @fig:t42c], [PASS],
  ),
  caption: [Resumo da bateria de testes.]
) <tab:testes>

== T1.1 e T1.2 · Isolamento IPv4 e IPv6 ULA

#figure(
  image("F3-01.jpg", width: 100%),
  caption: [A partir do LXC (VLAN 20): IPv4 para `10.10.10.50` com 100 % de perdas e TCP 8883 bloqueado (T1.1); IPv6 para `fd00:10::50` sem perdas, `ttl=63` (passa pela OPNsense) e TCP 8883 aberto (T1.2).]
) <fig:t11a>

#figure(
  image("F3-05.jpg", width: 100%),
  caption: [_Live View_ da OPNsense: ICMP e TCP 8883 de `10.20.20.51` para `10.10.10.50` bloqueados pela regra _Bloquear IPv4_ (T1.1).]
) <fig:t11b>

== T2.1 · _Auto-healing_ do Mosquitto

#figure(
  image("F2-10.jpg", width: 85%),
  caption: [`kubectl delete pod` no Mosquitto: o Deployment cria um pod novo em segundos e a mensagem _retained_ publicada antes continua disponível (PVC).]
) <fig:t21>

== T3.1 · Ingestão FIWARE só por IPv6 ULA

#figure(
  image("F3-03.jpg", width: 100%),
  caption: [`tcpdump` no LXC durante um reinício do emulador: ligação, _handshake_ TLS e dados, só entre `fd00:20::51` e `fd00:10::50.8883`. 72 pacotes IPv6 e 0 IPv4.]
) <fig:t31a>

#figure(
  image("F3-04.jpg", width: 100%),
  caption: [No k3s-node, `mosquitto_sub -t 'fiware/#'` recebe os dados do Porto Digital.]
) <fig:t31b>

== T4.1 · Acesso WAN via VPN

#figure(
  image("F4-01.jpg", width: 100%),
  caption: [OPNsense › WireGuard › Status: _handshake_ recente do peer `telemovel-miguel` a partir de um IP da rede móvel.]
) <fig:t41a>

#figure(
  image("F4-02.jpg", width: 35%),
  caption: [Telemóvel em 5G (Wi-Fi desligado) com o Grafana aberto em `http://10.10.10.50:3000` através do túnel.]
) <fig:t41b>

== T4.2 · Resiliência da ponte Azure

#figure(
  image("F4-12.jpg", width: 100%),
  caption: [WAN da OPNsense cortada durante 3 minutos no Proxmox (`link_down=1` na `net0` da VM 400).]
) <fig:t42a>

#figure(
  image("F4-13.jpg", width: 100%),
  caption: [Logs da ponte: `WAN DOWN` em 3 s, resumos `seq` 21 a 23 guardados no _buffer_, `WAN UP` e reenvio em lote das 3 mensagens em 3 s.]
) <fig:t42b>

#figure(
  image("F4-14.jpg", width: 100%),
  caption: [No ADX, `seq` 19 a 25 estão todos presentes, uma cópia cada. Os resumos do corte chegaram juntos com 3, 2 e 1 minuto de atraso: sem perdas.]
) <fig:t42c>

= Repositório GitHub
O repositório privado `miguelsiilva1/redsc-projeto3` contém:
- `opnsense/`: backup da configuração sem segredos (`config-backup.xml`), regras e WireGuard;
- `k3s/`: manifestos YAML do Mosquitto e do Grafana (`kubectl apply -k`);
- `sensor/` e `bridge/`: código Python, Dockerfile, manifestos e consultas KQL;
- `proxmox/`, `tls/`, `azure/`, `grafana-cloud/`: configuração de cada componente;
- `docs/` e `evidence/`: endereçamento, decisões, testes e estas prints.

Os segredos (chaves privadas, _connection strings_ e passwords) ficam de fora pelo `.gitignore` e foram guardados em Secrets do K3s.
