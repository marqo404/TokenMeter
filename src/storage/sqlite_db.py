"""SQLite-backed timeseries store with threading.Lock concurrent-safety."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional

from ..models import Alert, BillingPoint, Budget


SCHEMA_PATH = Path(__file__).parent / "schema.sql"


class SqliteDB:
    """Thread-safe SQLite wrapper for billing points, budgets, and alerts.

    Uses a single connection guarded by a re-entrant lock. SQLite's own
    locking is fine for our simple workload; the explicit lock makes the
    Python-side concurrency story unambiguous (matches the project brief —
    all-sync architecture with light threading.Lock concurrent-safety).
    """

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            db_path,
            check_same_thread=False,
            isolation_level=None,  # autocommit; we control TX with BEGIN/COMMIT
            detect_types=sqlite3.PARSE_DECLTYPES,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;") if db_path != ":memory:" else None
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._init_schema()

    # ------------------------------------------------------------------
    # schema / lifecycle

    def _init_schema(self) -> None:
        sql = SCHEMA_PATH.read_text(encoding="utf-8")
        with self._lock:
            self._conn.executescript(sql)

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass

    def vacuum(self) -> None:
        with self._lock:
            self._conn.execute("VACUUM;")

    # ------------------------------------------------------------------
    # billing_points

    def write_points(self, points: Iterable[BillingPoint]) -> int:
        rows = [p.to_row() for p in points]
        if not rows:
            return 0
        with self._lock:
            cur = self._conn.cursor()
            cur.execute("BEGIN;")
            try:
                cur.executemany(
                    """INSERT OR IGNORE INTO billing_points
                       (provider, model, tokens_in, tokens_out, cost_usd,
                        timestamp, invoice_id, reasoning_tokens, agent_session_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    rows,
                )
                inserted = cur.rowcount
                self._conn.execute("COMMIT;")
                return max(inserted, 0)
            except sqlite3.Error:
                self._conn.execute("ROLLBACK;")
                raise

    def query_range(
        self,
        start: datetime,
        end: datetime,
        provider: Optional[str] = None,
    ) -> List[BillingPoint]:
        params: list = [start.isoformat(), end.isoformat()]
        sql = (
            "SELECT provider, model, tokens_in, tokens_out, cost_usd, "
            "timestamp, invoice_id, reasoning_tokens, agent_session_id "
            "FROM billing_points WHERE timestamp BETWEEN ? AND ?"
        )
        if provider:
            sql += " AND provider = ?"
            params.append(provider)
        sql += " ORDER BY timestamp ASC"
        with self._lock:
            cur = self._conn.execute(sql, params)
            rows = cur.fetchall()
        return [
            BillingPoint(
                provider=r["provider"],
                model=r["model"],
                tokens_in=r["tokens_in"],
                tokens_out=r["tokens_out"],
                cost_usd=r["cost_usd"],
                timestamp=datetime.fromisoformat(r["timestamp"]),
                invoice_id=r["invoice_id"],
                reasoning_tokens=r["reasoning_tokens"] or 0,
                agent_session_id=r["agent_session_id"] or None,
            )
            for r in rows
        ]

    def aggregate_by_provider(
        self, start: datetime, end: datetime
    ) -> Dict[str, Dict[str, float]]:
        sql = (
            "SELECT provider, "
            "SUM(cost_usd) AS cost, "
            "SUM(tokens_in + tokens_out + reasoning_tokens) AS tokens, "
            "COUNT(*) AS records "
            "FROM billing_points WHERE timestamp BETWEEN ? AND ? "
            "GROUP BY provider ORDER BY cost DESC"
        )
        with self._lock:
            cur = self._conn.execute(sql, (start.isoformat(), end.isoformat()))
            rows = cur.fetchall()
        out: Dict[str, Dict[str, float]] = {}
        for r in rows:
            out[r["provider"]] = {
                "cost_usd": float(r["cost"] or 0.0),
                "tokens": int(r["tokens"] or 0),
                "records": int(r["records"] or 0),
            }
        return out

    # ------------------------------------------------------------------
    # budgets

    def upsert_budget(self, budget: Budget) -> None:
        with self._lock:
            self._conn.execute(
                """INSERT INTO budgets(provider, period, hard_cap_usd,
                       daily_cap_usd, percent_of_total, label)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(provider, period) DO UPDATE SET
                     hard_cap_usd=excluded.hard_cap_usd,
                     daily_cap_usd=excluded.daily_cap_usd,
                     percent_of_total=excluded.percent_of_total,
                     label=excluded.label""",
                (
                    budget.provider,
                    budget.period.value,
                    budget.hard_cap_usd,
                    budget.daily_cap_usd,
                    budget.percent_of_total,
                    budget.label,
                ),
            )

    def list_budgets(self) -> List[sqlite3.Row]:
        with self._lock:
            cur = self._conn.execute("SELECT * FROM budgets ORDER BY provider")
            return cur.fetchall()

    # ------------------------------------------------------------------
    # alerts

    def write_alerts(self, alerts: Iterable[Alert]) -> int:
        rows = [
            (
                a.rule,
                a.provider,
                a.severity.value,
                a.message,
                a.triggered_at.isoformat(),
                float(a.current_value),
                float(a.threshold),
                json.dumps(a.extra or {}),
            )
            for a in alerts
        ]
        if not rows:
            return 0
        with self._lock:
            cur = self._conn.cursor()
            cur.executemany(
                """INSERT INTO alerts(rule, provider, severity, message,
                       triggered_at, current_value, threshold, extra)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                rows,
            )
            return cur.rowcount

    def recent_alerts(self, limit: int = 50) -> List[sqlite3.Row]:
        with self._lock:
            cur = self._conn.execute(
                "SELECT * FROM alerts ORDER BY triggered_at DESC LIMIT ?",
                (limit,),
            )
            return cur.fetchall()
