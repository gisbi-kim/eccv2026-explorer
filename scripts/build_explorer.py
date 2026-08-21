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
    paper_json = json.dumps(papers, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    topic_json = json.dumps(topics.most_common(), ensure_ascii=False, separators=(",", ":"))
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
.dashboard {{ display:grid;grid-template-columns:320px minmax(0,1fr);gap:18px;align-items:start; }} .panel {{ background:var(--panel);border:1px solid var(--soft);border-radius:12px;box-shadow:var(--shadow); }}
.sidebar {{ position:sticky;top:64px;padding:18px; }} .sidebar h2,.content h2 {{ margin:0 0 14px;font-size:18px; }} label {{ display:block;margin:14px 0 6px;font-size:12px;color:var(--muted);font-weight:700;text-transform:uppercase;letter-spacing:.04em; }}
input,select {{ width:100%;border:1px solid var(--line);border-radius:8px;background:#fff;padding:10px 11px;color:var(--text); }} input:focus,select:focus {{ outline:3px solid rgba(0,102,204,.18);border-color:var(--blue); }}
.clear {{ width:100%;margin-top:14px;border:1px solid var(--line);border-radius:8px;background:#fff;padding:9px;cursor:pointer;font-weight:650; }} .clear:hover {{ border-color:var(--blue);color:var(--blue); }}
.mini {{ margin-top:18px;padding-top:14px;border-top:1px solid var(--soft); }} .mini-title {{ display:flex;justify-content:space-between;gap:8px;font-size:12px;margin:8px 0 4px; }} .bar {{ height:6px;background:#eeeef2;border-radius:999px;overflow:hidden; }} .bar > i {{ display:block;height:100%;background:linear-gradient(90deg,var(--blue),var(--purple));border-radius:inherit; }}
.content {{ min-width:0; }} .toolbar {{ display:flex;align-items:center;gap:10px;padding:14px 16px;margin-bottom:12px; }} .result-count {{ font-weight:750; }} .toolbar .muted {{ color:var(--muted);font-size:13px; }} .toolbar-spacer {{ margin-left:auto; }} .toolbar select {{ width:auto;padding:7px 28px 7px 9px; }}
.papers {{ display:grid;gap:10px; }} .paper {{ padding:17px 18px; }} .paper-top {{ display:flex;gap:10px;align-items:flex-start; }} .paper-index {{ flex:0 0 auto;min-width:34px;padding:3px 7px;border-radius:6px;background:#f0f0f4;color:var(--muted);font:650 11px/1.5 ui-monospace,monospace;text-align:center; }} .paper h3 {{ margin:0;font-size:18px;line-height:1.3;letter-spacing:-.01em; }} .authors {{ margin:8px 0;color:#424245;font-size:13px; }}
.chips {{ display:flex;flex-wrap:wrap;gap:6px;margin-top:11px; }} .chip {{ border:1px solid var(--soft);background:#fafafa;border-radius:999px;padding:4px 8px;color:#515154;font-size:11px; }} .chip.topic {{ background:var(--blue-soft);border-color:#d5e9ff;color:#07589f; }} .official {{ margin-left:auto;white-space:nowrap;font-size:12px;font-weight:700; }}
.empty {{ padding:44px;text-align:center;color:var(--muted); }} .pager {{ display:flex;justify-content:center;align-items:center;gap:8px;margin-top:16px; }} .pager button {{ border:1px solid var(--line);border-radius:7px;background:#fff;padding:8px 12px;cursor:pointer; }} .pager button:disabled {{ opacity:.38;cursor:not-allowed; }} .page-label {{ min-width:120px;text-align:center;color:var(--muted);font-size:13px; }}
.footer {{ margin-top:28px;padding-top:18px;border-top:1px solid var(--line);display:flex;justify-content:space-between;gap:12px;color:var(--muted);font-size:12px; }} mark {{ background:#fff1a8;color:inherit;padding:0; }}
@media(max-width:1050px) {{ .hero {{ grid-template-columns:1fr; }} .dashboard {{ grid-template-columns:270px minmax(0,1fr); }} }}
@media(max-width:760px) {{ .wrap,.topbar-inner {{ padding-left:14px;padding-right:14px; }} h1 {{ font-size:38px; }} .stats {{ grid-template-columns:repeat(2,1fr); }} .dashboard {{ grid-template-columns:1fr; }} .sidebar {{ position:static; }} .topmeta {{ display:none; }} .official {{ margin-left:0; }} .paper-top {{ flex-wrap:wrap; }} .toolbar {{ flex-wrap:wrap; }} .toolbar-spacer {{ display:none; }} .toolbar select {{ width:100%; }} .footer {{ flex-direction:column; }} }}
</style>
</head>
<body>
<header class="topbar"><div class="topbar-inner"><div class="brand">ECCV 2026 Explorer</div><div class="topmeta">September 8–12 · Malmö, Sweden</div><div class="toplinks"><a class="pill" href="https://eccv.ecva.net/Conferences/2026/AcceptedPapers">Official list</a><a class="pill" href="https://github.com/gisbi-kim/eccv2026-explorer">GitHub</a></div></div></header>
<main class="wrap">
  <section class="hero"><div><div class="eyebrow">19th European Conference on Computer Vision</div><h1>ECCV 2026 Paper Explorer</h1><p class="lede">Browse the accepted-paper program by title, author, research topic, and poster session. Every paper links back to its official ECCV page.</p></div>
  <div class="stats"><div class="stat"><b>{len(papers):,}</b><span>Papers</span></div><div class="stat"><b>{len(topics)}</b><span>Topics</span></div><div class="stat"><b>{len(authors):,}</b><span>Unique author names</span></div><div class="stat"><b>{len(sessions) - (1 if 'Unscheduled' in sessions else 0)}</b><span>Poster sessions</span></div></div></section>
  <p class="notice">Data snapshot: the official ECCV 2026 accepted-paper page saved on August 21, 2026. Schedule details may change; use each paper’s official page for the latest information.</p>
  <section class="dashboard">
    <aside class="panel sidebar"><h2>Explore papers</h2><label for="search">Search</label><input id="search" type="search" placeholder="Title or author" autocomplete="off"><label for="topic">Topic</label><select id="topic"><option value="">All topics</option></select><label for="session">Poster session</label><select id="session"><option value="">All sessions</option></select><button class="clear" id="clear" type="button">Reset filters</button><div class="mini"><h2>Largest topics</h2><div id="topicBars"></div></div></aside>
    <div class="content"><div class="panel toolbar"><span class="result-count" id="resultCount"></span><span class="muted">matching papers</span><span class="toolbar-spacer"></span><select id="pageSize" aria-label="Papers per page"><option value="100">100 per page</option><option value="200">200 per page</option><option value="500">500 per page</option><option value="1000">1,000 per page</option><option value="2000">2,000 per page</option><option value="3000" selected>3,000 per page</option></select><select id="sort" aria-label="Sort papers"><option value="source">Official order</option><option value="title">Title A–Z</option><option value="topic">Topic A–Z</option></select></div><div class="papers" id="papers"></div><div class="pager"><button id="prev" type="button">Previous</button><span class="page-label" id="pageLabel"></span><button id="next" type="button">Next</button></div></div>
  </section>
  <footer class="footer"><span>Source: official ECCV 2026 accepted-paper list</span><span>Conference: September 8–12, 2026 · Malmö Arena and Malmömässan</span></footer>
</main>
<script id="paperData" type="application/json">{paper_json}</script>
<script id="topicData" type="application/json">{topic_json}</script>
<script id="buildMetadata" type="application/json">{meta_json}</script>
<script>
const papers=JSON.parse(document.getElementById('paperData').textContent);const topics=JSON.parse(document.getElementById('topicData').textContent);
const $=id=>document.getElementById(id);const search=$('search'),topic=$('topic'),session=$('session'),pageSize=$('pageSize'),sort=$('sort'),paperBox=$('papers');let page=1;
const esc=s=>String(s).replace(/[&<>"']/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[c]));
const unique=key=>[...new Set(papers.map(p=>p[key]))].sort((a,b)=>a.localeCompare(b));
topics.forEach(([name,count])=>topic.insertAdjacentHTML('beforeend',`<option value="${{esc(name)}}">${{esc(name)}} (${{count}})</option>`));
unique('session').forEach(name=>session.insertAdjacentHTML('beforeend',`<option value="${{esc(name)}}">${{esc(name)}}</option>`));
const maxTopic=topics[0][1];$('topicBars').innerHTML=topics.slice(0,8).map(([name,count])=>`<div><div class="mini-title"><span>${{esc(name)}}</span><b>${{count}}</b></div><div class="bar"><i style="width:${{count/maxTopic*100}}%"></i></div></div>`).join('');
function updateURL(){{const q=new URLSearchParams();if(search.value.trim())q.set('q',search.value.trim());if(topic.value)q.set('topic',topic.value);if(session.value)q.set('session',session.value);if(pageSize.value!=='3000')q.set('size',pageSize.value);if(sort.value!=='source')q.set('sort',sort.value);history.replaceState(null,'',q.size?'?'+q.toString():location.pathname);}}
function filtered(){{const q=search.value.trim().toLocaleLowerCase();let list=papers.filter(p=>(!q||(p.title+' '+p.authors.join(' ')).toLocaleLowerCase().includes(q))&&(!topic.value||p.topic===topic.value)&&(!session.value||p.session===session.value));if(sort.value==='title')list.sort((a,b)=>a.title.localeCompare(b.title));if(sort.value==='topic')list.sort((a,b)=>a.topic.localeCompare(b.topic)||a.title.localeCompare(b.title));return list;}}
function render(){{const list=filtered(),perPage=Number(pageSize.value),pages=Math.max(1,Math.ceil(list.length/perPage));page=Math.min(page,pages);const shown=list.slice((page-1)*perPage,page*perPage);$('resultCount').textContent=list.length.toLocaleString();$('pageLabel').textContent=`Page ${{page.toLocaleString()}} of ${{pages.toLocaleString()}}`;$('prev').disabled=page<=1;$('next').disabled=page>=pages;
paperBox.innerHTML=shown.length?shown.map(p=>`<article class="panel paper"><div class="paper-top"><span class="paper-index">${{p.id}}</span><div><h3>${{esc(p.title)}}</h3><p class="authors">${{esc(p.authors.join(' · '))}}</p><div class="chips"><span class="chip topic">${{esc(p.topic)}}</span>${{p.session?`<span class="chip">${{esc(p.session)}}</span>`:''}}${{p.time?`<span class="chip">${{esc(p.time)}}</span>`:''}}${{p.room?`<span class="chip">Room ${{esc(p.room)}}</span>`:''}}${{p.poster_location?`<span class="chip">Poster ${{esc(p.poster_location)}}</span>`:''}}</div></div><a class="official" href="${{esc(p.url)}}" target="_blank" rel="noopener">Official page ↗</a></div></article>`).join(''):'<div class="panel empty">No papers match these filters.</div>';updateURL();}}
let timer;search.addEventListener('input',()=>{{clearTimeout(timer);timer=setTimeout(()=>{{page=1;render();}},100)}});[topic,session,pageSize,sort].forEach(el=>el.addEventListener('change',()=>{{page=1;render();}}));$('clear').addEventListener('click',()=>{{search.value='';topic.value='';session.value='';pageSize.value='3000';sort.value='source';page=1;render();search.focus();}});$('prev').addEventListener('click',()=>{{page--;render();scrollTo({{top:document.querySelector('.content').offsetTop-62,behavior:'smooth'}})}});$('next').addEventListener('click',()=>{{page++;render();scrollTo({{top:document.querySelector('.content').offsetTop-62,behavior:'smooth'}})}});
const params=new URLSearchParams(location.search);const allowedPageSizes=['100','200','500','1000','2000','3000'];search.value=params.get('q')||'';topic.value=params.get('topic')||'';session.value=params.get('session')||'';pageSize.value=allowedPageSizes.includes(params.get('size'))?params.get('size'):'3000';sort.value=params.get('sort')||'source';render();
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
