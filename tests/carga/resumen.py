"""Convierte el CSV de estadísticas de Locust en una tabla Markdown (p50/p95/p99, throughput, errores)."""
import csv
import sys
from pathlib import Path

prefijo = Path(sys.argv[1] if len(sys.argv) > 1 else "docs/evidencias/locust/local")
filas = list(csv.DictReader(open(f"{prefijo}_stats.csv", encoding="utf-8")))
print("| Endpoint | Solicitudes | Fallas | % error | p50 (ms) | p95 (ms) | p99 (ms) | Máx (ms) | RPS |")
print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
for f in filas:
    n, fallas = int(f["Request Count"]), int(f["Failure Count"])
    print(f"| {f['Name']} | {n} | {fallas} | {100 * fallas / max(n, 1):.2f} | {f['50%']} | {f['95%']} | "
          f"{f['99%']} | {float(f['Max Response Time']):.0f} | {float(f['Requests/s']):.2f} |")
