"""Surfer level for every spot, one spot at a time (docs/SPOT-DB.md, "level:").

Each spot gets the same fixed research, start to finish, before the next one:
the model searches the web for published hazards at that beach (a fixed list of
queries, in English and in the local language), and returns each hazard with the
page it came from and a verbatim sentence. The spot is then DONE - with findings
or with none - and is never researched again.

    rank      refresh the order from Google Analytics (spot_view events, last 90 days).
    research  run spots in order (most-visited first, then region by region).
              Gemini's free search first; when its daily quota runs out, Claude,
              until --budget dollars are spent. Resumable: done spots are skipped.
    verify    re-fetch every cited page; keep a finding only if its sentence is there.
    apply     set level: + hazards: in data/spots/*.yaml by the rule below, and
              write every kept source to data/levels/sources.json. Ends with ledger.
    ledger    note every spot as "researched" or "not researched" in
              data/levels/research.json and queue the rest in data/levels/queue.json.

Keys: ~/.config/rosa/gemini-key and ~/.config/rosa/anthropic-key (the key alone).
Run: uv run --project pipeline --with anthropic python tools/spot-level/level.py <cmd>
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import html
import json
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(__file__).resolve().parent / "work"
DONE = WORK / "done"  # one JSON per researched spot: the spot's record, never redone
PAGES = WORK / "pages"
# every spot, "researched" or "not researched". Tracked, because work/ is not: the record
# went with its worktree on 2026-12-07 and had to be rebuilt from session transcripts.
LEDGER = ROOT / "data" / "levels" / "research.json"
QUEUE = ROOT / "data" / "levels" / "queue.json"
FIRST = ["Spain"]  # owner's order 2026-12-07; after it, the country with the most spots first
KEYS = Path.home() / ".config" / "rosa"

GEMINI_MODEL = "gemini-3.5-flash"  # search is free only up to the account's quota (ai.google.dev/gemini-api/docs/pricing); a free-tier key has none
CLAUDE_MODEL = "claude-opus-5-5"
# Claude list prices (platform.claude.com/docs/en/about-claude/pricing): $/token in, out; $/search
CLAUDE_IN, CLAUDE_OUT, CLAUDE_SEARCH = 4.0 / 1e6, 20.0 / 1e6, 10.0 / 1000

TOPICS = ["rip current", "drowning", "lifeguard warning", "rocks reef danger", "strong current"]
KINDS = {
    "rip_currents",
    "strong_currents",
    "rocks",
    "shallow_reef",
    "heavy_shorebreak",
    "big_waves",
    "sharks",
    "stingers",
    "boat_traffic",
    "pollution",
    "access",
}
TYPES = {
    "lifeguard",
    "government",
    "tourism_board",
    "news",
    "wikipedia",
    "academic",
    "surf_guide",
    "other",
}
BANNED = re.compile(
    r"surfline|magicseaweed"
)  # CLAUDE.md legal red line: Surfline (and its MSW) never

PROMPT = """You research one surf spot's water hazards for a surf forecast app.

Spot: {name} ({town}, {region}, {country}), lat {lat}, lon {lon}. Break type: {break_type}.

Run these web searches, every one of them, in this order:
{queries}

Read the results. Report a hazard only when a page you found:
- is about THIS beach (same name and town or coast), not a namesake or a neighbouring beach, and
- states the hazard at this beach in a sentence you can copy word for word.

Sources: any reliable source - lifeguards, government, tourism boards, news, Wikipedia,
academic papers, established surf guides. Never Surfline or Magicseaweed. Never an obscure
listing, an aggregator or a page that only repeats others.

Hazard kinds: rip_currents, strong_currents, rocks, shallow_reef, heavy_shorebreak,
big_waves, sharks, stingers, boat_traffic, pollution, access.
For big_waves set "regular": true only if the page describes big or dangerous surf as what
this spot is like; a single storm, closure or incident is "regular": false.

