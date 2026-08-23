"""Parse an ECCV 2026 Accepted Papers HTML snapshot and build the explorer."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path.home() / "Downloads" / "List of Accepted Papers.html"
DATA_OUT = ROOT / "data" / "eccv2026_papers.json"
META_OUT = ROOT / "data" / "build_metadata.json"
HTML_OUT = ROOT / "output" / "eccv2026_explorer.html"


LAB_PI_GROUPS = {
    3: [
        "Marc Pollefeys", "Daniel Cremers", "Matthias Niessner", "Gerard Pons-Moll",
        "Christian Theobalt", "Jaesik Park", "Gim Hee Lee", "KUK-JIN YOON",
        "Ping Tan", "Angela Dai", "Tolga Birdal", "Davide Scaramuzza", "Andreas Geiger",
        "Raquel Urtasun", "Deva Ramanan", "Kristen Grauman", "Ranjay Krishna", "Yao Mu",
        "Hao Tang", "Yu-Lun Liu",
    ],
    2: [
        "Ziwei Liu", "Dahua Lin", "Luc Van Gool", "Ming-Hsuan Yang", "Alan Yuille",
        "Jia Deng", "Jitendra Malik", "Trevor Darrell", "Alexei Efros", "Kaiming He",
        "Saining Xie", "Cordelia Schmid", "Andrew ZISSERMAN", "Philip Torr", "Vladlen Koltun",
        "Michael Black", "Bernt Schiele", "Bjorn Ommer", "Tatsuya Harada", "Kyoung Mu Lee",
        "Jae-Pil Heo", "Munchurl Kim", "Seon Joo Kim", "Sung-eui Yoon", "Nojun Kwak",
        "Jong Chul Ye", "Hyunwoo Kim", "Boxin Shi", "Xiaochun Cao", "Wangmeng Zuo",
    ],
    1: [
        "Xiang Bai", "Jian Yang", "Shanghang Zhang", "Shah Mubarak", "Vishal Patel",
        "Richard Bowden", "Mohit Bansal", "Fahad Shahbaz Khan", "Chuang Gan",
        "Mohamed Elhoseiny", "Derek Hoiem", "Xiaodan Liang", "Hengshuang ZHAO", "Tieniu Tan",
        "Dacheng Tao", "Lei Zhang", "Jingdong Wang", "Yu-Gang Jiang", "Xinchao Wang",
        "Yingcong Chen", "Wenguan Wang", "Limin Wang", "Yogesh Rawat", "Mike Zheng Shou",
        "Weidi Xie", "Tianfan Xue", "Dan Xu", "Bo Li", "Sanja Fidler", "Leonidas Guibas",
        "Hao Su", "Manmohan Chandraker", "Dima Damen", "Martial Hebert", "Jun-Yan Zhu",
        "Judy Hoffman", "Georgia Gkioxari", "Nikos Komodakis", "Thomas Brox", "Cees Snoek",
        "Jan van Gemert", "Max Welling", "Yuki Asano", "Boqing Gong", "Zuxuan Wu",
        "Ying Shan", "Jiaya Jia", "Hongsheng LI", "Serena Yeung-Levy", "Johannes Betz",
    ],
}

APRL_AXES = [
    ("3D geometry & reconstruction", r"\b3d\b|reconstruct|nerf|gaussian|point cloud|mesh|novel view|geometry"),
    ("Localization, mapping & depth", r"locali[sz]|\bslam\b|mapping|odometry|depth|pose estimation"),
    ("Embodied AI & robotics", r"robot|embodied|navigation|autonomous driv|driving|manipulat|grasp|world model"),
    ("VLM & spatial reasoning", r"vision.language|multimodal|foundation model|large language|\bvlm\b|spatial reasoning|reasoning"),
    ("Video & dynamic worlds", r"video|temporal|motion|tracking|dynamic|event camera"),
    ("Human motion & interaction", r"human|body|hand|avatar|gesture|interaction|action recognition"),
]


def build_lab_profiles(papers: list[dict[str, object]]) -> list[dict[str, object]]:
    by_author: dict[str, list[dict[str, object]]] = {}
    for paper in papers:
        for author in paper["authors"]:
            by_author.setdefault(str(author), []).append(paper)

    stopwords = {
        "with", "from", "using", "through", "towards", "via", "for", "and", "the", "a", "an",
        "of", "in", "to", "on", "is", "are", "learning", "model", "models", "method", "framework",
        "based", "approach", "new", "efficient", "robust", "unified",
    }
    profiles: list[dict[str, object]] = []
    for stars, names in LAB_PI_GROUPS.items():
        for name in names:
            selected = by_author.get(name, [])
            if not selected:
                raise ValueError(f"Recommended PI is absent from the ECCV snapshot: {name}")

            topic_counts = Counter(str(p["topic"]) for p in selected)
            coauthor_counts = Counter(
                str(author)
                for p in selected
                for author in p["authors"]
                if str(author) != name
            )
            axis_counts = []
            for label, pattern in APRL_AXES:
                count = sum(
                    bool(re.search(pattern, f'{p["title"]} {p["topic"]}', flags=re.IGNORECASE))
                    for p in selected
                )
                if count:
                    axis_counts.append({"name": label, "count": count})
            axis_counts.sort(key=lambda item: (-int(item["count"]), str(item["name"])))

            theme_candidates = [topic_name for topic_name, _ in topic_counts.most_common(5)]
            theme_candidates.extend(str(item["name"]) for item in axis_counts)
            word_counts = Counter(
                token.lower()
                for p in selected
                for token in re.findall(r"[A-Za-z][A-Za-z-]{3,}", str(p["title"]))
                if token.lower() not in stopwords
            )
            theme_candidates.extend(word.title() for word, _ in word_counts.most_common(12))
            themes: list[str] = []
            for candidate in theme_candidates:
                if candidate not in themes:
                    themes.append(candidate)
                if len(themes) == 5:
                    break

            def aprl_hits(paper: dict[str, object]) -> int:
                text = f'{paper["title"]} {paper["topic"]}'
                return sum(bool(re.search(pattern, text, flags=re.IGNORECASE)) for _, pattern in APRL_AXES)

            ranked = sorted(
                selected,
                key=lambda p: (
                    -int(bool(p["authors"] and p["authors"][-1] == name)),
                    -aprl_hits(p),
                    int(p["id"]),
                ),
            )
            representatives: list[int] = []
            seen_topics: set[str] = set()
            for paper in ranked:
                paper_topic = str(paper["topic"])
                if paper_topic not in seen_topics:
                    representatives.append(int(paper["id"]))
                    seen_topics.add(paper_topic)
                if len(representatives) == 3:
                    break
            for paper in ranked:
                if int(paper["id"]) not in representatives:
                    representatives.append(int(paper["id"]))
                if len(representatives) == min(3, len(selected)):
                    break

            hit_total = sum(int(item["count"]) for item in axis_counts)
            overlap = "High" if hit_total >= max(2, len(selected)) else "Medium" if hit_total else "Broader radar"
            profiles.append(
                {
                    "name": name,
                    "stars": stars,
                    "paper_ids": [int(p["id"]) for p in selected],
                    "total": len(selected),
                    "last_author": sum(bool(p["authors"] and p["authors"][-1] == name) for p in selected),
                    "unique_first_authors": len({str(p["authors"][0]) for p in selected if p["authors"] and p["authors"][0] != name}),
                    "topic_diversity": len(topic_counts),
                    "topics": [{"name": topic_name, "count": count} for topic_name, count in topic_counts.most_common()],
                    "themes": themes,
                    "axes": axis_counts,
                    "overlap": overlap,
                    "coauthors": [{"name": coauthor, "count": count} for coauthor, count in coauthor_counts.most_common(8)],
                    "representative_ids": representatives,
                }
            )
    return profiles


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def parse(source: Path) -> list[dict[str, object]]:
    soup = BeautifulSoup(source.read_text(encoding="utf-8"), "html.parser")
    rows = soup.select("table.elc-table tr:not(.elc-head)")
    papers: list[dict[str, object]] = []
    for row_number, row in enumerate(rows, start=1):
        cells = row.find_all("td", recursive=False)
        link = cells[0].find("a") if cells else None
        if len(cells) != 3 or link is None:
            raise ValueError(f"Unexpected paper row structure at row {row_number}")

        author_node = cells[0].find("i")
        author_text = clean(author_node.get_text(" ", strip=True)) if author_node else ""
        authors = [clean(name) for name in author_text.split("⋅") if clean(name)]
        where_parts = [clean(node.get_text(" ", strip=True)) for node in cells[2].select(".elc-where-part")]

        def part(prefix: str, suffix: str = "") -> str:
            value = next((item[len(prefix):] for item in where_parts if item.startswith(prefix)), "")
            if suffix and value.endswith(suffix):
                value = value[: -len(suffix)]
            return clean(value)

        papers.append(
            {
                "id": row_number,
                "title": clean(link.get_text(" ", strip=True)),
                "authors": authors,
                "topic": clean(cells[1].get_text(" ", strip=True)) or "Topic not listed",
                "room": part("In Room:"),
                "poster_location": part("Poster Location:"),
                "time": part("at "),
                "session": part("in ", ".") or "Unscheduled",
                "url": link.get("href", ""),
            }
        )
    if not papers:
        raise ValueError("No ECCV paper rows found")
    return papers


def build_html(papers: list[dict[str, object]], metadata: dict[str, object]) -> str:
    topics = Counter(str(p["topic"]) for p in papers)
    sessions = Counter(str(p["session"]) for p in papers)
    authors = {name for p in papers for name in p["authors"]}
    lab_profiles = build_lab_profiles(papers)
    paper_json = json.dumps(papers, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    topic_json = json.dumps(topics.most_common(), ensure_ascii=False, separators=(",", ":"))
    lab_json = json.dumps(lab_profiles, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    meta_json = json.dumps(metadata, ensure_ascii=False, separators=(",", ":"))

    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Search and browse {len(papers):,} ECCV 2026 accepted papers by title, author, topic, and poster session.">
<title>ECCV 2026 Paper Explorer</title>
<style>
:root {{ --bg:#f5f5f7; --panel:#fff; --text:#1d1d1f; --muted:#6e6e73; --line:#d2d2d7; --soft:#e8e8ed; --blue:#0066cc; --blue-soft:#eef6ff; --purple:#6d45c7; --shadow:0 1px 3px rgba(0,0,0,.06),0 10px 30px rgba(0,0,0,.045); --font:-apple-system,BlinkMacSystemFont,"SF Pro Text","Segoe UI",Inter,system-ui,sans-serif; }}
* {{ box-sizing:border-box; }} html {{ scroll-behavior:smooth; }} body {{ margin:0;background:var(--bg);color:var(--text);font-family:var(--font);font-size:15px;line-height:1.5; }}
a {{ color:var(--blue);text-decoration:none; }} a:hover {{ text-decoration:underline; }} button,input,select {{ font:inherit; }}
.topbar {{ position:sticky;top:0;z-index:20;background:rgba(245,245,247,.86);backdrop-filter:blur(18px);border-bottom:1px solid var(--soft); }}
.topbar-inner {{ max-width:1440px;margin:auto;padding:12px 24px;display:flex;align-items:center;gap:12px; }} .brand {{ font-weight:750; }} .topmeta {{ color:var(--muted);font-size:13px; }} .toplinks {{ margin-left:auto;display:flex;gap:8px; }}
.pill {{ padding:5px 10px;border:1px solid var(--line);border-radius:999px;background:#fff;color:var(--text);font-size:12px; }}
.wrap {{ max-width:1440px;margin:auto;padding:38px 24px 64px; }} .hero {{ display:grid;grid-template-columns:minmax(0,1fr) minmax(460px,.72fr);gap:28px;align-items:end;margin-bottom:24px; }}
.eyebrow {{ color:var(--blue);font-size:13px;font-weight:750;text-transform:uppercase;letter-spacing:.08em; }} h1 {{ margin:6px 0 12px;font-size:52px;line-height:1.02;letter-spacing:-.035em; }} .lede {{ margin:0;max-width:760px;font-size:18px;color:#424245; }}
.stats {{ display:grid;grid-template-columns:repeat(4,1fr);gap:9px; }} .stat {{ background:var(--panel);border:1px solid var(--soft);border-radius:12px;padding:14px;box-shadow:var(--shadow); }} .stat b {{ display:block;font-size:25px;line-height:1.1; }} .stat span {{ display:block;margin-top:5px;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.05em; }}
.notice {{ margin:0 0 20px;padding:12px 14px;border:1px solid #cce3fb;border-radius:10px;background:var(--blue-soft);color:#234f78;font-size:13px; }}
.lab-radar {{ scroll-margin-top:74px;margin:0 0 26px; }} .lab-head {{ display:flex;justify-content:space-between;gap:24px;align-items:end;margin:0 0 14px; }} .lab-head h2 {{ margin:0 0 4px;font-size:28px;letter-spacing:-.025em; }} .lab-copy {{ margin:0;max-width:920px;color:var(--muted);font-size:13px; }}
.lab-controls {{ display:flex;align-items:center;gap:12px;margin-bottom:10px; }} .star-tabs {{ display:flex;gap:5px;padding:5px;border:1px solid var(--soft);border-radius:12px;background:#ececf1; }} .star-tab {{ border:0;border-radius:8px;background:transparent;padding:9px 14px;color:#343438;cursor:pointer;font-size:12px;font-weight:750;white-space:nowrap; }} .star-tab:hover {{ background:rgba(255,255,255,.65); }} .star-tab.active {{ background:var(--blue);color:#fff;box-shadow:0 3px 10px rgba(0,102,204,.26); }} .lab-search {{ margin-left:auto;max-width:360px; }}
.lab-status {{ min-height:20px;margin:0 0 8px;color:var(--muted);font-size:12px; }} .lab-grid {{ display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px; }} .lab-card {{ position:relative;padding:16px 17px;border:1px solid var(--soft);border-radius:13px;background:#fff;box-shadow:var(--shadow);cursor:pointer;transition:border-color .16s,transform .16s,box-shadow .16s; }} .lab-card:hover {{ transform:translateY(-1px);border-color:#a9ccef;box-shadow:0 6px 20px rgba(0,70,140,.09); }} .lab-card:focus-visible {{ outline:3px solid rgba(0,102,204,.22);outline-offset:2px; }} .lab-card.selected {{ border-color:var(--blue);box-shadow:0 0 0 1px var(--blue),0 7px 24px rgba(0,102,204,.1); }} .lab-card-head {{ display:flex;gap:12px;align-items:flex-start; }} .lab-name {{ margin:0;font-size:18px;line-height:1.25; }} .lab-source {{ color:var(--muted);font-size:11px; }} .stars {{ margin-left:auto;color:#d67700;background:#fff3df;border:1px solid #ffe0ad;border-radius:999px;padding:4px 9px;font-size:12px;font-weight:800;letter-spacing:.04em;white-space:nowrap; }}
.lab-metrics {{ display:grid;grid-template-columns:repeat(4,1fr);gap:7px;margin:12px 0; }} .lab-metric {{ padding:9px;background:#f7f7f9;border-radius:9px; }} .lab-metric b {{ display:block;font-size:19px;line-height:1.1; }} .lab-metric span {{ display:block;margin-top:3px;color:var(--muted);font-size:10px;line-height:1.25; }} .lab-line {{ margin:6px 0;color:#424245;font-size:12px;line-height:1.45; }} .lab-line b {{ margin-right:5px;color:var(--muted);font-size:10px;letter-spacing:.05em;text-transform:uppercase; }} .rep-preview {{ overflow:hidden;text-overflow:ellipsis;white-space:nowrap; }}
.lab-detail {{ scroll-margin-top:74px;margin:14px 0 0;padding:20px; }} .detail-head {{ display:flex;align-items:flex-start;gap:16px;border-bottom:1px solid var(--soft);padding-bottom:15px; }} .detail-head h3 {{ margin:0;font-size:25px; }} .detail-head p {{ margin:4px 0 0;color:var(--muted);font-size:12px; }} .detail-actions {{ margin-left:auto;display:flex;gap:8px;align-items:center; }} .load-papers {{ border:0;border-radius:9px;background:var(--blue);color:#fff;padding:9px 12px;cursor:pointer;font-weight:750; }} .load-papers:hover {{ background:#0054a8; }} .detail-grid {{ display:grid;grid-template-columns:.85fr .9fr 1.25fr;gap:18px;margin-top:18px; }} .detail-block h4 {{ margin:0 0 10px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted); }} .topic-row {{ display:grid;grid-template-columns:minmax(0,1fr) 34px;gap:8px;align-items:center;margin:8px 0; }} .topic-row span {{ overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px; }} .topic-row b {{ text-align:right;font-size:11px; }} .topic-track {{ grid-column:1/-1;height:5px;margin-top:-5px;background:#eeeef2;border-radius:999px;overflow:hidden; }} .topic-track i {{ display:block;height:100%;background:linear-gradient(90deg,var(--blue),var(--purple));border-radius:inherit; }} .network {{ width:100%;height:230px;border:1px solid var(--soft);border-radius:10px;background:#fbfbfd; }} .detail-paper {{ display:block;padding:9px 0;border-bottom:1px solid var(--soft);color:var(--text);font-size:12px;line-height:1.4; }} .detail-paper:hover {{ color:var(--blue);text-decoration:none; }} .detail-paper:last-child {{ border-bottom:0; }} .rep-badge {{ display:inline-block;margin-right:6px;border-radius:999px;background:#fff1d8;color:#9a5200;padding:2px 6px;font-size:9px;font-weight:800;text-transform:uppercase; }}
.dashboard {{ display:grid;grid-template-columns:320px minmax(0,1fr);gap:18px;align-items:start; }} .panel {{ background:var(--panel);border:1px solid var(--soft);border-radius:12px;box-shadow:var(--shadow); }}
.sidebar {{ position:sticky;top:64px;padding:18px; }} .sidebar h2,.content h2 {{ margin:0 0 14px;font-size:18px; }} label {{ display:block;margin:14px 0 6px;font-size:12px;color:var(--muted);font-weight:700;text-transform:uppercase;letter-spacing:.04em; }}
input,select {{ width:100%;border:1px solid var(--line);border-radius:8px;background:#fff;padding:10px 11px;color:var(--text); }} input:focus,select:focus {{ outline:3px solid rgba(0,102,204,.18);border-color:var(--blue); }}
.search-combine {{ display:grid;grid-template-columns:82px minmax(0,1fr);gap:7px;margin-top:7px; }} .search-combine select {{ padding-left:9px;font-weight:800;color:#07589f;background:var(--blue-soft); }}
.clear {{ width:100%;margin-top:14px;border:1px solid var(--line);border-radius:8px;background:#fff;padding:9px;cursor:pointer;font-weight:650; }} .clear:hover {{ border-color:var(--blue);color:var(--blue); }}
.mini {{ margin-top:18px;padding-top:14px;border-top:1px solid var(--soft); }} .mini-title {{ display:flex;justify-content:space-between;gap:8px;font-size:12px;margin:8px 0 4px; }} .bar {{ height:6px;background:#eeeef2;border-radius:999px;overflow:hidden; }} .bar > i {{ display:block;height:100%;background:linear-gradient(90deg,var(--blue),var(--purple));border-radius:inherit; }}
.content {{ min-width:0; }} .toolbar {{ display:flex;align-items:center;gap:10px;padding:14px 16px;margin-bottom:12px; }} .result-count {{ font-weight:750; }} .toolbar .muted {{ color:var(--muted);font-size:13px; }} .toolbar-spacer {{ margin-left:auto; }} .toolbar select {{ width:auto;padding:7px 28px 7px 9px; }}
.papers {{ display:grid;gap:10px; }} .paper {{ padding:17px 18px; }} .paper-top {{ display:flex;gap:10px;align-items:flex-start; }} .paper-index {{ flex:0 0 auto;min-width:34px;padding:3px 7px;border-radius:6px;background:#f0f0f4;color:var(--muted);font:650 11px/1.5 ui-monospace,monospace;text-align:center; }} .paper h3 {{ margin:0;font-size:18px;line-height:1.3;letter-spacing:-.01em; }} .authors {{ margin:8px 0;color:#424245;font-size:13px; }} .author-button {{ border:0;background:transparent;padding:1px 2px;border-radius:4px;color:inherit;cursor:pointer;font:inherit; }} .author-button:hover {{ background:var(--blue-soft);color:var(--blue);text-decoration:underline; }} .selected-author {{ background:#ffe66b;border-radius:4px;box-shadow:0 0 0 2px #ffe66b;color:#3b2f00;font-weight:800; }} .search-hit {{ background:#ffe66b;color:#3b2f00;border-radius:2px;padding:0 1px;font-weight:750; }}
.chips {{ display:flex;flex-wrap:wrap;gap:6px;margin-top:11px; }} .chip {{ border:1px solid var(--soft);background:#fafafa;border-radius:999px;padding:4px 8px;color:#515154;font-size:11px; }} .chip.topic {{ background:var(--blue-soft);border-color:#d5e9ff;color:#07589f; }} .official {{ margin-left:auto;white-space:nowrap;font-size:12px;font-weight:700; }}
.empty {{ padding:44px;text-align:center;color:var(--muted); }} .pager {{ display:flex;justify-content:center;align-items:center;gap:8px;margin-top:16px; }} .pager button {{ border:1px solid var(--line);border-radius:7px;background:#fff;padding:8px 12px;cursor:pointer; }} .pager button:disabled {{ opacity:.38;cursor:not-allowed; }} .page-label {{ min-width:120px;text-align:center;color:var(--muted);font-size:13px; }}
.footer {{ margin-top:28px;padding-top:18px;border-top:1px solid var(--line);display:flex;justify-content:space-between;gap:12px;color:var(--muted);font-size:12px; }} mark {{ background:#fff1a8;color:inherit;padding:0; }}
@media(max-width:1050px) {{ .hero {{ grid-template-columns:1fr; }} .dashboard {{ grid-template-columns:270px minmax(0,1fr); }} .detail-grid {{ grid-template-columns:1fr 1fr; }} .detail-block:last-child {{ grid-column:1/-1; }} }}
@media(max-width:760px) {{ .wrap,.topbar-inner {{ padding-left:14px;padding-right:14px; }} .brand {{ display:none; }} .toplinks {{ margin-left:0;width:100%;overflow-x:auto; }} .toplinks .pill {{ flex:0 0 auto; }} h1 {{ font-size:38px; }} .stats {{ grid-template-columns:repeat(2,1fr); }} .lab-head {{ display:block; }} .lab-controls {{ display:block; }} .star-tabs {{ overflow-x:auto; }} .lab-search {{ max-width:none;margin:9px 0 0; }} .lab-grid {{ grid-template-columns:1fr; }} .lab-metrics {{ grid-template-columns:repeat(2,1fr); }} .detail-head {{ display:block; }} .detail-actions {{ margin:10px 0 0; }} .detail-grid {{ grid-template-columns:1fr; }} .detail-block:last-child {{ grid-column:auto; }} .dashboard {{ grid-template-columns:1fr; }} .sidebar {{ position:static; }} .topmeta {{ display:none; }} .official {{ margin-left:0; }} .paper-top {{ flex-wrap:wrap; }} .toolbar {{ flex-wrap:wrap; }} .toolbar-spacer {{ display:none; }} .toolbar select {{ width:100%; }} .footer {{ flex-direction:column; }} }}
</style>
</head>
<body>
<header class="topbar"><div class="topbar-inner"><div class="brand">ECCV 2026 Explorer</div><div class="topmeta">September 8–12 · Malmö, Sweden</div><nav class="toplinks" aria-label="Page sections"><a class="pill" href="#lab-radar">PI / Lab Radar</a><a class="pill" href="#paper-explorer">Find papers</a><a class="pill" href="https://eccv.ecva.net/Conferences/2026/AcceptedPapers">Official list</a><a class="pill" href="https://github.com/gisbi-kim/eccv2026-explorer">GitHub</a></nav></div></header>
<main class="wrap">
  <section class="hero"><div><div class="eyebrow">19th European Conference on Computer Vision</div><h1>ECCV 2026 Paper Explorer</h1><p class="lede">Browse the accepted-paper program by title, author, research topic, and poster session. Every paper links back to its official ECCV page.</p></div>
  <div class="stats"><div class="stat"><b>{len(papers):,}</b><span>Papers</span></div><div class="stat"><b>{len(topics)}</b><span>Topics</span></div><div class="stat"><b>{len(authors):,}</b><span>Unique author names</span></div><div class="stat"><b>{len(sessions) - (1 if 'Unscheduled' in sessions else 0)}</b><span>Poster sessions</span></div></div></section>
  <p class="notice">Data snapshot: the official ECCV 2026 accepted-paper page saved on August 21, 2026. Schedule details may change; use each paper’s official page for the latest information.</p>
  <section class="lab-radar" id="lab-radar">
    <div class="lab-head"><div><div class="eyebrow">ECCV-only research radar</div><h2>PI / Lab Radar</h2><p class="lab-copy">100 recommended authors grouped by <b>APRL relevance</b>: ★★★ closest (20), ★★ adjacent (30), and ★ broader radar (50). Stars show connection to APRL research priorities—not the quality or standing of a person or lab. The official ECCV list does not identify affiliations or PI roles, so this view does not infer them; last-author is used only as an imperfect proxy.</p></div></div>
    <div class="lab-controls"><div class="star-tabs" role="group" aria-label="APRL relevance"><button class="star-tab active" data-stars="3" type="button">★★★ Closest · 20</button><button class="star-tab" data-stars="2" type="button">★★ Adjacent · 30</button><button class="star-tab" data-stars="1" type="button">★ Broader radar · 50</button><button class="star-tab" data-stars="all" type="button">All 100</button></div><input class="lab-search" id="labSearch" type="search" placeholder="Search author, theme, topic, or paper…" autocomplete="off"></div>
    <p class="lab-status" id="labStatus"></p><div class="lab-grid" id="labGrid"></div><article class="panel lab-detail" id="labDetail" aria-live="polite"></article>
  </section>
  <section class="dashboard" id="paper-explorer">
    <aside class="panel sidebar"><h2>Explore papers</h2><label for="search">Search title or author</label><input id="search" type="search" placeholder="First search term" autocomplete="off"><div class="search-combine"><select id="searchMode" aria-label="Combine search terms"><option value="and">AND</option><option value="or">OR</option></select><input id="search2" type="search" placeholder="Second search term" aria-label="Second search term" autocomplete="off"></div><label for="topic">Topic</label><select id="topic"><option value="">All topics</option></select><label for="session">Poster session</label><select id="session"><option value="">All sessions</option></select><button class="clear" id="clear" type="button">Reset filters</button><div class="mini"><h2>Largest topics</h2><div id="topicBars"></div></div></aside>
    <div class="content"><div class="panel toolbar"><span class="result-count" id="resultCount"></span><span class="muted">matching papers</span><span class="toolbar-spacer"></span><select id="pageSize" aria-label="Papers per page"><option value="100">100 per page</option><option value="200">200 per page</option><option value="500">500 per page</option><option value="1000">1,000 per page</option><option value="2000">2,000 per page</option><option value="3000" selected>3,000 per page</option></select><select id="sort" aria-label="Sort papers"><option value="source">Official order</option><option value="title">Title A–Z</option><option value="topic">Topic A–Z</option></select></div><div class="papers" id="papers"></div><div class="pager"><button id="prev" type="button">Previous</button><span class="page-label" id="pageLabel"></span><button id="next" type="button">Next</button></div></div>
  </section>
  <footer class="footer"><span>Source: official ECCV 2026 accepted-paper list</span><span>Conference: September 8–12, 2026 · Malmö Arena and Malmömässan</span></footer>
</main>
<script id="paperData" type="application/json">{paper_json}</script>
<script id="topicData" type="application/json">{topic_json}</script>
<script id="labData" type="application/json">{lab_json}</script>
<script id="buildMetadata" type="application/json">{meta_json}</script>
<script>
const papers=JSON.parse(document.getElementById('paperData').textContent);const topics=JSON.parse(document.getElementById('topicData').textContent);const labs=JSON.parse(document.getElementById('labData').textContent);
const $=id=>document.getElementById(id);const search=$('search'),search2=$('search2'),searchMode=$('searchMode'),topic=$('topic'),session=$('session'),pageSize=$('pageSize'),sort=$('sort'),paperBox=$('papers');let page=1,exactAuthor='',activeStars='3',selectedLab=labs[0].name;
const esc=s=>String(s).replace(/[&<>"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
const paperMap=new Map(papers.map(p=>[p.id,p]));const labMap=new Map(labs.map(l=>[l.name,l]));const allAuthorNames=new Set(papers.flatMap(p=>p.authors));
const activeSearchTerms=()=>exactAuthor?[]:[search.value.trim(),search2.value.trim()].filter(Boolean);
function highlightText(value,terms){{const needles=[...new Set(terms.filter(Boolean))].sort((a,b)=>b.length-a.length);if(!needles.length)return esc(value);let chunks=[{{text:String(value),hit:false}}];needles.forEach(needle=>{{const foldedNeedle=needle.toLocaleLowerCase();chunks=chunks.flatMap(chunk=>{{if(chunk.hit)return[chunk];const pieces=[],folded=chunk.text.toLocaleLowerCase();let cursor=0,index;while((index=folded.indexOf(foldedNeedle,cursor))>=0){{if(index>cursor)pieces.push({{text:chunk.text.slice(cursor,index),hit:false}});pieces.push({{text:chunk.text.slice(index,index+needle.length),hit:true}});cursor=index+needle.length;}}if(cursor<chunk.text.length)pieces.push({{text:chunk.text.slice(cursor),hit:false}});return pieces.length?pieces:[chunk];}});}});return chunks.map(chunk=>chunk.hit?`<mark class="search-hit">${{esc(chunk.text)}}</mark>`:esc(chunk.text)).join('');}}
const authorMarkup=authors=>authors.map(author=>{{const selected=exactAuthor===author?' selected-author':'';const label=selected?esc(author):highlightText(author,activeSearchTerms());return `<button class="author-button${{selected}}" type="button" data-author="${{esc(author)}}" title="Show papers by ${{esc(author)}}">${{label}}</button>`;}}).join(' · ');
const unique=key=>[...new Set(papers.map(p=>p[key]))].sort((a,b)=>a.localeCompare(b));
topics.forEach(([name,count])=>topic.insertAdjacentHTML('beforeend',`<option value="${{esc(name)}}">${{esc(name)}} (${{count}})</option>`));
unique('session').forEach(name=>session.insertAdjacentHTML('beforeend',`<option value="${{esc(name)}}">${{esc(name)}}</option>`));
const maxTopic=topics[0][1];$('topicBars').innerHTML=topics.slice(0,8).map(([name,count])=>`<div><div class="mini-title"><span>${{esc(name)}}</span><b>${{count}}</b></div><div class="bar"><i style="width:${{count/maxTopic*100}}%"></i></div></div>`).join('');
function updateURL(){{const q=new URLSearchParams();if(search.value.trim())q.set('q',search.value.trim());if(search2.value.trim()){{q.set('q2',search2.value.trim());q.set('op',searchMode.value);}}if(topic.value)q.set('topic',topic.value);if(session.value)q.set('session',session.value);if(pageSize.value!=='3000')q.set('size',pageSize.value);if(sort.value!=='source')q.set('sort',sort.value);history.replaceState(null,'',q.size?'?'+q.toString():location.pathname);}}
function filtered(){{const q1=search.value.trim().toLocaleLowerCase(),q2=search2.value.trim().toLocaleLowerCase();let list=papers.filter(p=>{{const haystack=(p.title+' '+p.authors.join(' ')).toLocaleLowerCase();const queryMatch=exactAuthor?p.authors.includes(exactAuthor):(!q1&&!q2)||(!q2&&haystack.includes(q1))||(!q1&&haystack.includes(q2))||(searchMode.value==='and'?haystack.includes(q1)&&haystack.includes(q2):haystack.includes(q1)||haystack.includes(q2));return queryMatch&&(!topic.value||p.topic===topic.value)&&(!session.value||p.session===session.value);}});if(sort.value==='title')list.sort((a,b)=>a.title.localeCompare(b.title));if(sort.value==='topic')list.sort((a,b)=>a.topic.localeCompare(b.topic)||a.title.localeCompare(b.title));return list;}}
function render(){{const list=filtered(),perPage=Number(pageSize.value),pages=Math.max(1,Math.ceil(list.length/perPage));page=Math.min(page,pages);const shown=list.slice((page-1)*perPage,page*perPage);$('resultCount').textContent=list.length.toLocaleString();$('pageLabel').textContent=`Page ${{page.toLocaleString()}} of ${{pages.toLocaleString()}}`;$('prev').disabled=page<=1;$('next').disabled=page>=pages;
paperBox.innerHTML=shown.length?shown.map(p=>`<article class="panel paper"><div class="paper-top"><span class="paper-index">${{p.id}}</span><div><h3>${{highlightText(p.title,activeSearchTerms())}}</h3><p class="authors">${{authorMarkup(p.authors)}}</p><div class="chips"><span class="chip topic">${{esc(p.topic)}}</span>${{p.session?`<span class="chip">${{esc(p.session)}}</span>`:''}}${{p.time?`<span class="chip">${{esc(p.time)}}</span>`:''}}${{p.room?`<span class="chip">Room ${{esc(p.room)}}</span>`:''}}${{p.poster_location?`<span class="chip">Poster ${{esc(p.poster_location)}}</span>`:''}}</div></div><a class="official" href="${{esc(p.url)}}" target="_blank" rel="noopener">Official page ↗</a></div></article>`).join(''):'<div class="panel empty">No papers match these filters.</div>';updateURL();}}
function profileSearchText(profile){{return [profile.name,...profile.themes,...profile.topics.map(t=>t.name),...profile.paper_ids.map(id=>paperMap.get(id).title)].join(' ').toLocaleLowerCase();}}
function labCard(profile){{const reps=profile.representative_ids.slice(0,2).map(id=>paperMap.get(id).title).join(' · ');const axes=profile.axes.slice(0,3).map(a=>`${{a.name}} (${{a.count}})`).join(' · ')||'Broader computer-vision radar';return `<article class="lab-card${{profile.name===selectedLab?' selected':''}}" tabindex="0" role="button" data-lab="${{esc(profile.name)}}" aria-label="Open ${{esc(profile.name)}} lab view"><div class="lab-card-head"><div><h3 class="lab-name">${{esc(profile.name)}}</h3><div class="lab-source">ECCV 2026 accepted-paper author</div></div><span class="stars" aria-label="${{profile.stars}} stars APRL relevance">${{'★'.repeat(profile.stars)}}</span></div><div class="lab-metrics"><div class="lab-metric"><b>${{profile.total}}</b><span>ECCV26 papers</span></div><div class="lab-metric"><b>${{profile.last_author}}</b><span>last-author</span></div><div class="lab-metric"><b>${{profile.unique_first_authors}}</b><span>unique first authors</span></div><div class="lab-metric"><b>${{profile.topic_diversity}}</b><span>topic diversity</span></div></div><p class="lab-line"><b>Themes</b>${{profile.themes.slice(0,5).map(esc).join(' · ')}}</p><p class="lab-line"><b>Your overlap</b>${{esc(profile.overlap)}} · ${{esc(axes)}}</p><p class="lab-line rep-preview"><b>Start with</b>${{esc(reps)}}</p></article>`;}}
function renderLabGrid(){{const query=$('labSearch').value.trim().toLocaleLowerCase();const visible=labs.filter(profile=>(activeStars==='all'||String(profile.stars)===activeStars)&&(!query||profileSearchText(profile).includes(query)));$('labStatus').textContent=`${{visible.length}} recommended authors shown · official topic diversity · click a card to load all matching papers below`;$('labGrid').innerHTML=visible.length?visible.map(labCard).join(''):'<div class="panel empty">No recommended authors match this search.</div>';$('labGrid').querySelectorAll('.lab-card').forEach(card=>{{const open=()=>{{selectLab(card.dataset.lab,true);requestAnimationFrame(()=>$('labDetail').scrollIntoView({{behavior:'smooth',block:'start'}}));}};card.addEventListener('click',open);card.addEventListener('keydown',event=>{{if(event.key==='Enter'||event.key===' '){{event.preventDefault();open();}}}});}});}}
function drawNetwork(profile){{const canvas=$('networkCanvas');if(!canvas)return;const rect=canvas.getBoundingClientRect(),ratio=window.devicePixelRatio||1,width=Math.max(280,rect.width),height=230;canvas.width=width*ratio;canvas.height=height*ratio;const ctx=canvas.getContext('2d');ctx.scale(ratio,ratio);ctx.clearRect(0,0,width,height);const cx=width/2,cy=height/2;ctx.font='11px '+getComputedStyle(document.body).fontFamily;ctx.textAlign='center';ctx.textBaseline='middle';profile.coauthors.forEach((coauthor,index)=>{{const angle=-Math.PI/2+index*(Math.PI*2/profile.coauthors.length),x=cx+Math.cos(angle)*width*.34,y=cy+Math.sin(angle)*height*.34;ctx.strokeStyle='#bfd6ee';ctx.lineWidth=1+Math.min(4,coauthor.count)*.45;ctx.beginPath();ctx.moveTo(cx,cy);ctx.lineTo(x,y);ctx.stroke();ctx.fillStyle='#eaf4ff';ctx.beginPath();ctx.arc(x,y,8+Math.min(5,coauthor.count),0,Math.PI*2);ctx.fill();ctx.strokeStyle='#76a9dc';ctx.lineWidth=1;ctx.stroke();ctx.fillStyle='#343438';ctx.fillText(coauthor.name.length>18?coauthor.name.slice(0,16)+'…':coauthor.name,x,y+(y<cy?-18:18));ctx.fillStyle='#6e6e73';ctx.fillText(String(coauthor.count),x,y);}});ctx.fillStyle='#0066cc';ctx.beginPath();ctx.arc(cx,cy,23,0,Math.PI*2);ctx.fill();ctx.fillStyle='#fff';ctx.font='700 11px '+getComputedStyle(document.body).fontFamily;const centerName=profile.name.split(' ').slice(-1)[0];ctx.fillText(centerName.length>10?centerName.slice(0,9)+'…':centerName,cx,cy);}}
function renderLabDetail(profile){{const maxTopic=Math.max(...profile.topics.map(t=>t.count));const reps=new Set(profile.representative_ids);const ordered=[...profile.paper_ids].sort((a,b)=>Number(reps.has(b))-Number(reps.has(a))||a-b);$('labDetail').innerHTML=`<div class="detail-head"><div><h3>${{esc(profile.name)}}</h3><p>${{'★'.repeat(profile.stars)}} APRL relevance · ${{profile.total}} ECCV 2026 papers · generated from the official ECCV-only snapshot</p></div><div class="detail-actions"><button class="load-papers" id="loadLabPapers" type="button">Show all ${{profile.total}} papers below ↓</button></div></div><div class="detail-grid"><section class="detail-block"><h4>Official topic distribution</h4>${{profile.topics.map(item=>`<div class="topic-row"><span title="${{esc(item.name)}}">${{esc(item.name)}}</span><b>${{item.count}}</b><div class="topic-track"><i style="width:${{item.count/maxTopic*100}}%"></i></div></div>`).join('')}}<h4 style="margin-top:18px">Research themes · automatic</h4><p class="lab-line">${{profile.themes.map(esc).join(' · ')}}</p><h4 style="margin-top:18px">APRL overlap</h4><p class="lab-line"><b>${{esc(profile.overlap)}}</b> ${{profile.axes.map(a=>`${{esc(a.name)}} (${{a.count}})`).join(' · ')||'Broader radar'}}</p></section><section class="detail-block"><h4>Top coauthor network</h4><canvas class="network" id="networkCanvas" role="img" aria-label="Top coauthor network for ${{esc(profile.name)}}"></canvas><p class="lab-line">Line weight and node count show shared ECCV 2026 papers. Top 8 coauthors only.</p></section><section class="detail-block"><h4>All ${{profile.total}} papers · representative picks first</h4>${{ordered.map(id=>{{const paper=paperMap.get(id);return `<a class="detail-paper" href="${{esc(paper.url)}}" target="_blank" rel="noopener">${{reps.has(id)?'<span class="rep-badge">Start here</span>':''}}${{esc(paper.title)}}<br><span class="lab-source">${{esc(paper.topic)}} · official page ↗</span></a>`;}}).join('')}}</section></div>`;$('loadLabPapers').addEventListener('click',()=>{{syncLabPapers(profile);document.getElementById('paper-explorer').scrollIntoView({{behavior:'smooth'}});}});requestAnimationFrame(()=>drawNetwork(profile));}}
function syncLabPapers(profile){{applyAuthorFilter(profile.name);}}
function applyAuthorFilter(author){{exactAuthor=author;search.value=author;search2.value='';searchMode.value='and';topic.value='';session.value='';pageSize.value='3000';sort.value='source';page=1;render();}}
function selectLab(name,syncPapers=false){{const profile=labMap.get(name);if(!profile)return;selectedLab=name;renderLabGrid();renderLabDetail(profile);if(syncPapers)syncLabPapers(profile);}}
document.querySelectorAll('.star-tab').forEach(button=>button.addEventListener('click',()=>{{activeStars=button.dataset.stars;document.querySelectorAll('.star-tab').forEach(tab=>tab.classList.toggle('active',tab===button));renderLabGrid();}}));
let labTimer;$('labSearch').addEventListener('input',()=>{{clearTimeout(labTimer);labTimer=setTimeout(renderLabGrid,100);}});
paperBox.addEventListener('click',event=>{{const button=event.target.closest('.author-button');if(!button)return;applyAuthorFilter(button.dataset.author);}});
let timer;[search,search2].forEach(input=>input.addEventListener('input',()=>{{exactAuthor='';clearTimeout(timer);timer=setTimeout(()=>{{page=1;render();}},100)}}));[searchMode,topic,session,pageSize,sort].forEach(el=>el.addEventListener('change',()=>{{if(el===searchMode)exactAuthor='';page=1;render();}}));$('clear').addEventListener('click',()=>{{exactAuthor='';search.value='';search2.value='';searchMode.value='and';topic.value='';session.value='';pageSize.value='3000';sort.value='source';page=1;render();search.focus();}});$('prev').addEventListener('click',()=>{{page--;render();scrollTo({{top:document.querySelector('.content').offsetTop-62,behavior:'smooth'}})}});$('next').addEventListener('click',()=>{{page++;render();scrollTo({{top:document.querySelector('.content').offsetTop-62,behavior:'smooth'}})}});
const params=new URLSearchParams(location.search);const allowedPageSizes=['100','200','500','1000','2000','3000'];search.value=params.get('q')||'';search2.value=params.get('q2')||'';searchMode.value=params.get('op')==='or'?'or':'and';exactAuthor=!search2.value&&allAuthorNames.has(search.value)?search.value:'';topic.value=params.get('topic')||'';session.value=params.get('session')||'';pageSize.value=allowedPageSizes.includes(params.get('size'))?params.get('size'):'3000';sort.value=params.get('sort')||'source';renderLabGrid();renderLabDetail(labMap.get(selectedLab));render();
</script>
</body></html>'''


def main() -> None:
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SOURCE
    if not source.is_file():
        raise FileNotFoundError(source)
    papers = parse(source)
    source_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()
    metadata = {
        "source_name": source.name,
        "source_url": "https://eccv.ecva.net/Conferences/2026/AcceptedPapers",
        "source_sha256": source_sha256,
        "source_last_modified": datetime.fromtimestamp(source.stat().st_mtime, tz=timezone.utc).isoformat(),
        "built_at": datetime.now(timezone.utc).isoformat(),
        "paper_count": len(papers),
    }
    DATA_OUT.parent.mkdir(parents=True, exist_ok=True)
    HTML_OUT.parent.mkdir(parents=True, exist_ok=True)
    DATA_OUT.write_text(json.dumps(papers, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    META_OUT.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    HTML_OUT.write_text(build_html(papers, metadata), encoding="utf-8")
    print(f"Parsed {len(papers):,} papers")
    print(f"Wrote {DATA_OUT}")
    print(f"Wrote {META_OUT}")
    print(f"Wrote {HTML_OUT}")


if __name__ == "__main__":
    main()
