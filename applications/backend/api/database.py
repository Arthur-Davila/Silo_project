import sqlite3
import os
from datetime import datetime, timedelta

DB_PATH = os.getenv("DB_PATH", "/data/silo.db")

def get_connection():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS readings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            temp_grao REAL NOT NULL,
            temp_ar REAL NOT NULL,
            umid_ar REAL NOT NULL,
            diferenca REAL NOT NULL,
            gas_raw INTEGER DEFAULT 0,
            status TEXT DEFAULT 'NORMAL',
            motivo TEXT DEFAULT 'Operação estável'
        )
    """)
    conn.commit()
    conn.close()

def insert_reading(data: dict):
    conn = get_connection()
    conn.execute("""
        INSERT INTO readings (timestamp, temp_grao, temp_ar, umid_ar, diferenca, gas_raw, status, motivo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data["timestamp"], data["temp_grao"], data["temp_ar"],
        data["umid_ar"], data["diferenca"], data["gas_raw"],
        data["status"], data["motivo"]
    ))
    conn.commit()
    conn.close()

def get_latest_reading():
    conn = get_connection()
    row = conn.execute("SELECT * FROM readings ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    return dict(row) if row else None

def get_normal_air_baseline(limit: int = 120):
    conn = get_connection()
    rows = conn.execute(
        "SELECT temp_ar FROM readings WHERE status = 'NORMAL' ORDER BY id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    conn.close()
    values = sorted(float(row["temp_ar"]) for row in rows)
    if not values:
        return None
    # A lower percentile resists a few warm readings while tracking normal drift.
    return values[int((len(values) - 1) * 0.2)]

def get_recent_readings(limit: int = 12):
    conn = get_connection()
    rows = conn.execute("SELECT * FROM readings ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in reversed(rows)]

def get_history_readings(hours: int = 24, points: int = 300):
    conn = get_connection()
    since = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
    rows = conn.execute(
        "SELECT * FROM readings WHERE timestamp >= ? ORDER BY id ASC", (since,)
    ).fetchall()
    conn.close()
    data = [dict(r) for r in rows]
    
    # Reduz pontos se houver excesso para não travar o gráfico no front-end
    if len(data) > points:
        step = len(data) // points
        data = data[::step]
    return data