Answer with ONLY this JSON, nothing before or after it:
{{"findings": [{{"kind": "...", "url": "<the page's real URL>", "publisher": "...",
"source_type": "lifeguard|government|tourism_board|news|wikipedia|academic|surf_guide|other",
"quote": "<40-250 characters copied exactly from the page, in its own language>",
"regular": true}}]}}
At most 3 findings, each of a different kind, the best-sourced ones. No finding: {{"findings": []}}."""


def key(name: str) -> str:
    return (KEYS / name).read_text().strip()


def queries(s: dict) -> list[str]:
    q = [f'"{s["name"]}" {s["town"] or ""} {t}'.strip() for t in TOPICS]
    if s["lang"] != "en":
        q += [
            f'"{s["name"]}" {s["town"] or ""} {t} (search in {s["lang_name"]})'.strip()
            for t in TOPICS
        ]
    return q


def parse_json(text: str) -> list[dict]:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in answer")
    return json.loads(m.group(0))["findings"]


class QuotaOut(Exception):
    """Gemini's free daily quota is spent: move on to Claude."""


def ask_gemini(prompt: str) -> tuple[list[dict], list[str]]:
    body = json.dumps(
        {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}
    ).encode()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent"
    for attempt in range(6):
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", "x-goog-api-key": key("gemini-key")},
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                d = json.load(r)
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="ignore")
            # quota spent, or no search quota on this tier at all, or the model is closed to this key
            if e.code == 404 or (
                e.code == 429
                and re.search(r"PerDay|per day|daily|exceeded your current quota", msg, re.I)
            ):
                raise QuotaOut(msg[:200]) from e
            if e.code in (429, 500, 503) and attempt < 5:
                time.sleep(30 * (attempt + 1))  # per-minute limit or a hiccup: wait it out
                continue
            raise
    cand = d["candidates"][0]
    text = "".join(p.get("text", "") for p in cand["content"]["parts"])
    pages = [
        c["web"]["uri"]
        for c in cand.get("groundingMetadata", {}).get("groundingChunks", [])
        if "web" in c
    ]
    return parse_json(text), pages


def ask_claude(prompt: str) -> tuple[list[dict], list[str], float]:
    import anthropic

    client = anthropic.Anthropic(api_key=key("anthropic-key"))
    tools = [
        {
            "type": "web_search_20260209",
            "name": "web_search",
            "max_uses": 12,
            "blocked_domains": ["surfline.com", "magicseaweed.com"],
        },
        {
            "type": "web_fetch_20260209",
            "name": "web_fetch",
            "max_uses": 6,
            "blocked_domains": ["surfline.com", "magicseaweed.com"],
        },
    ]
    messages: list = [{"role": "user", "content": prompt}]
    cost, pages = 0.0, []
    for _ in range(6):  # server tools may pause a long turn: send it back to continue
        msg = client.messages.create(
            model=CLAUDE_MODEL, max_tokens=16000, tools=tools, messages=messages
        )
        u = msg.usage
        searches = getattr(getattr(u, "server_tool_use", None), "web_search_requests", 0) or 0
        cost += u.input_tokens * CLAUDE_IN + u.output_tokens * CLAUDE_OUT + searches * CLAUDE_SEARCH
        for b in msg.content:
            if b.type == "web_search_tool_result" and isinstance(b.content, list):
                pages += [r.url for r in b.content if getattr(r, "url", None)]
        if msg.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": msg.content})
            continue
        if msg.stop_reason == "refusal":
            raise ValueError("refusal")
        text = "".join(b.text for b in msg.content if b.type == "text")
        return parse_json(text), pages, cost
    raise ValueError("turn never finished")


