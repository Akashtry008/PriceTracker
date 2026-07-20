"""Performance report generator.

Creates a self-contained HTML report with:
- Runtime breakdown per phase
- Memory and CPU usage
- Slowest phases
- Average scrape time per marketplace
- Error summary

Usage::

    from src.monitoring.performance_report import generate_report

    generate_report(
        metrics=metrics_collector,
        perf=performance_tracker,
        output_path=Path("reports/performance_report.html"),
    )
"""

from __future__ import annotations

import json
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from loguru import logger

from src.monitoring.metrics import MetricsCollector
from src.monitoring.performance import PerformanceTracker


def _get_memory_usage() -> dict[str, float]:
    """Get current process memory usage in MB."""
    try:
        import resource

        usage = resource.getrusage(resource.RUSAGE_SELF)
        return {
            "rss_mb": round(usage.ru_maxrss / 1024, 2),
            "user_time_s": round(usage.ru_utime, 2),
            "system_time_s": round(usage.ru_stime, 2),
        }
    except ImportError:
        # Windows doesn't have resource module
        try:
            import psutil

            proc = psutil.Process(os.getpid())
            mem = proc.memory_info()
            return {
                "rss_mb": round(mem.rss / (1024 * 1024), 2),
                "user_time_s": round(proc.cpu_times().user, 2),
                "system_time_s": round(proc.cpu_times().system, 2),
            }
        except ImportError:
            return {"rss_mb": 0, "user_time_s": 0, "system_time_s": 0}


_REPORT_TEMPLATE = """\
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>PriceTracker Performance Report</title>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
         background: #f5f5f5; color: #333; padding: 24px; }}
  .container {{ max-width: 900px; margin: 0 auto; }}
  h1 {{ font-size: 1.5rem; margin-bottom: 8px; }}
  .subtitle {{ color: #666; margin-bottom: 24px; font-size: 0.9rem; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
           gap: 16px; margin-bottom: 24px; }}
  .card {{ background: white; border-radius: 8px; padding: 16px;
           box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
  .card h3 {{ font-size: 0.8rem; color: #666; text-transform: uppercase;
              letter-spacing: 0.5px; margin-bottom: 8px; }}
  .card .value {{ font-size: 1.8rem; font-weight: 700; }}
  .card .unit {{ font-size: 0.85rem; color: #888; }}
  table {{ width: 100%; border-collapse: collapse; background: white;
           border-radius: 8px; overflow: hidden;
           box-shadow: 0 1px 3px rgba(0,0,0,0.1); margin-bottom: 24px; }}
  th {{ background: #f8f9fa; text-align: left; padding: 10px 12px;
        font-size: 0.8rem; text-transform: uppercase; color: #666; }}
  td {{ padding: 10px 12px; border-top: 1px solid #eee; }}
  .status-success {{ color: #16a34a; }}
  .status-failure {{ color: #dc2626; }}
  .status-skipped {{ color: #ca8a04; }}
  .bar {{ height: 6px; border-radius: 3px; background: #e5e7eb; }}
  .bar-fill {{ height: 100%; border-radius: 3px; background: #3b82f6; }}
  .footer {{ color: #999; font-size: 0.8rem; text-align: center; margin-top: 24px; }}
</style>
</head>
<body>
<div class="container">
  <h1>PriceTracker Performance Report</h1>
  <p class="subtitle">Generated: {timestamp} | Run ID: {run_id}</p>

  <div class="grid">
    <div class="card">
      <h3>Total Runtime</h3>
      <div class="value">{total_duration}<span class="unit">s</span></div>
    </div>
    <div class="card">
      <h3>Products Scraped</h3>
      <div class="value">{total_scraped}</div>
    </div>
    <div class="card">
      <h3>Throughput</h3>
      <div class="value">{throughput}<span class="unit">/min</span></div>
    </div>
    <div class="card">
      <h3>Errors</h3>
      <div class="value">{total_errors}</div>
    </div>
  </div>

  <h2 style="font-size:1.1rem;margin-bottom:12px;">Phase Breakdown</h2>
  <table>
    <thead>
      <tr><th>Phase</th><th>Marketplace</th><th>Duration</th><th>Status</th><th>Details</th></tr>
    </thead>
    <tbody>
      {phase_rows}
    </tbody>
  </table>

  <h2 style="font-size:1.1rem;margin-bottom:12px;">Performance Statistics</h2>
  <table>
    <thead>
      <tr><th>Operation</th><th>Count</th><th>Mean</th><th>Median</th><th>P95</th><th>Total</th></tr>
    </thead>
    <tbody>
      {perf_rows}
    </tbody>
  </table>

  <h2 style="font-size:1.1rem;margin-bottom:12px;">System Resources</h2>
  <div class="grid">
    <div class="card">
      <h3>Memory (RSS)</h3>
      <div class="value">{memory_mb}<span class="unit">MB</span></div>
    </div>
    <div class="card">
      <h3>CPU User Time</h3>
      <div class="value">{cpu_user}<span class="unit">s</span></div>
    </div>
    <div class="card">
      <h3>Platform</h3>
      <div class="value" style="font-size:1rem;">{platform_info}</div>
    </div>
  </div>

  <p class="footer">PriceTracker v1.0.0 | {platform_info}</p>
</div>
</body>
</html>
"""


