"""Validate generated ECCV explorer data and its embedded payload."""
from __future__ import annotations

import json
from pathlib import Path

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
data = json.loads((ROOT / "data" / "eccv2026_papers.json").read_text(encoding="utf-8"))
metadata = json.loads((ROOT / "data" / "build_metadata.json").read_text(encoding="utf-8"))
html = (ROOT / "output" / "eccv2026_explorer.html").read_text(encoding="utf-8")
soup = BeautifulSoup(html, "html.parser")
embedded = json.loads(soup.select_one("#paperData").string)

assert len(data) == metadata["paper_count"] == len(embedded)
assert data == embedded
assert [paper["id"] for paper in data] == list(range(1, len(data) + 1))
assert len({paper["url"] for paper in data}) == len(data)
assert all(paper["title"] and paper["authors"] and paper["url"].startswith("https://eccv.ecva.net/virtual/2026/poster/") for paper in data)
assert {paper["session"] for paper in data if paper["session"].startswith("Poster Session ")} == {f"Poster Session {number}" for number in range(1, 7)}

print(f"Validated {len(data):,} papers and the embedded explorer payload")