def spot_list() -> list[dict]:
    """Every spot, most-visited first (work/visited.txt, one id a line), then region by region."""
    sys.path.insert(0, str(ROOT / "pipeline" / "src"))
    from rosa_pipeline.spots import load_spots

    from langs import lang_of

    spots = load_spots(ROOT / "data" / "spots")
    first = (
        [i for i in (WORK / "visited.txt").read_text().split() if i in spots]
        if (WORK / "visited.txt").exists()
        else []
    )
    rest = sorted(
        (s for s in spots.values() if s.id not in set(first)), key=lambda s: (s.region, s.lat)
    )
    out = []
    for s in [spots[i] for i in first] + rest:
        code, name = lang_of(s.country)
        out.append(
            {
                "id": s.id,
                "name": s.name,
                "town": s.town,
                "region": s.region,
                "country": s.country,
                "lat": s.lat,
                "lon": s.lon,
                "break_type": s.break_type,
                "lang": code,
                "lang_name": name,
            }
        )
    return out


def researched() -> set[str]:
    """Spots with a record in work/done, or noted as researched in the tracked ledger."""
    noted = json.loads(LEDGER.read_text()) if LEDGER.exists() else {}
    return {p.stem for p in DONE.glob("*.json")} | {
        i for i, v in noted.items() if v == "researched"
    }


