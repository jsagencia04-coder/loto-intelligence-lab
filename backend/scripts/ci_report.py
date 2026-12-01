"""Gera app/ci_report.json a partir do relatório JUnit do pytest (exibido nas métricas públicas).
Uso: pytest --junitxml=/tmp/junit.xml && python -m scripts.ci_report /tmp/junit.xml [e2e_aprovadas/e2e_total]"""
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

root = ET.parse(sys.argv[1]).getroot()
suite = root if root.tag == "testsuite" else root.find("testsuite")
tests, fail, err, skip = (int(suite.get(k, 0)) for k in ("tests", "failures", "errors", "skipped"))
out = {"tests": tests, "passed": tests - fail - err - skip, "failed": fail + err, "skipped": skip,
       "generated_at": datetime.now(timezone.utc).isoformat(), "suite": "backend pytest"}
if len(sys.argv) > 2:
    a, b = sys.argv[2].split("/")
    out["e2e"] = {"passed": int(a), "total": int(b), "suite": "Playwright fluxo comercial"}
Path(__file__).resolve().parents[1].joinpath("app", "ci_report.json").write_text(json.dumps(out, indent=2))
print(out)
