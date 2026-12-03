# Silo Sense — Detector de Anomalia de Silo

Sistema IoT acadêmico para acompanhar as condições de um silo experimental e
identificar leituras que possam indicar autoaquecimento ou outras anomalias.
O protótipo usa um ESP32, sensores de temperatura e umidade, MQTT, uma API
Python, armazenamento SQLite e um dashboard web.

## Arquitetura e fluxo de dados

```text
DS18B20 + DHT11
      │ leituras concorrentes (FreeRTOS)
      ▼
ESP32 ── Wi-Fi / MQTT: silo/dados ──► Mosquitto ──► FastAPI / Python / Paho
                                                       ├── regras determinísticas
                                                       ├── Isolation Forest (scikit-learn)
                                                       └── SQLite persistente
                                                            │ HTTP / JSON
                                                            ▼
                                                   React / TypeScript / Vite

FastAPI ── publica alertas MQTT em silo/alerta ──► consumidores MQTT
```

O dashboard atual consulta a API HTTP periodicamente; não assina o tópico
`silo/alerta` diretamente.

## Estrutura do repositório

```text
.
├── README.md
├── docs/                 # Documentação e relatório técnico
├── applications/
│   ├── docker-compose.yml
│   ├── backend/api/       # FastAPI, SQLite e Isolation Forest
│   ├── backend/mosquitto/ # Configuração do broker
│   └── frontend/          # React, TypeScript e Vite
├── esp32-esp8266/         # Projeto PlatformIO do ESP32
└── schematics/            # Esquemático e fotos do protótipo
```

## Pré-requisitos

- Docker Desktop com Docker Compose.
- Git para clonar o repositório.
- Node.js e npm, somente para desenvolvimento local do front-end.
- VS Code com PlatformIO ou PlatformIO Core para compilar/gravar o ESP32.
- ESP32 DevKit V1 e sensores DS18B20 e DHT11 conectados conforme o esquemático.

## Executar o sistema com Docker Compose

Na raiz do repositório:

```bash
docker compose -f applications/docker-compose.yml up --build -d
docker compose -f applications/docker-compose.yml ps
```

Endereços locais:

- Dashboard: <http://localhost:8443>
- API/saúde: <http://localhost:3001/api/health>
- Mosquitto: MQTT TCP na porta `1883`

Os dados e o modelo treinado são armazenados no volume Docker
`telemetry-data`. Para parar os serviços sem apagar o banco:

```bash
docker compose -f applications/docker-compose.yml down
```

Não acrescente `-v` se quiser preservar o volume.

## Testar MQTT

Em um terminal, acompanhe alertas:

```bash
docker compose -f applications/docker-compose.yml exec -T mosquitto \
  mosquitto_sub -h localhost -t silo/alerta
```

Em outro terminal, publique uma leitura completa no tópico `silo/dados`:

```bash
docker compose -f applications/docker-compose.yml exec -T mosquitto \
  mosquitto_pub -h localhost -t silo/dados \
  -m '{"temp_grao":29.4,"temp_ar":25.0,"umid_ar":60,"gas_raw":150}'
```

Confirme o registro persistido:

```bash
curl http://localhost:3001/api/readings/latest
```

O ESP32 publica em `silo/dados`; o backend assina esse tópico, persiste
leituras válidas e publica classificações de alerta em `silo/alerta`.

## Endpoints da API HTTP

| Método | Endpoint | Descrição |
| --- | --- | --- |
| `GET` | `/api/health` | Estado da API, conexão MQTT e banco de dados |
| `GET` | `/api/readings/latest` | Leitura mais recente ou `null` |
| `GET` | `/api/readings/recent?limit=12` | Leituras recentes (limite de 1 a 100) |
| `GET` | `/api/readings?hours=24&points=300` | Histórico filtrado por período |
| `POST` | `/api/ai/train` | Treina Isolation Forest; requer pelo menos 20 leituras |

## Executar o front-end localmente

Com API e broker em execução pelo Compose, em outro terminal:

```bash
cd applications/frontend
npm ci
npm run dev
```

Abra <http://localhost:8443>. Para verificar o build de produção e os tipos:

```bash
npm run build
npm exec tsc -- --noEmit
```

O Vite encaminha `/api` para `http://127.0.0.1:3001` no modo local. Dentro do
Compose, o proxy usa o serviço `api`.

## Configurar, compilar e gravar o firmware

1. Abra `esp32-esp8266/` como projeto PlatformIO.
2. Copie `src/secrets.h.example` para `src/secrets.h` e informe SSID, senha e
   endereço IPv4 local do computador que executa o broker. `secrets.h` é
   ignorado pelo Git; não publique credenciais.
3. Confirme a fiação: DS18B20 no GPIO 4 (com resistor pull-up de 5,1 kΩ entre
   DATA e 3,3 V) e DHT11 no GPIO 15.
4. Compile e grave usando os botões **Build** e **Upload** do PlatformIO. Com
   o PlatformIO Core instalado, os comandos equivalentes são:

```bash
cd esp32-esp8266
pio run
pio run --target upload
pio device monitor --baud 115200
```

O broker precisa aceitar conexões da rede local na porta `1883`, e computador
e ESP32 devem estar na mesma rede Wi-Fi. Use o IP da máquina host em
`MQTT_SERVER`, não `localhost` nem o IP interno do container.

## Documentação e entrega

- [Guia de execução e arquitetura](docs/README.md)
- [Relatório técnico SBC/CSBC](docs/Projeto_Embarcados_Grupo1.tex)

O apêndice do artigo é carregado diretamente dos arquivos-fonte atuais quando
o documento LaTeX é compilado a partir de `docs/`. Revise as evidências de teste
e complete os dados de autoria exigidos pela disciplina antes da submissão.
