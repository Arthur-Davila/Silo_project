import os

import joblib
import pandas as pd
from sklearn.ensemble import IsolationForest

from database import get_connection

MODEL_PATH = os.getenv("MODEL_PATH", "/data/modelo_silo.pkl")
FEATURES = ["temp_grao", "temp_ar", "diferenca", "umid_ar", "gas_raw"]


def train_model(limit: int = 5000):
    conn = get_connection()
    columns = ", ".join(["timestamp", *FEATURES])
    df = pd.read_sql_query(
        f"SELECT {columns} FROM readings WHERE status = 'NORMAL' ORDER BY id DESC LIMIT {int(limit)}",
        conn,
    )
    conn.close()

    if df.empty:
        return {"ok": False, "erro": "Ainda não há leituras normais para treinar o modelo."}

    # Collapse the ESP32's 2-second messages into independent 30-second windows.
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df = df.dropna(subset=["timestamp"]).set_index("timestamp").sort_index()
    df = df[FEATURES].resample("30s").mean().dropna().reset_index(drop=True)
    if len(df) < 30:
        return {
            "ok": False,
            "erro": f"Dados insuficientes ({len(df)}/30 janelas normais de 30 segundos).",
        }

    model = IsolationForest(n_estimators=300, contamination=0.03, random_state=42)
    model.fit(df[FEATURES])

    model_dir = os.path.dirname(MODEL_PATH)
    if model_dir:
        os.makedirs(model_dir, exist_ok=True)
    joblib.dump(model, MODEL_PATH)
    return {"ok": True, "amostras_usadas": len(df), "janela_segundos": 30}


def evaluate_reading(data: dict, baseline_air_temp: float | None = None):
    # Detect hot airflow against the silo's recent normal baseline. This rule
    # works even before an Isolation Forest has been trained.
    hot_air_delta = float(os.getenv("SILO_HOT_AIR_DELTA_C", "2.0"))
    if baseline_air_temp is not None and data["temp_ar"] - baseline_air_temp >= hot_air_delta:
        increase = round(data["temp_ar"] - baseline_air_temp, 1)
        return "ANOMALIA", f"Aquecimento externo detectado: ar {increase}°C acima da linha de base"

    # Deterministic safety rule for grain self-heating.
    if data["diferenca"] >= 3.5:
        return "CRITICO", f"Autoaquecimento crítico: grão {data['diferenca']}°C acima do ar"
    if data["gas_raw"] > 2200:
        return "ALERTA", "Elevação brusca de gases/CO2 (início de fermentação)"

    if os.path.exists(MODEL_PATH):
        model = joblib.load(MODEL_PATH)
        df_sample = pd.DataFrame([[data[f] for f in FEATURES]], columns=FEATURES)
        if model.predict(df_sample)[0] == -1:
            return "ANOMALIA", "Padrão anômalo detectado pela IA (Isolation Forest)"

    return "NORMAL", "Condições estáveis"