def research(limit: int, budget: float, region: str | None = None) -> None:
    DONE.mkdir(parents=True, exist_ok=True)
    noted = researched()
    spent = sum(json.loads(p.read_text()).get("cost", 0.0) for p in DONE.glob("*.json"))
    provider = "gemini"
    n = fails = 0
    for s in spot_list():
        if region and s["region"] != region:
            continue
        if n >= limit:
            break
        out = DONE / f"{s['id']}.json"
        if s["id"] in noted:
            continue
        prompt = PROMPT.format(
            queries="\n".join(f"{i + 1}. {q}" for i, q in enumerate(queries(s))), **s
        )
        rec = {"id": s["id"], "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        try:
            if provider == "gemini":
                try:
                    findings, pages = ask_gemini(prompt)
                    rec.update(provider="gemini", cost=0.0)
                except QuotaOut as e:
                    print(f"gemini daily quota spent ({e}); moving to claude", flush=True)
                    provider = "claude"
            if provider == "claude":
                if spent >= budget:
                    print(f"claude budget ${budget:.2f} spent; stopping", flush=True)
                    return
                findings, pages, cost = ask_claude(prompt)
                spent += cost
                rec.update(provider="claude", cost=round(cost, 4))
        except Exception as e:  # noqa: BLE001 - one spot's failure must not stop the run; it is retried next run
            print(f"{s['id']}: FAILED {type(e).__name__}: {str(e)[:160]}", flush=True)
            n += 1  # a failed spot counts toward --limit; it is retried on the next run
            fails += 1
            if fails >= 3:
                print("3 failures in a row; stopping", flush=True)
                return
            continue
        rec.update(
            findings=[f for f in findings if f.get("kind") in KINDS][:3], searched_pages=pages[:40]
        )
        out.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        n += 1
        fails = 0
        print(
            f"{s['id']}: {len(rec['findings'])} finding(s) via {rec['provider']}  (claude spent ${spent:.2f})",
            flush=True,
        )


# ---- verify: the sentence must be on the page -------------------------------------------


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", html.unescape(s)).lower()
    s = re.sub(r"[‘’“”'\"`]", "", s)
    return re.sub(r"[\W_]+", " ", s, flags=re.UNICODE).strip()


def page_text(url: str) -> str:
    PAGES.mkdir(parents=True, exist_ok=True)
    f = PAGES / (hashlib.md5(url.encode()).hexdigest() + ".html")
    if not f.exists():
        subprocess.run(
            [
                "curl",
                "-sL",
                "--max-time",
                "40",
                "--compressed",
                "-A",
                "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Firefox/128.0",
                url,
                "-o",
                str(f),
            ],
            check=False,
        )
    raw = f.read_bytes() if f.exists() else b""
    if raw[:5] == b"%PDF-":
        r = subprocess.run(["pdftotext", "-q", str(f), "-"], capture_output=True, check=False)
        return norm(r.stdout.decode("utf-8", "ignore"))
    t = raw.decode("utf-8", "ignore")
    t = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", t)
    return norm(re.sub(r"<[^>]+>", " ", t))


def on_page(page: str, quote: str) -> bool:
    q = norm(quote)
    if len(q) < 20 or not page:
        return False
    if q in page:
        return True
    w = q.split()
    grams = (
        [" ".join(w[i : i + 4]) for i in range(len(w) - 3)]
        if len(w) >= 5
        else [q[i : i + 12] for i in range(0, max(1, len(q) - 12), 4)]
    )
    return sum(g in page for g in grams) / len(grams) >= 0.8


def verify() -> None:
    kept = total = 0
    for p in sorted(DONE.glob("*.json")):
        rec = json.loads(p.read_text())
        if "restored" in rec:  # rebuilt 2026-12-07: verified and applied before the loss
            continue
        good = []
        for f in rec.get("findings", []):
            total += 1
            host = urlsplit(f.get("url", "")).netloc.lower()
            if (
                BANNED.search(host)
                or f.get("source_type") not in TYPES
                or f.get("source_type") == "other"
            ):
                continue
            # the stated page first, then every page the search actually returned
            for u in [f.get("url", "")] + rec.get("searched_pages", []):
                if u and on_page(page_text(u), f.get("quote", "")):
                    good.append({**f, "url_verified": u})
                    break
        rec["verified"] = good
        kept += len(good)
        p.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    print(f"verified {kept} of {total} findings")


# ---- apply: the rule ---------------------------------------------------------------------

LEVELS = ["beginner", "intermediate", "expert", "pro"]
LABEL = {
    "shallow_reef": "Shallow reef",
    "big": "Big waves",
    "rocks": "Rocks",
    "heavy_shorebreak": "Heavy shorebreak",
    "surf": "Strong surf",
    "rip_currents": "Rip currents",
    "strong_currents": "Strong currents",
}


def level_of(break_type: str, findings: list[dict]) -> tuple[list[int], str] | None:
    """Beach break starts Beginner-Expert, any other Intermediate-Pro; currents, rocks,
    shorebreak or strong surf lift the low end to Intermediate; a shallow reef or regular
    big surf makes it Expert-Pro. Hazards that do not set a level are not used."""
    kinds = set()
    for f in findings:
        k = f["kind"]
        if k == "big_waves":
            k = "big" if f.get("regular") else None
        if k in LABEL:
            kinds.add(k)
    if not kinds:
        return None
    lo, hi = (0, 2) if break_type == "beach" else (1, 3)
    if kinds & {"rip_currents", "strong_currents", "rocks", "heavy_shorebreak", "surf"}:
        lo = max(lo, 1)
    if kinds & {"shallow_reef", "big"}:
        lo, hi = 2, 3
    names = [LABEL[k] for k in LABEL if k in kinds]
    return [lo, hi], ", ".join([names[0]] + [n.lower() for n in names[1:]])


def outer_close(line: str) -> int:
    d, q = 0, None
    for i, c in enumerate(line):
        if q:
            q = None if c == q else q
        elif c in "\"'":
            q = c
        elif c == "{":
            d += 1
        elif c == "}":
            d -= 1
            if d == 0:
                return i
    raise ValueError(line[:80])


def apply() -> None:
    sys.path.insert(0, str(ROOT / "pipeline" / "src"))
    from rosa_pipeline.spots import load_spots

    spots = load_spots(ROOT / "data" / "spots")
    src_path = ROOT / "data" / "levels" / "sources.json"
    sources = json.loads(src_path.read_text())
    files = {
        f: Path(f).read_text().split("\n")
        for f in glob.glob(str(ROOT / "data" / "spots" / "*.yaml"))
    }
    set_n = 0
    for p in sorted(DONE.glob("*.json")):
        rec = json.loads(p.read_text())
        if rec["id"] not in spots or "verified" not in rec:
            continue
        lv = level_of(spots[rec["id"]].break_type, rec["verified"])
        if not lv:
            continue
        (lo, hi), haz = lv
        pat = re.compile(rf"^\s*- \{{ id: {re.escape(rec['id'])},")
        hits = [(f, i) for f, ls in files.items() for i, ln in enumerate(ls) if pat.match(ln)]
        if len(hits) != 1:
            print(f"{rec['id']}: not a one-line entry, set by hand", flush=True)
            continue
        f, i = hits[0]
        ln = re.sub(r'level: \[[a-z]+, [a-z]+\], hazards: "[^"]*", ?', "", files[f][i])
        ins = f'level: [{LEVELS[lo]}, {LEVELS[hi]}], hazards: "{haz}"'
        j = outer_close(ln)
        k = ln.rfind("<<:", 0, j)
        files[f][i] = (
            ln[:k] + ins + ", " + ln[k:] if k != -1 else ln[:j].rstrip() + ", " + ins + " " + ln[j:]
        )
        sources[rec["id"]] = [
            {
                k2: v
                for k2, v in x.items()
                if k2 in ("kind", "url_verified", "publisher", "source_type", "quote")
            }
            for x in rec["verified"]
        ]
        set_n += 1
    for f, ls in files.items():
        Path(f).write_text("\n".join(ls))
    src_path.write_text(json.dumps(sources, ensure_ascii=False, indent=1) + "\n")
    print(f"level set on {set_n} spots")
    ledger()


def ledger() -> None:
    """Note every spot as researched or not, and queue the ones that are not.

    A spot is researched once it has a record - with findings or with none - and stays so.
    The queue runs FIRST, then the other countries by how many spots each has, most first;
    inside a country, region by region, north to south."""
    sys.path.insert(0, str(ROOT / "pipeline" / "src"))
    from rosa_pipeline.spots import load_spots

    spots = load_spots(ROOT / "data" / "spots")
    done = researched()
    unnoted = sorted(i for i, s in spots.items() if s.level and i not in done)
    assert not unnoted, f"a level without a research record: {unnoted[:5]}"
    LEDGER.write_text(
        json.dumps(
            {i: "researched" if i in done else "not researched" for i in sorted(spots)}, indent=1
        )
        + "\n"
    )
    total: dict[str, int] = {}
    left: dict[str, list] = {}
    for s in spots.values():
        total[s.country] = total.get(s.country, 0) + 1
        if s.id not in done:
            left.setdefault(s.country, []).append(s)
    order = sorted(left, key=lambda c: (c not in FIRST, -total[c], c))
    queue = [
        {
            "country": c,
            "spots": total[c],
            "not_researched": len(left[c]),
            "ids": [s.id for s in sorted(left[c], key=lambda s: (s.region, -s.lat))],
        }
        for c in order
    ]
    QUEUE.write_text(json.dumps(queue, ensure_ascii=False, indent=1) + "\n")
    n = sum(len(v) for v in left.values())
    print(f"{len(spots) - n} researched, {n} not researched, in {len(queue)} countries")


def rank(days: int = 90) -> None:
    """Refresh the research order from Google Analytics: spots by spot_view events, most first."""
    sys.path.insert(0, str(ROOT / "tools" / "ga-report"))
    import report

    tok = report.access_token(Path.home() / ".config" / "rosa" / "ga-sa.json")
    rows = report.query(
        tok,
        ["customEvent:spot_id"],
        ["eventCount"],
        days,
        10000,
        "eventCount",
        report.event_filter("spot_view"),
    )
    ids = [r[0][0] for r in rows]
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "visited.txt").write_text("\n".join(ids) + "\n")
    print(
        f"{len(ids)} spots with a view in {days} days; {sum((DONE / f'{i}.json').exists() for i in ids)} already done"
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["rank", "research", "verify", "apply", "ledger"])
    ap.add_argument("--limit", type=int, default=10**6, help="spots to research this run")
    ap.add_argument("--budget", type=float, default=20.0, help="dollars Claude may spend in total")
    ap.add_argument("--region", help='only this region (its display name, e.g. "Sri Lanka")')
    a = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    {
        "rank": rank,
        "research": lambda: research(a.limit, a.budget, a.region),
        "verify": verify,
        "apply": apply,
        "ledger": ledger,
    }[a.cmd]()
