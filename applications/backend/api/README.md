# API e armazenamento MQTT

A API usa FastAPI/Uvicorn para HTTP, Paho MQTT para receber mensagens do tópico
`silo/dados` e SQLite para armazenar as leituras. Mensagens com campos ausentes
ou valores fora dos limites são ignoradas. Leituras válidas recebem uma
classificação e podem publicar alertas no tópico `silo/alerta`.

O SQLite e o modelo treinado ficam no volume Docker `telemetry-data`, em
`/data/silo.db` e `/data/modelo_silo.pkl`.

## Executar

Na raiz do repositório:

```bash
docker compose -f applications/docker-compose.yml up --build -d
docker compose -f applications/docker-compose.yml ps
```

O container usa Python 3.11. As dependências Python estão em `requirements.txt`;
SQLite é fornecido pela biblioteca padrão.

## Mensagens MQTT

O payload precisa ser um objeto JSON com `temp_grao`, `temp_ar` e `umid_ar`.
`gas_raw` é opcional e assume `0` quando ausente. As temperaturas e a umidade
devem estar dentro dos limites definidos em `api.py`; a diferença entre as
temperaturas é calculada pela API.

```json
{"temp_grao":29.4,"temp_ar":25.0,"umid_ar":60,"gas_raw":150}
```

## Endpoints

- `GET /api/health`: estado da API, conexão MQTT e armazenamento SQLite.
- `GET /api/readings/latest`: leitura mais recente ou `null`.
- `GET /api/readings/recent?limit=12`: leituras recentes; `limit` de 1 a 100.
- `GET /api/readings?hours=24&points=300`: histórico filtrado por período e
  reduzido ao número aproximado de pontos solicitado.
- `POST /api/ai/train`: treina o Isolation Forest com ao menos 30 janelas
  normais de 30 segundos; pacotes consecutivos do ESP32 são agregados por janela.

Cada leitura inclui timestamp, valores dos sensores, status e motivo da
classificação. A API publica alertas em `silo/alerta` quando o status não é
`NORMAL`.
