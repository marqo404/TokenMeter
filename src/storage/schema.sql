CREATE TABLE IF NOT EXISTS billing_points (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    tokens_in INTEGER NOT NULL,
    tokens_out INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    timestamp TEXT NOT NULL,
    invoice_id TEXT NOT NULL,
    reasoning_tokens INTEGER DEFAULT 0,
    agent_session_id TEXT DEFAULT '',
    UNIQUE(invoice_id, provider, model, timestamp)
);

CREATE INDEX IF NOT EXISTS idx_bp_provider_ts ON billing_points(provider, timestamp);
CREATE INDEX IF NOT EXISTS idx_bp_ts ON billing_points(timestamp);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    period TEXT NOT NULL,
    hard_cap_usd REAL,
    daily_cap_usd REAL,
    percent_of_total REAL,
    label TEXT DEFAULT '',
    UNIQUE(provider, period)
);

CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule TEXT NOT NULL,
    provider TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    triggered_at TEXT NOT NULL,
    current_value REAL NOT NULL,
    threshold REAL NOT NULL,
    extra TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_alerts_triggered ON alerts(triggered_at);
