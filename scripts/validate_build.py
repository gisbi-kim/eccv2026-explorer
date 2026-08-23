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
embedded_labs = json.loads(soup.select_one("#labData").string)

assert len(data) == metadata["paper_count"] == len(embedded)
assert data == embedded
assert [paper["id"] for paper in data] == list(range(1, len(data) + 1))
assert len({paper["url"] for paper in data}) == len(data)
assert all(paper["title"] and paper["authors"] and paper["url"].startswith("https://eccv.ecva.net/virtual/2026/poster/") for paper in data)
assert {paper["session"] for paper in data if paper["session"].startswith("Poster Session ")} == {f"Poster Session {number}" for number in range(1, 7)}
assert len(embedded_labs) == 100
assert len({profile["name"] for profile in embedded_labs}) == 100
assert {stars: sum(profile["stars"] == stars for profile in embedded_labs) for stars in (3, 2, 1)} == {3: 20, 2: 30, 1: 50}
paper_authors = {author for paper in data for author in paper["authors"]}
assert all(profile["name"] in paper_authors for profile in embedded_labs)
assert all(profile["total"] == len(profile["paper_ids"]) for profile in embedded_labs)
assert all(1 <= len(profile["representative_ids"]) <= 3 for profile in embedded_labs)
assert all(3 <= len(profile["themes"]) <= 5 for profile in embedded_labs)
assert soup.select_one("#lab-radar") is not None and soup.select_one("#paper-explorer") is not None
assert soup.select_one("#search2") is not None and soup.select_one("#searchMode") is not None
assert {option.get("value") for option in soup.select("#searchMode option")} == {"and", "or"}
assert html.index('id="lab-radar"') < html.index('id="paper-explorer"')

print(f"Validated {len(data):,} papers, 100 radar profiles, and the embedded explorer payload")
