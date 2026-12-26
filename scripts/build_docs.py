"""Refresh the homepage's copies of the shared panel, and its data from the sample reports.

Run after changing judgeyourmodel/static or regenerating docs/sample-*.html.
"""

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"

for name in ("ui.css", "panel.js"):
    shutil.copy(ROOT / "judgeyourmodel" / "static" / name, DOCS / name)

data = []
for key, report in (("invoices", "sample-report.html"), ("banking", "sample-report-banking.html")):
    found = re.search(r"const data = (\{.*?\}), live = ", (DOCS / report).read_text("utf-8"))
    data.append(f"  {key}: {found.group(1)}")
(DOCS / "data.js").write_text("// Real runs, taken from the sample reports by scripts/build_docs.py\n"
                              "const RUNS = {\n" + ",\n".join(data) + "\n};\n", "utf-8")
