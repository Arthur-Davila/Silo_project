export type Reading = {
  id: number;
  receivedAt: number;
  topic: string;
  tempGrao: number | null;
  tempAr: number | null;
  umidAr: number | null;
  diferenca: number | null;
  samples: number;
  status: string;
  motivo: string;
  gasRaw: number;
};

export type ApiHealth = {
  apiConnected: boolean;
  mqttConnected: boolean;
  database: string | null;
  lastMessageAt: number | null;
};

type ApiReading = {
  id?: number;
  timestamp?: string;
  temp_grao?: number | null;
  temp_ar?: number | null;
  umid_ar?: number | null;
  diferenca?: number | null;
  status?: string;
  motivo?: string;
  gas_raw?: number;
};

type ApiHealthRaw = {
  status?: string;
  mqtt_connected?: boolean;
  database?: string;
};

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error(`API respondeu com HTTP ${response.status}.`);
  }
  return response.json() as Promise<T>;
}

function mapReading(raw: ApiReading): Reading {
  const rawTimestamp = raw.timestamp;
  const timestamp = rawTimestamp
    ? Date.parse(/[zZ]|[+-]\d{2}:?\d{2}$/.test(rawTimestamp) ? rawTimestamp : `${rawTimestamp}Z`)
    : Date.now();
  const tempGrao = raw.temp_grao ?? null;
  const tempAr = raw.temp_ar ?? null;
  return {
    id: raw.id ?? 0,
    receivedAt: Number.isFinite(timestamp) ? timestamp : Date.now(),
    topic: "silo/dados",
    tempGrao,
    tempAr,
    umidAr: raw.umid_ar ?? null,
    diferenca: raw.diferenca ?? (tempGrao !== null && tempAr !== null ? tempGrao - tempAr : null),
    samples: 1,
    status: raw.status ?? "NORMAL",
    motivo: raw.motivo ?? "Classificação indisponível",
    gasRaw: raw.gas_raw ?? 0,
  };
}

export const telemetryApi = {
  health: async () => {
    const raw = await getJson<ApiHealthRaw>("/api/health");
    return {
      apiConnected: raw.status === "online",
      mqttConnected: raw.mqtt_connected ?? false,
      database: raw.database ?? null,
      lastMessageAt: null,
    };
  },
  latest: async () => {
    const raw = await getJson<ApiReading | null>("/api/readings/latest");
    return raw ? mapReading(raw) : null;
  },
  recent: async () => {
    const rows = await getJson<ApiReading[]>("/api/readings/recent?limit=12");
    return rows.map(mapReading);
  },
  chart: async (hours: number) => {
    const rows = await getJson<ApiReading[]>(`/api/readings?hours=${hours}&points=300`);
    return rows.map(mapReading);
  },
  train: async () => {
    const response = await fetch("/api/ai/train", { method: "POST" });
    if (!response.ok) throw new Error(`API respondeu com HTTP ${response.status}.`);
    return response.json() as Promise<{ ok: boolean; amostras_usadas?: number; erro?: string }>;
  },
};
