import json
import os
from statistics import median
from time import monotonic
from datetime import datetime
from contextlib import asynccontextmanager
import paho.mqtt.client as mqtt
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from database import init_db, insert_reading, get_latest_reading, get_recent_readings, get_history_readings, get_normal_air_baseline
from ai_model import evaluate_reading, train_model

MQTT_HOST = os.getenv("MQTT_HOST", "mosquitto")
MQTT_PORT = int(os.getenv("MQTT_PORT", 1883))
TOPIC_DADOS = "silo/dados"
TOPIC_ALERTA = "silo/alerta"
ANALYSIS_INTERVAL_SECONDS = int(os.getenv("ANALYSIS_INTERVAL_SECONDS", "30"))

mqtt_connected = False
analysis_window_started = monotonic()
pending_samples = []

def clean_payload(raw: dict):
    t_grao = raw.get("temp_grao")
    t_ar = raw.get("temp_ar")
    u_ar = raw.get("umid_ar")
    gas = raw.get("gas_raw", 0)

    # Descarta leituras nulas ou com erro físico do sensor
    if t_grao is None or t_ar is None or u_ar is None:
        return None
    if not (-5.0 <= float(t_grao) <= 85.0) or not (-5.0 <= float(t_ar) <= 60.0):
        return None
    if not (0.0 <= float(u_ar) <= 100.0):
        return None

    t_g = round(float(t_grao), 2)
    t_a = round(float(t_ar), 2)
    return {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "temp_grao": t_g,
        "temp_ar": t_a,
        "umid_ar": round(float(u_ar), 1),
        "diferenca": round(t_g - t_a, 2),
        "gas_raw": int(gas)
    }

def on_connect(client, userdata, flags, reason_code, properties=None):
    global mqtt_connected
    mqtt_connected = (reason_code == 0)
    if mqtt_connected:
        client.subscribe(TOPIC_DADOS)

def on_disconnect(client, userdata, flags, reason_code, properties=None):
    global mqtt_connected
    mqtt_connected = False

def on_message(client, userdata, msg):
    global analysis_window_started, pending_samples
    try:
        raw = json.loads(msg.payload.decode("utf-8"))
        data = clean_payload(raw)
        if not data:
            return

        pending_samples.append(data)
        now = monotonic()
        if now - analysis_window_started < ANALYSIS_INTERVAL_SECONDS:
            return

        # Analyze the median of the full 30-second sensor window to reduce
        # noise from the DHT11 instead of classifying each 2-second MQTT packet.
        window = pending_samples
        pending_samples = []
        analysis_window_started = now
        data = {
            field: median(sample[field] for sample in window)
            for field in ("temp_grao", "temp_ar", "umid_ar", "gas_raw")
        }
        data["diferenca"] = round(data["temp_grao"] - data["temp_ar"], 2)
        data["gas_raw"] = int(round(data["gas_raw"]))
        data["timestamp"] = datetime.now().isoformat(timespec="seconds")

        status, motivo = evaluate_reading(data, get_normal_air_baseline())
        data["status"] = status
        data["motivo"] = motivo

        insert_reading(data)

        if status != "NORMAL":
            alerta_json = json.dumps({"status": status, "motivo": motivo, "timestamp": data["timestamp"]})
            client.publish(TOPIC_ALERTA, alerta_json)

    except Exception as e:
        print(f"Erro ao processar mensagem MQTT: {e}")

mqtt_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="silo-api-backend")
mqtt_client.on_connect = on_connect
mqtt_client.on_disconnect = on_disconnect
mqtt_client.on_message = on_message

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    mqtt_client.connect(MQTT_HOST, MQTT_PORT, 60)
    mqtt_client.loop_start()
    yield
    mqtt_client.loop_stop()

app = FastAPI(title="Silo Monitor API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
def health():
    return {
        "status": "online",
        "mqtt_connected": mqtt_connected,
        "database": "sqlite",
        "analysis_interval_seconds": ANALYSIS_INTERVAL_SECONDS,
    }

@app.get("/api/readings/latest")
def latest():
    return get_latest_reading()

@app.get("/api/readings/recent")
def recent(limit: int = Query(12, ge=1, le=100)):
    return get_recent_readings(limit)

@app.get("/api/readings")
def history(hours: int = Query(24, ge=1), points: int = Query(300, ge=10)):
    return get_history_readings(hours, points)

@app.post("/api/ai/train")
def train():
    return train_model()
