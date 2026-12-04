"""
The arena card: live GitHub numbers for the profile README, drawn as an SVG
in the same ink theme as the other cards, in a day and a night version. Run
daily by .github/workflows/arena.yml.

Standard library only. Reads public data through the GitHub GraphQL API with
the workflow's GITHUB_TOKEN:
  - contributions over the last year, active days, the longest daily streak
  - public repositories and followers
  - the top languages: how many owned, non-fork repositories use each as
    their main language (counting repositories rather than bytes keeps
    vendored files from crowding out the languages actually written)

Usage: python scripts/arena.py <out.svg>   (also writes <out>-night.svg)
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import sys
import urllib.request
from html import escape
from pathlib import Path

USER = os.environ.get("ARENA_USER", "Geeky-Muhtasim")
HERE = Path(__file__).resolve().parent

DAY = dict(bg="#f3ede1", fg="#1c1814", muted="#6b6157", line="#d8cdb9", card="#ebe2d1", red="#9b2226",
           langs=["#a1232a", "#2d5a43", "#1c1814", "#a8803a", "#6b6157", "#c98a7d"])
NIGHT = dict(bg="#12100d", fg="#efe6d4", muted="#a89d8b", line="#3a332b", card="#1e1a16", red="#e0525a",
             langs=["#e0525a", "#7fbf98", "#efe6d4", "#c9a35a", "#a89d8b", "#8f4a45"])
W, H = 1000, 270
PAD = 44

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC) {
      totalCount
      nodes {
        isFork
        primaryLanguage { name }
      }
    }
  }
}
"""


def fetch() -> dict:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USER}}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if "errors" in body:
        raise SystemExit(f"GraphQL errors: {body['errors']}")
    return body["data"]["user"]


def streaks(days: list[dict]) -> tuple[int, int]:
    """Current streak (today may still be empty) and longest streak, in days."""
    counts = [d["contributionCount"] for d in sorted(days, key=lambda d: d["date"])]
    longest = run = 0
    for c in counts:
        run = run + 1 if c > 0 else 0
        longest = max(longest, run)
    current = 0
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:
        i -= 1  # today is not over yet
    while i >= 0 and counts[i] > 0:
        current += 1
        i -= 1
    return current, longest


def languages(repos: list[dict]) -> list[tuple[str, float]]:
    total: dict[str, int] = {}
    for r in repos:
        lang = r["primaryLanguage"]
        if r["isFork"] or not lang:
            continue
        total[lang["name"]] = total.get(lang["name"], 0) + 1
    top = sorted(total.items(), key=lambda kv: -kv[1])[:6]
    s = sum(n for _, n in top) or 1
    return [(name, size / s) for name, size in top]


def font(name: str, family: str) -> str:
    data = base64.b64encode((HERE / "fonts" / name).read_bytes()).decode()
    return f"@font-face{{font-family:{family};src:url(data:font/woff2;base64,{data}) format('woff2');}}"


def text(x, y, s, fill, fam="ZR", size=14, anchor="start") -> str:
    a = f'x="{x}" y="{y}" font-family="{fam}" font-size="{size}" fill="{fill}"'
    if anchor != "start":
        a += f' text-anchor="{anchor}"'
    return f"<text {a}>{escape(s)}</text>"


def render(u: dict, t: dict) -> str:
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    _, longest = streaks(days)
    active = sum(1 for d in days if d["contributionCount"] > 0)
    repos = u["repositories"]
    langs = languages(repos["nodes"])
    today = dt.date.today().isoformat()

    p = [
        f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="10" fill="{t["bg"]}" stroke="{t["line"]}"/>',
        text(PAD, 60, "Arena", t["fg"], "SE", 30),
        text(W - PAD, 58, f"Live from GitHub, updated {today}", t["muted"], "ZR", 13, "end"),
        f'<line x1="{PAD}" y1="82" x2="{W - PAD}" y2="82" stroke="{t["fg"]}"/>',
    ]
    tiles = [
        (f"{cal['totalContributions']:,}", "Contributions, one year"),
        (str(active), "Active days, one year"),
        (str(longest), "Longest streak, days"),
        (str(repos["totalCount"]), "Public repositories"),
        (str(u["followers"]["totalCount"]), "Followers"),
    ]
    tw = (W - 2 * PAD) / 5
    for i, (value, label) in enumerate(tiles):
        x = round(PAD + i * tw, 1)
        p.append(text(x, 140, value, t["red"] if i == 0 else t["fg"], "SE", 40))
        p.append(text(x, 166, label, t["muted"], "ZR", 13))
    p.append(f'<line x1="{PAD}" y1="188" x2="{W - PAD}" y2="188" stroke="{t["line"]}"/>')
    # Languages: one bar split by share among the top six, with a legend beneath.
    p.append(f'<clipPath id="bar"><rect x="{PAD}" y="208" width="{W - 2 * PAD}" height="12" rx="6"/></clipPath>')
    p.append(f'<g clip-path="url(#bar)"><rect x="{PAD}" y="208" width="{W - 2 * PAD}" height="12" fill="{t["card"]}"/>')
    x = float(PAD)
    for k, (_, share) in enumerate(langs):
        w = (W - 2 * PAD) * share
        p.append(f'<rect x="{x:.1f}" y="208" width="{w:.1f}" height="12" fill="{t["langs"][k]}"/>')
        x += w
    p.append("</g>")
    lx = float(PAD)
    for k, (name, share) in enumerate(langs):
        label = f"{name} {share * 100:.0f}%"
        p.append(f'<rect x="{lx:.1f}" y="235" width="10" height="10" rx="2" fill="{t["langs"][k]}"/>')
        p.append(text(round(lx + 16), 245, label, t["fg"], "ZR", 12.5))
        lx += 16 + len(label) * 12.5 * 0.55 + 28

    style = (
        f"<style>{font('shippori-mincho-b1-800-latin.woff2', 'SE')}"
        f"{font('zen-kaku-gothic-new-400-latin.woff2', 'ZR')}</style>"
    )
    title = f"GitHub arena: {cal['totalContributions']} contributions and {active} active days in the last year"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(title)}">'
        f"<title>{escape(title)}</title>{style}{''.join(p)}</svg>"
    )


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "arena.svg")
    out.parent.mkdir(parents=True, exist_ok=True)
    data = fetch()
    out.write_text(render(data, DAY), encoding="utf8")
    night = out.with_name(f"{out.stem}-night{out.suffix}")
    night.write_text(render(data, NIGHT), encoding="utf8")
    print("wrote", out, night)