def generate_report(
    metrics: MetricsCollector | None = None,
    perf: PerformanceTracker | None = None,
    output_path: Path | None = None,
) -> Path:
    """Generate an HTML performance report.

    Args:
        metrics: MetricsCollector with run data.
        perf: PerformanceTracker with timing data.
        output_path: Output file path. Default: ``reports/performance_report.html``.

    Returns:
        Path to the generated report.
    """
    output_path = output_path or Path("reports/performance_report.html")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Gather data
    metrics_dict = metrics.to_dict() if metrics else {}
    perf_dict = perf.to_dict() if perf else {}
    memory = _get_memory_usage()

    # Phase rows
    phase_rows = ""
    for phase in metrics_dict.get("phases", []):
        status_class = f"status-{phase['status']}"
        details = phase.get("metadata", {})
        detail_str = ", ".join(f"{k}: {v}" for k, v in details.items()) if details else "-"
        phase_rows += (
            f'<tr><td>{phase["name"]}</td>'
            f'<td>{phase.get("marketplace", "-")}</td>'
            f'<td>{phase["duration_ms"]:.0f}ms</td>'
            f'<td class="{status_class}">{phase["status"]}</td>'
            f'<td>{detail_str}</td></tr>\n'
        )

    # Performance rows
    perf_rows = ""
    for op, stats in perf_dict.get("summary", {}).items():
        perf_rows += (
            f"<tr><td>{op}</td>"
            f"<td>{stats['count']}</td>"
            f"<td>{stats['mean_ms']:.0f}ms</td>"
            f"<td>{stats['median_ms']:.0f}ms</td>"
            f"<td>{stats['p95_ms']:.0f}ms</td>"
            f"<td>{stats['total_ms']:.0f}ms</td></tr>\n"
        )

    if not perf_rows:
        perf_rows = '<tr><td colspan="6" style="text-align:center;color:#999;">No timing data recorded</td></tr>'

    html = _REPORT_TEMPLATE.format(
        timestamp=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        run_id=metrics_dict.get("run_id", "N/A"),
        total_duration=metrics_dict.get("duration_seconds", 0),
        total_scraped=metrics_dict.get("total_products_scraped", 0),
        throughput=metrics_dict.get("products_per_minute", 0),
        total_errors=metrics_dict.get("total_errors", 0),
        phase_rows=phase_rows,
        perf_rows=perf_rows,
        memory_mb=memory.get("rss_mb", 0),
        cpu_user=memory.get("user_time_s", 0),
        platform_info=f"{platform.system()} {platform.release()}",
    )

    output_path.write_text(html, encoding="utf-8")
    logger.info("Performance report generated: {}", output_path)
    return output_path
