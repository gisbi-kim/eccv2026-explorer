# ECCV 2026 Paper Explorer

Static, searchable explorer for the ECCV 2026 accepted-paper list.

Live site: <https://gisbi-kim.github.io/eccv2026-explorer/>

The interface follows the same compact, Apple Developer Docs-style direction as the CVPR 2026 Paper Explorer, adapted to the fields that ECCV publishes: title, authors, topic, poster session, presentation time, room, poster location, and official paper-page URL.

The paper list supports page sizes of 100, 200, 500, 1,000, 2,000, and 3,000 papers, with 3,000 as the default. Search accepts two title/author terms combined with AND or OR, highlights every visible match, and preserves search state in the page URL. Every author name in the results is clickable; selecting one clears conflicting filters and loads that exact author's papers.

## PI / Lab Radar

The ECCV-only research radar adds 100 recommended author views grouped by APRL relevance: three stars for the closest 20, two stars for 30 adjacent programs, and one star for a broader 50-author radar. Stars describe research overlap with APRL priorities, not the quality or standing of a person or lab.

Each profile is generated from the ECCV 2026 snapshot and includes total papers, last-author papers, unique first authors, official-topic diversity and distribution, 3–5 automatic themes, a top-coauthor network, and up to three representative papers. Clicking a profile clears conflicting paper filters and loads every ECCV 2026 paper containing that exact author name into the paper explorer below.

## Data provenance

- Official source page: <https://eccv.ecva.net/Conferences/2026/AcceptedPapers>
- Input snapshot: a browser-saved copy of the official list, supplied on August 21, 2026
- Parsed output: `data/eccv2026_papers.json`
- Build metadata and source SHA-256: `data/build_metadata.json`

The source snapshot is not committed because it contains a full saved webpage plus browser-generated assets. The normalized JSON contains only the public paper-list fields needed by the explorer.

## Build

```powershell
python scripts/build_explorer.py "C:\path\to\List of Accepted Papers.html"
python scripts/validate_build.py
```

Outputs:

```text
data/eccv2026_papers.json
data/build_metadata.json
output/eccv2026_explorer.html
```

The root `index.html` redirects to the generated explorer. The generated page is self-contained and does not require a backend.

## Validation boundary

- Paper count, topics, authors, links, and poster schedule come directly from the supplied official-page snapshot.
- The recommended-author set and APRL-relevance stars are a manually curated research-radar layer; profile metrics are then computed from ECCV 2026 data only.
- ECCV conference dates and location are shown as published on the official ECCV 2026 site.
- The official source does not label PI roles or affiliations. The explorer does not infer them, and last-author count is presented only as an imperfect proxy.
- The explorer does not combine ECCV with IROS or any other conference data, and it does not infer abstracts, acceptance rates, or paper types that are absent from the source list.
