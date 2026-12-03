# Documentação do Silo Sense

Este guia reúne a visão do projeto, configuração, inicialização, testes e
explicação de cada tecnologia usada no monitoramento do silo.

O artigo técnico e seu apêndice de código-fonte estão em
[`Projeto_Embarcados_Grupo1.tex`](Projeto_Embarcados_Grupo1.tex). Compile-o a
partir desta pasta com uma distribuição LaTeX instalada:

```bash
pdflatex -interaction=nonstopmode Projeto_Embarcados_Grupo1.tex
pdflatex -interaction=nonstopmode Projeto_Embarcados_Grupo1.tex
```

## Índice

- [Visão geral](#visão-geral)
- [Arquitetura e fluxo dos dados](#arquitetura-e-fluxo-dos-dados)
- [Tecnologias e responsabilidades](#tecnologias-e-responsabilidades)
- [Pré-requisitos](#pré-requisitos)
- [Executar o backend](#executar-o-backend)
- [Enviar uma leitura MQTT de teste](#enviar-uma-leitura-mqtt-de-teste)
- [Formato das mensagens MQTT](#formato-das-mensagens-mqtt)
- [API HTTP](#api-http)
- [Banco de dados e persistência](#banco-de-dados-e-persistência)
- [ESP32 e sensores](#esp32-e-sensores)
- [Desenvolvimento e testes](#desenvolvimento-e-testes)
- [Solução de problemas](#solução-de-problemas)
- [Estrutura do repositório](#estrutura-do-repositório)

## Visão geral

O ESP32 coleta temperatura dos grãos, temperatura do ar e umidade. As leituras
são publicadas por MQTT, persistidas no SQLite e apresentadas pelo painel web.

O sistema usa o tópico MQTT `silo/dados`. O broker Mosquitto escuta na porta
`1883`; a API HTTP usa a porta `3001`; o painel web usa a porta `8443`.

## Arquitetura e fluxo dos dados

```text
DS18B20 e DHT11
      │ leituras
      ▼
ESP32 ── MQTT / silo/dados ──► Mosquitto
                                    │
                                    ▼
                             API Python / Paho
                                    │
                                    ▼
                             SQLite / volume Docker
                                    │ HTTP / JSON
                                    ▼
                             Painel React / Vite
```

1. As tarefas FreeRTOS no firmware leem os sensores.
2. O ESP32 publica mensagens JSON no broker Mosquitto pelo Wi-Fi.
3. A API assina `silo/dados`, valida os campos e grava cada leitura.
4. O painel consulta a API e atualiza os valores, gráficos e histórico.

O front-end não se conecta diretamente ao broker nem ao arquivo SQLite; usa a
API HTTP. Node-RED é opcional e pode ser usado para observar mensagens ou montar
fluxos de automação.

## Tecnologias e responsabilidades

| Tecnologia | Responsabilidade |
| --- | --- |
| ESP32, Arduino e FreeRTOS | Leitura dos sensores e tarefas de comunicação |
| DS18B20 | Temperatura dos grãos |
| DHT11 | Temperatura e umidade do ar |
| `OneWire` e `DallasTemperature` | Comunicação e leitura do DS18B20 |
| `DHT` | Leitura do sensor DHT11 |
| `PubSubClient` | Publicação MQTT pelo ESP32 |
| MQTT | Protocolo leve para troca de mensagens |
| Mosquitto | Broker que recebe e distribui as mensagens MQTT |
| Python e Paho MQTT | Consumidor MQTT e servidor HTTP da API |
| SQLite | Armazenamento local das leituras |
| React e TypeScript | Interface e atualização do painel |
| Vite | Servidor de desenvolvimento, build e proxy `/api` |
| Docker Compose | Configuração e execução dos containers |
| Node-RED | Ferramenta opcional de fluxos e inspeção MQTT |

## Pré-requisitos

- Docker Desktop aberto e funcionando.
- Git Bash (incluído no Git for Windows).
- ESP32 configurado no PlatformIO, se for usar sensores reais.
- ESP32 e computador conectados à mesma rede local para comunicar com o broker.

## Executar o backend

Os comandos abaixo são para o **Git Bash**, aberto na raiz do repositório.
Inicie a API e o broker MQTT:

```bash
docker compose -f applications/docker-compose.yml up --build -d
```

Confira a API em <http://localhost:3001/api/health> e veja o estado dos
serviços:

```bash
docker compose -f applications/docker-compose.yml ps
docker compose -f applications/docker-compose.yml logs -f api mosquitto
```

O Compose também inicia o painel web. Para parar os serviços sem apagar os
dados SQLite:

```bash
docker compose -f applications/docker-compose.yml down
```

Não acrescente `-v`: essa opção remove os volumes persistidos.

## Enviar uma leitura MQTT de teste

```bash
docker compose -f applications/docker-compose.yml exec -T mosquitto \
  mosquitto_pub -h localhost -t silo/dados \
  -m '{"temp_grao":30,"temp_ar":25,"umid_ar":57}'
```

Confirme que a mensagem foi gravada:

```bash
curl http://localhost:3001/api/readings/latest
```

Para acompanhar os serviços em tempo real:

```bash
docker compose -f applications/docker-compose.yml logs -f api mosquitto
```

Use `Ctrl+C` para sair da visualização dos logs.

## Formato das mensagens MQTT

- **Broker**: Mosquitto, porta `1883`.
- **Tópico de leitura**: `silo/dados`.
- **Tópico de alerta**: `silo/alerta`.
- **Payload**: objeto JSON UTF-8 com os campos obrigatórios abaixo.

```json
{"temp_grao":29.4,"temp_ar":25.0,"umid_ar":60,"gas_raw":150}
```

| Campo | Tipo | Significado |
| --- | --- | --- |
| `temp_grao` | número | Temperatura dos grãos, entre -5 e 85 °C |
| `temp_ar` | número | Temperatura do ar, entre -5 e 60 °C |
| `umid_ar` | número | Umidade relativa, entre 0 e 100% |
| `gas_raw` | inteiro ou ausente | Leitura bruta do sensor de gás; padrão `0` |

A API calcula `diferenca` como `temp_grao - temp_ar`. Mensagens JSON inválidas,
incompletas ou com valores fora dos limites são ignoradas. Leituras válidas são
classificadas e publicadas no SQLite; classificações diferentes de `NORMAL`
também geram uma mensagem em `silo/alerta`.

## API HTTP

As respostas são JSON. Endpoints disponíveis:

| Método e rota | Resultado |
| --- | --- |
| `GET /api/health` | Estado da API, conexão MQTT e armazenamento SQLite |
| `GET /api/readings/latest` | Leitura mais recente ou `null` antes da primeira |
| `GET /api/readings/recent?limit=12` | Histórico recente; `limit` de 1 a 100 |
| `GET /api/readings?hours=24&points=300` | Leituras do período, reduzidas ao número aproximado de pontos solicitado |
| `POST /api/ai/train` | Treina o Isolation Forest com pelo menos 20 leituras |

Exemplos no Git Bash:

```bash
curl http://localhost:3001/api/readings/latest
curl "http://localhost:3001/api/readings/recent?limit=12"
curl "http://localhost:3001/api/readings?hours=24&points=300"
curl -X POST http://localhost:3001/api/ai/train
```

O Vite encaminha solicitações do painel em `/api` para a API. Isso permite que
o navegador use o mesmo endereço do painel sem precisar se conectar diretamente
ao banco ou ao broker.

## Banco de dados e persistência

A API cria automaticamente a tabela `readings`, com timestamp, valores dos
sensores, classificação e motivo. O arquivo SQLite fica em `/data/silo.db` e o
modelo treinado em `/data/modelo_silo.pkl`; `/data` é montado no volume Docker
`telemetry-data`.

Esse volume permanece quando o container para ou é reconstruído. Evite
`docker compose down -v` para não apagá-lo. A API fornece leituras recentes e
agrega os dados por intervalo para evitar retornar milhares de pontos aos
gráficos.

## ESP32 e sensores

O firmware está em `esp32-esp8266/src/main.cpp`; o perfil e as bibliotecas do
PlatformIO estão em `esp32-esp8266/platformio.ini`.

| Componente | Configuração atual |
| --- | --- |
| DS18B20 | Barramento OneWire no GPIO 4 |
| DHT11 | GPIO 15 |
| Wi-Fi | Configure localmente em `src/secrets.h` |
| Broker MQTT | Endereço IP da máquina que publica a porta `1883` |
| Publicação MQTT | Tópico `silo/dados`, a cada aproximadamente 2 segundos |

Antes de gravar o firmware, copie `src/secrets.h.example` para `src/secrets.h`
e ajuste SSID, senha e `MQTT_SERVER` para a sua rede.
O ESP32 precisa usar o IPv4 local do computador conectado à rede, e não
`localhost`, `127.0.0.1` ou o endereço interno do container. O endereço do
computador pode mudar; confirme-o com `ipconfig`. Nunca publique senhas de
Wi-Fi em repositórios públicos.

O firmware usa tarefas FreeRTOS: tarefas leem os sensores, outra mantém a
conexão Wi-Fi/MQTT e publica os dados, e uma tarefa apresenta as leituras no
monitor serial. As leituras compartilhadas entre tarefas são protegidas por um
mutex.

## Desenvolvimento e testes

### Firmware PlatformIO

Com a extensão PlatformIO no VS Code, abra `esp32-esp8266` como projeto e use os comandos
PlatformIO **Build**, **Upload** e **Monitor**. O monitor serial usa `115200
baud`. Com o CLI instalado, a compilação também pode ser feita assim no Git
Bash:

```bash
cd esp32-esp8266
pio run
```

### API

O container usa Python 3.11 e instala FastAPI, Uvicorn, Paho MQTT, Pandas,
scikit-learn e joblib a partir de
`applications/backend/api/requirements.txt`. SQLite vem com a biblioteca padrão
do Python.

Para reconstruir e conferir a API:

```bash
docker compose -f applications/docker-compose.yml up --build -d
curl http://localhost:3001/api/health
```

### Front-end

```bash
cd applications/frontend
npm ci
npm run build
npm exec tsc -- --noEmit
```

Para desenvolvimento local sem Docker, mantenha a API na porta `3001` e inicie
o Vite:

```bash
npm run dev
```

O Vite inicia na porta `8443` e usa o proxy configurado em `vite.config.ts`.

## Solução de problemas

### `docker start mosquitto` diz que não encontrou o container

Confirme se o Docker Desktop está aberto e inicie os serviços conforme
[Executar o backend](#executar-o-backend).

### API indica `"mqtt_connected": false`

Confira se a porta `1883` está publicada e leia os logs:

```bash
docker compose -f applications/docker-compose.yml ps
docker compose -f applications/docker-compose.yml logs --tail 100 api mosquitto
```

A API acessa o broker pelo serviço `mosquitto` dentro da rede Docker. Se a
porta `1883` já estiver ocupada no host, pare o serviço que a utiliza antes de
iniciar o Compose.

### O painel não recebe leituras

1. Verifique se o ESP32 e o computador estão na mesma rede.
2. Confirme o IPv4 em `MQTT_SERVER` no firmware e faça novo upload.
3. Confirme que o broker recebe mensagens no tópico `silo/dados`.
4. Envie uma leitura de teste conforme a seção
   [Enviar uma leitura MQTT de teste](#enviar-uma-leitura-mqtt-de-teste).
5. Confira o estado da API em `http://localhost:3001/api/health` e consulte os
   logs do serviço `api` com Docker Compose.

Se o firewall do Windows bloquear conexões, permita tráfego TCP de entrada na
porta `1883` para a rede privada.

## Estrutura do repositório

```text
.
├── docs/
│   └── README.md                 # Guia completo
├── esp32-esp8266/
│   ├── platformio.ini            # Placa e bibliotecas
│   └── src/main.cpp              # Firmware ESP32
├── applications/
│   ├── docker-compose.yml        # API e broker MQTT
│   ├── backend/
│   │   ├── api/                  # API, SQLite e testes
│   │   └── mosquitto/            # Configuração do broker
│   └── frontend/                 # Painel React, Vite e TypeScript
└── schematics/                   # Diagramas e fotos do protótipo
```
