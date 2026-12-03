# Backend

## Iniciar API e broker

Na raiz do repositório, inicie os dois serviços com Docker Compose:

```bash
docker compose -f applications/docker-compose.yml up --build -d
```

A API fica em `http://localhost:3001` e o broker MQTT na porta `1883`. A API
assina o tópico `silo/dados` e grava as leituras em SQLite no volume
`telemetry-data`.

Endpoints da API:

- `GET /api/health`: estado da API, SQLite e conexão MQTT (`mqtt_connected`).
- `GET /api/readings/latest`: leitura mais recente ou `null`.
- `GET /api/readings/recent?limit=12`: leituras recentes (1 a 100).
- `GET /api/readings?hours=24&points=300`: histórico por período, reduzido
  para gráficos.
- `POST /api/ai/train`: treina o Isolation Forest com pelo menos 20 leituras.

Exemplo para enviar uma leitura pelo broker:

```bash
docker compose -f applications/docker-compose.yml exec -T mosquitto \
  mosquitto_pub -h localhost -t silo/dados \
  -m '{"temp_grao":30,"temp_ar":25,"umid_ar":57,"gas_raw":150}'
```

Temperaturas e umidade são obrigatórias; `gas_raw` é opcional. A API calcula a
diferença de temperatura e grava somente leituras dentro dos limites dos
sensores.

Para acompanhar os logs ou parar os serviços sem apagar o banco:

```bash
docker compose -f applications/docker-compose.yml logs -f api mosquitto
docker compose -f applications/docker-compose.yml down
```

Não use `down -v` se quiser manter os dados persistidos.
