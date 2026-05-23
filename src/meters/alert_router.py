"""AlertRouterMeter — routes Alerts to configured sinks + anomaly pass."""

from __future__ import annotations

import statistics
from datetime import datetime
from typing import Dict, List, Optional

from ..alerts.severity import grade, is_actionable
from ..alerts.sinks import AlertSink, ConsoleSink
from ..models import Alert, AlertSeverity, MeterContext, MeterResult, MeterStatus
from .base import Meter, MeterMeta


class AlertRouterMeter(Meter):
    """Fifth meter — emits alerts to sinks, also runs a quick anomaly check."""

    name = "alert_router"

    def __init__(
        self,
        *,
        sinks: Optional[List[AlertSink]] = None,
        config: Optional[dict] = None,
    ) -> None:
        super().__init__(config=config)
        # default to a quiet console sink so smoke tests don't spam stdout
        self.sinks: List[AlertSink] = list(sinks) if sinks is not None else []
        self.anomaly_zscore: float = float((config or {}).get("anomaly_zscore", 2.0))

    @property
    def meta(self) -> MeterMeta:
        return MeterMeta(
            name=self.name,
            description="Route actionable Alerts and detect spend anomalies.",
            consumes=("ctx.alerts", "ctx.normalized_points"),
            produces=("ctx.alerts", "ctx.anomalies"),
        )

    # ------------------------------------------------------------------
    def run(self, ctx: MeterContext) -> MeterResult:
        # 1) anomaly pass — z-score per provider on daily spend
        anomalies = self._detect_anomalies(ctx)
        ctx.anomalies = anomalies
        for anom in anomalies:
            ctx.alerts.append(
                Alert(
                    rule=f"{anom['provider']}.anomaly_zscore",
                    provider=anom["provider"],
                    severity=grade(anom["score"]),
                    message=(
                        f"daily spend anomaly: {anom['provider']} "
                        f"score={anom['score']:.2f} reason={anom['reason']}"
                    ),
                    triggered_at=datetime.utcnow(),
                    current_value=float(anom["score"]),
                    threshold=float(self.anomaly_zscore),
                    extra=anom,
                )
            )

        # 2) routing — only actionable severities reach sinks
        actionable = [a for a in ctx.alerts if is_actionable(a.severity)]
        emitted = 0
        sinks = self.sinks or [ConsoleSink()] if self.config.get("auto_console") else self.sinks
        for sink in sinks:
            try:
                emitted += sink.emit(actionable)
            except Exception as exc:  # noqa: BLE001
                self._log.warning("sink %s failed: %s", sink.name, exc)

        # 3) summarize
        per_severity: Dict[str, int] = {}
        for a in ctx.alerts:
            per_severity[a.severity.value] = per_severity.get(a.severity.value, 0) + 1
        notes = "; ".join(f"{k}={v}" for k, v in sorted(per_severity.items()))

        status = MeterStatus.SUCCESS
        if any(a.severity == AlertSeverity.CRITICAL for a in ctx.alerts):
            status = MeterStatus.DEGRADED  # pipeline still finishes; signal upward

        return MeterResult(
            meter=self.name,
            status=status,
            duration_ms=0.0,
            items_in=len(ctx.alerts),
            items_out=emitted,
            notes=notes,
        )

    # ------------------------------------------------------------------
    def _detect_anomalies(self, ctx: MeterContext) -> List[dict]:
        if len(ctx.normalized_points) < 4:
            return []
        daily: Dict[str, Dict[str, float]] = {}
        for p in ctx.normalized_points:
            day = p.timestamp.date().isoformat()
            daily.setdefault(p.provider, {})
            daily[p.provider][day] = daily[p.provider].get(day, 0.0) + p.cost_usd
        out: List[dict] = []
        for provider, by_day in daily.items():
            values = list(by_day.values())
            if len(values) < 3:
                continue
            mean = statistics.fmean(values)
            stdev = statistics.pstdev(values) or 1e-6
            for day, v in by_day.items():
                z = (v - mean) / stdev
                if abs(z) >= self.anomaly_zscore:
                    out.append(
                        {
                            "provider": provider,
                            "day": day,
                            "score": round(abs(z), 4),
                            "reason": "high" if z > 0 else "low",
                            "value": round(v, 4),
                            "mean": round(mean, 4),
                        }
                    )
        out.sort(key=lambda d: d["score"], reverse=True)
        return out
