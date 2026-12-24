"""Download Skopje context layers into data/raw and slim data/processed.

Raw files stay gitignored. Processed JSON/GeoJSON and the source index may be
committed. Nothing is invented when a source does not answer.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.ingestion.context import builtin_sources, save_index  # noqa: E402
from app.ingestion.fetch_context import run_all  # noqa: E402


def main() -> None:
    fetched = run_all()
    by_id = {row["id"]: row for row in builtin_sources()}
    for row in fetched:
        by_id[row["id"]] = row
    rows = list(by_id.values())
    save_index(rows)
    for row in rows:
        print(f"{row['id']}: {row.get('status')} n={row.get('feature_count')} {row.get('sha256', '')[:12]}")


if __name__ == "__main__":
    main()
