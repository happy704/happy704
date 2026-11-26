"""Generate clean light/dark SVG cards for the profile README.

Outputs (assets/):
  overview-{dark,light}.svg   big numbers + contribution heatmap
  activity-{dark,light}.svg   past-year activity, streak, contributions by month
  langs-{dark,light}.svg      language ratio bar
  stack-{dark,light}.svg      tech stack icon grid (skillicons + custom tiles)

Needs GH_TOKEN (or GITHUB_TOKEN) in the environment. Standard library only.
"""

from __future__ import annotations

import json
import os
import unicodedata
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timezone
from html import escape
from pathlib import Path

USER = "happy704"
IGNORE_LANGS = {"Batchfile", "PowerShell", "VBScript", "Dockerfile", "Makefile", "Procfile"}
OUT = Path(__file__).resolve().parent.parent / "assets"

THEMES = {
    "dark": {
        "bg": "#0d1117", "card": "#151b23", "border": "#2a313c", "fg": "#e6edf3",
        "dim": "#8b949e", "faint": "#6e7681", "accent": "#b9a2ff",
        "levels": ["#1e242c", "#2f2752", "#4b3b8c", "#7a5fd0", "#b9a2ff"],
    },
    "light": {
        "bg": "#ffffff", "card": "#ffffff", "border": "#d0d7de", "fg": "#1f2328",
        "dim": "#59636e", "faint": "#818b98", "accent": "#6d42d6",
        "levels": ["#eff2f5", "#e2d8ff", "#c2adff", "#9a74ec", "#6d42d6"],
    },
}

SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans KR','Malgun Gothic',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,'SF Mono',Menlo,Consolas,monospace"

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    repositories(ownerAffiliations: OWNER, privacy: PUBLIC, first: 100) {
      totalCount
      nodes {
        name stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, PULL_REQUEST_REVIEW]) { totalCount }
    contributionsCollection {
      totalCommitContributions restrictedContributionsCount
      totalPullRequestContributions totalIssueContributions totalPullRequestReviewContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

def gql(query: str, variables: dict) -> dict:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GH_TOKEN or GITHUB_TOKEN is required")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as res:
        body = json.load(res)
    if body.get("errors"):
        raise SystemExit(f"GraphQL error: {body['errors']}")
    return body["data"]


# ---------------------------------------------------------------- helpers

def fmt(n: int) -> str:
    return f"{n:,}"


def text_width(s: str, size: float) -> float:
    """Rough rendered width: wide (CJK) chars ~1em, others ~0.56em."""
    w = 0.0
    for ch in s:
        w += size * (1.0 if unicodedata.east_asian_width(ch) in "WF" else 0.56)
    return w


def svg(width: int, height: int, theme: dict, body: str, extra_css: str = "") -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<style>
.s{{font-family:{SANS}}} .m{{font-family:{MONO}}}
.fg{{fill:{theme['fg']}}} .dim{{fill:{theme['dim']}}} .faint{{fill:{theme['faint']}}} .acc{{fill:{theme['accent']}}}
.fade{{opacity:0;animation:fade .5s ease-out forwards}}
@keyframes fade{{to{{opacity:1}}}}
{extra_css}
</style>
<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="10" fill="{theme['card']}" stroke="{theme['border']}"/>
{body}
</svg>
"""


def streaks(days: list[tuple[date, int]]) -> tuple[int, int]:
    longest = run = 0
    for _, count in days:
        run = run + 1 if count > 0 else 0
        longest = max(longest, run)
    current = 0
    for i, (_, count) in enumerate(reversed(days)):
        if count > 0:
            current += 1
        elif i == 0:
            continue  # today not committed yet: streak still alive
        else:
            break
    return current, longest


def level(count: int, peak: int) -> int:
    if count == 0:
        return 0
    q = count / max(peak, 1)
    return 1 if q <= 0.25 else 2 if q <= 0.5 else 3 if q <= 0.75 else 4


# ---------------------------------------------------------------- cards

def overview_card(d: dict, t: dict) -> str:
    W, H = 840, 262
    numbers = [
        (fmt(d["total"]), "contributions"),
        (fmt(d["repos"]), "public repos"),
        (fmt(d["stars"]), "stars"),
        (fmt(d["followers"]), "followers"),
        (f"{d['longest']}d", "longest streak"),
    ]
    parts = []
    for i, (num, label) in enumerate(numbers):
        x = 28 + i * 160
        parts.append(
            f'<g class="fade" style="animation-delay:{i * 0.06:.2f}s">'
            f'<text x="{x}" y="62" class="m fg" font-size="26" font-weight="700">{num}</text>'
            f'<text x="{x}" y="86" class="s dim" font-size="13">{label}</text></g>'
        )
    parts.append(f'<line x1="28" y1="108" x2="{W - 28}" y2="108" stroke="{t["border"]}"/>')

    weeks = d["weeks"]
    cell, gap = 11, 3
    x0 = (W - len(weeks) * (cell + gap) + gap) / 2
    peak = max((c for w in weeks for _, c in w), default=1)
    for wi, week in enumerate(weeks):
        for day_date, count in week:
            di = (day_date.weekday() + 1) % 7  # Sunday first, like GitHub
            fill = t["levels"][level(count, peak)]
            parts.append(
                f'<rect class="fade" style="animation-delay:{0.25 + wi * 0.012:.3f}s" x="{x0 + wi * (cell + gap):.1f}" '
                f'y="{124 + di * (cell + gap)}" width="{cell}" height="{cell}" rx="2.5" fill="{fill}">'
                f'<title>{day_date.isoformat()}: {count}</title></rect>'
            )
    parts.append(
        f'<text x="{x0:.1f}" y="240" class="m faint" font-size="11">last 12 months · updated {d["updated"]}</text>'
    )
    lx = W - x0 - 5 * 14 - 34
    parts.append(f'<text x="{lx - 8:.1f}" y="240" class="m faint" font-size="11" text-anchor="end">less</text>')
    for i, c in enumerate(t["levels"]):
        parts.append(f'<rect x="{lx + i * 14:.1f}" y="230" width="11" height="11" rx="2.5" fill="{c}"/>')
    parts.append(f'<text x="{lx + 5 * 14 + 4:.1f}" y="240" class="m faint" font-size="11">more</text>')
    return svg(W, H, t, "\n".join(parts))


ICONS = {  # 16x16 outline glyphs
    "commits": '<circle cx="8" cy="8" r="3" fill="none" stroke-width="1.5"/><path d="M0 8h5M11 8h5" stroke-width="1.5"/>',
    "pull requests": '<circle cx="4" cy="3" r="2" fill="none" stroke-width="1.4"/><circle cx="4" cy="13" r="2" fill="none" stroke-width="1.4"/><circle cx="12" cy="13" r="2" fill="none" stroke-width="1.4"/><path d="M4 5v6M12 11V6a2 2 0 0 0-2-2H7" fill="none" stroke-width="1.4"/>',
    "issues": '<circle cx="8" cy="8" r="6.3" fill="none" stroke-width="1.4"/><circle cx="8" cy="8" r="1.3"/>',
    "code reviews": '<path d="M1 8s2.6-5 7-5 7 5 7 5-2.6 5-7 5-7-5-7-5z" fill="none" stroke-width="1.4"/><circle cx="8" cy="8" r="2" fill="none" stroke-width="1.4"/>',
    "contributed to": '<path d="M3 2h9a1 1 0 0 1 1 1v11H4a1 1 0 0 1-1-1V2zM3 11h10" fill="none" stroke-width="1.4"/>',
}


def activity_card(d: dict, t: dict) -> str:
    W, H = 840, 230
    parts = [
        '<text x="28" y="40" class="s fg" font-size="14" font-weight="600">github stats</text>',
        '<text x="296" y="40" class="m faint" font-size="11" text-anchor="end">past year</text>',
    ]
    rows = [
        ("commits", d["commits"]), ("pull requests", d["prs"]), ("issues", d["issues"]),
        ("code reviews", d["reviews"]), ("contributed to", d["contributed"]),
    ]
    for i, (label, value) in enumerate(rows):
        y = 78 + i * 30
        parts.append(
            f'<g class="fade" style="animation-delay:{0.1 + i * 0.07:.2f}s">'
            f'<g transform="translate(28 {y - 12})" stroke="{t["dim"]}" fill="{t["dim"]}">{ICONS[label]}</g>'
            f'<text x="56" y="{y}" class="s dim" font-size="13">{label}</text>'
            f'<text x="296" y="{y}" class="m fg" font-size="13" font-weight="700" text-anchor="end">{fmt(value)}</text></g>'
        )
    parts.append(f'<line x1="320" y1="28" x2="320" y2="{H - 28}" stroke="{t["border"]}"/>')

    cx = 395
    parts += [
        f'<text x="{cx}" y="40" class="s fg" font-size="14" font-weight="600" text-anchor="middle">streak</text>',
        f'<text x="{cx}" y="128" class="m acc fade" style="animation-delay:.3s" font-size="40" font-weight="800" text-anchor="middle">{d["current"]}d</text>',
        f'<text x="{cx}" y="150" class="s dim" font-size="12" text-anchor="middle">current</text>',
        f'<text x="{cx}" y="198" class="m faint" font-size="11" text-anchor="middle">best {d["longest"]}d</text>',
        f'<line x1="470" y1="28" x2="470" y2="{H - 28}" stroke="{t["border"]}"/>',
        '<text x="494" y="40" class="s fg" font-size="14" font-weight="600">contributions by month</text>',
    ]
    months = d["months"]
    peak = max((c for _, c in months), default=1) or 1
    base, max_h, bw, step = 188, 112, 18, 27.5
    for i, (label, count) in enumerate(months):
        x = 498 + i * step
        h = max(2, count / peak * max_h)
        is_peak = count == peak and count > 0
        fill = t["accent"] if is_peak else t["levels"][3]
        parts.append(
            f'<rect class="bar" style="animation-delay:{0.2 + i * 0.05:.2f}s" x="{x:.1f}" y="{base - h:.1f}" '
            f'width="{bw}" height="{h:.1f}" rx="3" fill="{fill}"><title>{label}: {count}</title></rect>'
            f'<text x="{x + bw / 2:.1f}" y="{base + 18}" class="m faint" font-size="10" text-anchor="middle">{label[0].lower()}</text>'
        )
        if is_peak:
            parts.append(
                f'<text x="{x + bw / 2:.1f}" y="{base - h - 7:.1f}" class="m fg" font-size="11" font-weight="700" text-anchor="middle">{fmt(count)}</text>'
            )
    css = ".bar{transform-box:fill-box;transform-origin:bottom;transform:scaleY(0);animation:grow .7s cubic-bezier(.2,.8,.2,1) forwards}@keyframes grow{to{transform:scaleY(1)}}"
    return svg(W, H, t, "\n".join(parts), css)


def langs_card(d: dict, t: dict) -> str:
    W, H = 840, 100
    langs = d["langs"]
    total = sum(s for _, s, _ in langs) or 1
    top = langs[:6]
    other = total - sum(s for _, s, _ in top)
    items = [(n, s, c) for n, s, c in top]
    if other > 0:
        items.append(("other", other, t["faint"]))
    parts, x, span = [], 28.0, W - 56
    gap = 3
    usable = span - gap * (len(items) - 1)
    for i, (name, size, color) in enumerate(items):
        w = max(2.0, size / total * usable)
        parts.append(
            f'<rect class="fade" style="animation-delay:{i * 0.06:.2f}s" x="{x:.1f}" y="30" width="{w:.1f}" height="8" rx="4" fill="{color}"/>'
        )
        x += w + gap
    lx = 28.0
    for i, (name, size, color) in enumerate(items):
        label = f"{name.lower()} {size / total * 100:.1f}%"
        parts.append(
            f'<g class="fade" style="animation-delay:{0.3 + i * 0.06:.2f}s"><circle cx="{lx + 4}" cy="70" r="4" fill="{color}"/>'
            f'<text x="{lx + 14}" y="74" class="s dim" font-size="12.5">{escape(label)}</text></g>'
        )
        lx += 14 + text_width(label, 12.5) + 26
    return svg(W, H, t, "\n".join(parts))


# ---------------------------------------------------------------- stack

STACK = [
    "ts", "js", "python", "kotlin", "java", "cs", "php",
    "html", "css", "bash", "powershell", "unity", "dotnet", "nodejs",
    "react", "nextjs", "mysql", "postgres", "mongodb", "redis", "sqlite",
    "idea", "pycharm", "vscode", "ae", "pr",
]
STACK_PER_LINE = 7
TILE_BG = {"dark": "#242938", "light": "#F4F2ED"}
# Extra tiles skillicons does not have. Paths: simple-icons 15.21.0 (CC0-1.0), 24x24 viewBox.
EXTRA_TILES = {
    "claude": ("#D97757", "#D97757", "m4.7144 15.9555 4.7174-2.6471.079-.2307-.079-.1275h-.2307l-.7893-.0486-2.6956-.0729-2.3375-.0971-2.2646-.1214-.5707-.1215-.5343-.7042.0546-.3522.4797-.3218.686.0608 1.5179.1032 2.2767.1578 1.6514.0972 2.4468.255h.3886l.0546-.1579-.1336-.0971-.1032-.0972L6.973 9.8356l-2.55-1.6879-1.3356-.9714-.7225-.4918-.3643-.4614-.1578-1.0078.6557-.7225.8803.0607.2246.0607.8925.686 1.9064 1.4754 2.4893 1.8336.3643.3035.1457-.1032.0182-.0728-.164-.2733-1.3539-2.4467-1.445-2.4893-.6435-1.032-.17-.6194c-.0607-.255-.1032-.4674-.1032-.7285L6.287.1335 6.6997 0l.9957.1336.419.3642.6192 1.4147 1.0018 2.2282 1.5543 3.0296.4553.8985.2429.8318.091.255h.1579v-.1457l.1275-1.706.2368-2.0947.2307-2.6957.0789-.7589.3764-.9107.7468-.4918.5828.2793.4797.686-.0668.4433-.2853 1.8517-.5586 2.9021-.3643 1.9429h.2125l.2429-.2429.9835-1.3053 1.6514-2.0643.7286-.8196.85-.9046.5464-.4311h1.0321l.759 1.1293-.34 1.1657-1.0625 1.3478-.8804 1.1414-1.2628 1.7-.7893 1.36.0729.1093.1882-.0183 2.8535-.607 1.5421-.2794 1.8396-.3157.8318.3886.091.3946-.3278.8075-1.967.4857-2.3072.4614-3.4364.8136-.0425.0304.0486.0607 1.5482.1457.6618.0364h1.621l3.0175.2247.7892.522.4736.6376-.079.4857-1.2142.6193-1.6393-.3886-3.825-.9107-1.3113-.3279h-.1822v.1093l1.0929 1.0686 2.0035 1.8092 2.5075 2.3314.1275.5768-.3218.4554-.34-.0486-2.2039-1.6575-.85-.7468-1.9246-1.621h-.1275v.17l.4432.6496 2.3436 3.5214.1214 1.0807-.17.3521-.6071.2125-.6679-.1214-1.3721-1.9246L14.38 17.959l-1.1414-1.9428-.1397.079-.674 7.2552-.3156.3703-.7286.2793-.6071-.4614-.3218-.7468.3218-1.4753.3886-1.9246.3157-1.53.2853-1.9004.17-.6314-.0121-.0425-.1397.0182-1.4328 1.9672-2.1796 2.9446-1.7243 1.8456-.4128.164-.7164-.3704.0667-.6618.4008-.5889 2.386-3.0357 1.4389-1.882.929-1.0868-.0062-.1579h-.0546l-6.3385 4.1164-1.1293.1457-.4857-.4554.0608-.7467.2307-.2429 1.9064-1.3114Z"),
    "chatgpt": ("#FFFFFF", "#000000", "M22.2819 9.8211a5.9847 5.9847 0 0 0-.5157-4.9108 6.0462 6.0462 0 0 0-6.5098-2.9A6.0651 6.0651 0 0 0 4.9807 4.1818a5.9847 5.9847 0 0 0-3.9977 2.9 6.0462 6.0462 0 0 0 .7427 7.0966 5.98 5.98 0 0 0 .511 4.9107 6.051 6.051 0 0 0 6.5146 2.9001A5.9847 5.9847 0 0 0 13.2599 24a6.0557 6.0557 0 0 0 5.7718-4.2058 5.9894 5.9894 0 0 0 3.9977-2.9001 6.0557 6.0557 0 0 0-.7475-7.0729zm-9.022 12.6081a4.4755 4.4755 0 0 1-2.8764-1.0408l.1419-.0804 4.7783-2.7582a.7948.7948 0 0 0 .3927-.6813v-6.7369l2.02 1.1686a.071.071 0 0 1 .038.052v5.5826a4.504 4.504 0 0 1-4.4945 4.4944zm-9.6607-4.1254a4.4708 4.4708 0 0 1-.5346-3.0137l.142.0852 4.783 2.7582a.7712.7712 0 0 0 .7806 0l5.8428-3.3685v2.3324a.0804.0804 0 0 1-.0332.0615L9.74 19.9502a4.4992 4.4992 0 0 1-6.1408-1.6464zM2.3408 7.8956a4.485 4.485 0 0 1 2.3655-1.9728V11.6a.7664.7664 0 0 0 .3879.6765l5.8144 3.3543-2.0201 1.1685a.0757.0757 0 0 1-.071 0l-4.8303-2.7865A4.504 4.504 0 0 1 2.3408 7.872zm16.5963 3.8558L13.1038 8.364 15.1192 7.2a.0757.0757 0 0 1 .071 0l4.8303 2.7913a4.4944 4.4944 0 0 1-.6765 8.1042v-5.6772a.79.79 0 0 0-.407-.667zm2.0107-3.0231l-.142-.0852-4.7735-2.7818a.7759.7759 0 0 0-.7854 0L9.409 9.2297V6.8974a.0662.0662 0 0 1 .0284-.0615l4.8303-2.7866a4.4992 4.4992 0 0 1 6.6802 4.66zM8.3065 12.863l-2.02-1.1638a.0804.0804 0 0 1-.038-.0567V6.0742a4.4992 4.4992 0 0 1 7.3757-3.4537l-.142.0805L8.704 5.459a.7948.7948 0 0 0-.3927.6813zm1.0976-2.3654l2.602-1.4998 2.6069 1.4998v2.9994l-2.5974 1.4997-2.6067-1.4997Z"),
}


def stack_svg(mode: str) -> str:
    """skillicons grid (fetched) with extra tiles appended in the same style."""
    url = f"https://skillicons.dev/icons?i={'%2C'.join(STACK)}&perline={STACK_PER_LINE}&theme={mode}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "profile-readme"}), timeout=30) as res:
        src = res.read().decode("utf-8")
    inner = src[src.index(">", src.index("<svg")) + 1 : src.rindex("</svg>")]
    total = len(STACK) + len(EXTRA_TILES)
    cols = STACK_PER_LINE
    rows = -(-total // cols)
    vw, vh = cols * 300 - 44, rows * 300 - 44
    extra = []
    for i, (name, (dark_fill, light_fill, path)) in enumerate(EXTRA_TILES.items(), start=len(STACK)):
        x, y = (i % cols) * 300, (i // cols) * 300
        fill = dark_fill if mode == "dark" else light_fill
        extra.append(
            f'<g transform="translate({x}, {y})"><title>{name}</title>'
            f'<rect width="256" height="256" rx="60" fill="{TILE_BG[mode]}"/>'
            f'<path transform="translate(48 48) scale(6.6667)" fill="{fill}" d="{path}"/></g>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{vw * 48 / 256:.2f}" height="{vh * 48 / 256:.2f}" viewBox="0 0 {vw} {vh}" fill="none">'
        f"{inner}{''.join(extra)}</svg>\n"
    )


# ---------------------------------------------------------------- main

def collect() -> dict:
    u = gql(QUERY, {"login": USER})["user"]
    cc = u["contributionsCollection"]
    weeks = [
        [(date.fromisoformat(day["date"]), day["contributionCount"]) for day in w["contributionDays"]]
        for w in cc["contributionCalendar"]["weeks"]
    ]
    days = [day for w in weeks for day in w]
    current, longest = streaks(days)

    by_month: dict[tuple[int, int], int] = defaultdict(int)
    for day_date, count in days:
        by_month[(day_date.year, day_date.month)] += count
    month_keys = sorted(by_month)[-12:]
    months = [(date(y, m, 1).strftime("%b"), by_month[(y, m)]) for y, m in month_keys]

    lang_size: dict[str, int] = defaultdict(int)
    lang_color: dict[str, str] = {}
    for repo in u["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in IGNORE_LANGS:
                continue
            lang_size[name] += edge["size"]
            lang_color[name] = edge["node"]["color"] or "#8b949e"
    langs = sorted(((n, s, lang_color[n]) for n, s in lang_size.items()), key=lambda x: -x[1])

    return {
        "total": cc["contributionCalendar"]["totalContributions"],
        "repos": u["repositories"]["totalCount"],
        "stars": sum(r["stargazerCount"] for r in u["repositories"]["nodes"]),
        "followers": u["followers"]["totalCount"],
        "weeks": weeks, "current": current, "longest": longest, "months": months,
        "commits": cc["totalCommitContributions"] + cc["restrictedContributionsCount"],
        "prs": cc["totalPullRequestContributions"], "issues": cc["totalIssueContributions"],
        "reviews": cc["totalPullRequestReviewContributions"],
        "contributed": u["repositoriesContributedTo"]["totalCount"],
        "langs": langs,
        "updated": datetime.now(timezone.utc).strftime("%b %d, %Y").lower(),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    d = collect()
    for mode, t in THEMES.items():
        (OUT / f"overview-{mode}.svg").write_text(overview_card(d, t), encoding="utf-8")
        (OUT / f"activity-{mode}.svg").write_text(activity_card(d, t), encoding="utf-8")
        (OUT / f"langs-{mode}.svg").write_text(langs_card(d, t), encoding="utf-8")
        (OUT / f"stack-{mode}.svg").write_text(stack_svg(mode), encoding="utf-8")
    print(f"wrote cards to {OUT}")


if __name__ == "__main__":
    main()
