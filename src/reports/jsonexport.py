"""JSON exporter — pretty-prints SpendReport to JSON."""

from __future__ import annotations

import json
from dataclasses import asdict
from typing import Any, Dict

from ..models import SpendReport


class JsonReporter:
    """Renders SpendReport into a stable JSON document."""

    def render(self, report: SpendReport, *, indent: int = 2) -> str:
        return json.dumps(self.to_dict(report), indent=indent, default=str, sort_keys=True)

    def to_dict(self, report: SpendReport) -> Dict[str, Any]:
        return {
            "window_start": report.window_start.isoformat(),
            "window_end": report.window_end.isoformat(),
            "total_cost_usd": round(report.total_cost_usd, 4),
            "total_tokens": int(report.total_tokens),
            "burn_rate_per_day": round(report.burn_rate_per_day, 4),
            "eom_projection_usd": round(report.eom_projection_usd, 4),
            "sparkline": report.sparkline,
            "per_provider": report.per_provider,
            "top_models": report.top_models,
            "alerts": [a.to_dict() for a in report.alerts],
            "anomalies": report.anomalies,
            "meter_results": [
                {
                    "meter": r.meter,
                    "status": r.status.value,
                    "duration_ms": round(r.duration_ms, 3),
                    "items_in": r.items_in,
                    "items_out": r.items_out,
                    "notes": r.notes,
                    "error": r.error,
                }
                for r in report.meter_results
            ],
            "generated_at": report.generated_at.isoformat(),
        }
