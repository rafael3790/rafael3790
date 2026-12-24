#!/usr/bin/env python3
"""
Generate an isometric "under construction" GitHub Contribution City SVG
in the Netrunner Clean palette (midnight navy sky, cobalt/cyan towers,
amber #FFB800 crane & accents).

Uses only Python standard library — zero external dependencies.

Environment variable:
  GITHUB_TOKEN  (optional for --sample; required for live GitHub GraphQL API)

Usage:
  python scripts/generate_city.py --username rafael3790 --days 90
  python scripts/generate_city.py --sample   # test-render without a token
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

# Netrunner Clean palette (strictly consistent — zero yellow/red leakage)
BG_SKY = "#04070E"
MOON_COLOR = "#F0F6FF"
BLUEPRINT_FILL = "#0B162B"
BLUEPRINT_STROKE = "#1D4F8A"
EMPTY_FILL = "#090E1A"
EMPTY_STROKE = "#142038"

# Level 0..3 -> 1, 2-3, 4-6, 7+ contributions/day
TOP_COLORS = ["#162C54", "#1A458C", "#2072CC", "#00E5FF"]
LEFT_COLORS = ["#0C1A33", "#0F2547", "#12305C", "#143C70"]
RIGHT_COLORS = ["#071021", "#09172E", "#0A1D3B", "#0C2448"]
WIN_MAIN = "#BAE6FD"
WIN_ALT = "#22D3EE"
AMBER = "#FFB800"
TEXT_MUTED = "#8B949E"
TEXT_BRIGHT = "#E6EDF3"

GRAPHQL_QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
"""


def seeded(n: int) -> float:
    x = math.sin(n * 9999.13) * 10000.0
    return x - math.floor(x)


def fetch_contributions(username: str, days: int, token: str) -> list[dict]:
    to_dt = dt.datetime.now(dt.timezone.utc)
    # Include a slight buffer so the last `days` calendar days are always covered
    from_dt = to_dt - dt.timedelta(days=days + 7)

    payload = json.dumps(
        {
            "query": GRAPHQL_QUERY,
            "variables": {
                "login": username,
                "from": from_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "to": to_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "rafael3790-contribution-city",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {detail}") from exc

    if body.get("errors"):
        raise RuntimeError(f"GitHub GraphQL error: {body['errors']}")

    weeks = (
        body.get("data", {})
        .get("user", {})
        .get("contributionsCollection", {})
        .get("contributionCalendar", {})
        .get("weeks", [])
    )

    flat: list[dict] = []
    for week in weeks:
        for day in week.get("contributionDays", []):
            flat.append(
                {
                    "date": day["date"],
                    "count": int(day["contributionCount"]),
                }
            )

    flat.sort(key=lambda d: d["date"])
    return flat[-days:]


def sample_contributions(days: int) -> list[dict]:
    today = dt.date.today()
    out: list[dict] = []
    for i in range(days):
        day = today - dt.timedelta(days=days - 1 - i)
        r = seeded(i * 37 + 19)
        if r < 0.42:
            count = 0
        elif r < 0.62:
            count = 1
        elif r < 0.80:
            count = 2 + int(seeded(i * 11) * 2)
        elif r < 0.92:
            count = 4 + int(seeded(i * 13) * 3)
        else:
            count = 7 + int(seeded(i * 17) * 5)
        out.append({"date": day.isoformat(), "count": count})
    return out


def map_count_to_level_and_height(count: int) -> tuple[int, int]:
    """
    Deterministic real-count mapping:
      0   -> blueprint lot (handled before calling)
      1   -> foundation (level 0, 12px)
      2-3 -> low/mid-rise (level 1, 28..40px)
      4-6 -> tower (level 2, 50..70px)
      7+  -> skyscraper (level 3, 78..108px, capped)
    """
    if count == 1:
        return 0, 12
    if count <= 3:
        return 1, 28 + (count - 2) * 12
    if count <= 6:
        return 2, 50 + (count - 4) * 10
    capped = min(count, 12)
    return 3, 78 + (capped - 7) * 6


def format_short_date(iso_date: str) -> str:
    d = dt.date.fromisoformat(iso_date)
    return d.strftime("%b %d")


def render_svg(days_data: list[dict], days_window: int) -> str:
    total = sum(d["count"] for d in days_data)
    active_days = sum(1 for d in days_data if d["count"] > 0)
    busiest = max(days_data, key=lambda d: (d["count"], d["date"]), default=None)

    rows = 7
    cols = math.ceil(len(days_data) / rows)

    # Adjust tile spacing smoothly for 90d vs larger windows
    if cols <= 15:
        tile_w, tile_h = 38.0, 19.0
        dc_x, dc_y = 33.5, 9.4
        dr_x, dr_y = -22.5, 11.2
        origin_x, origin_y = 248.0, 96.0
        win_cols, win_w, win_h, floor_h = 3, 3.0, 3.2, 7.5
        dx_win_l, dy_win_l, dx_win_r, dy_win_r = 5.2, 2.5, 5.0, 2.4
    else:
        tile_w, tile_h = 20.0, 10.0
        dc_x, dc_y = 16.4, 4.65
        dr_x, dr_y = -10.8, 5.4
        origin_x, origin_y = 148.0, 104.0
        win_cols, win_w, win_h, floor_h = 2, 2.4, 2.6, 6.0
        dx_win_l, dy_win_l, dx_win_r, dy_win_r = 4.4, 2.1, 4.2, 2.0

    width, height = 880, 355
    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Contribution City — last {days_window} days, under construction">',
        "<defs>",
        '  <radialGradient id="moonGlow" cx="50%" cy="50%" r="50%">',
        f'    <stop offset="0%" stop-color="{MOON_COLOR}" stop-opacity="0.34" />',
        f'    <stop offset="100%" stop-color="{MOON_COLOR}" stop-opacity="0" />',
        "  </radialGradient>",
        "</defs>",
        # Card frame
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="6" fill="{BG_SKY}" stroke="#00E5FF" stroke-opacity="0.24" />',
        # Terminal header bar
        '<line x1="0" y1="34" x2="880" y2="34" stroke="#FFFFFF" stroke-opacity="0.06" />',
        '<text x="22" y="21" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11.5" fill="#22D3EE">~/contribution-city</text>',
        f'<text x="858" y="21" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11.5" fill="{AMBER}">// under construction</text>',
        '<text x="22" y="54" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11.5" fill="#8B949E">'
        f'<tspan fill="#22D3EE">$</tspan> render-city --last {days_window}d --mode construction '
        '<tspan fill="#6E7681"># building as I ship</tspan></text>',
    ]

    # Night sky stars
    for s in range(75):
        sx = 280.0 + seeded(s + 11) * 580.0
        sy = 46.0 + seeded(s + 97) * 165.0
        sr = 1.3 if seeded(s + 203) > 0.85 else 0.75
        so = 0.14 + seeded(s + 307) * 0.5
        parts.append(
            f'<circle cx="{sx:.1f}" cy="{sy:.1f}" r="{sr}" fill="{TEXT_BRIGHT}" opacity="{so:.2f}" />'
        )

    # Crescent moon
    parts.append(f'<circle cx="792" cy="92" r="36" fill="url(#moonGlow)" />')
    parts.append(f'<circle cx="792" cy="92" r="13.5" fill="{MOON_COLOR}" opacity="0.95" />')
    parts.append(f'<circle cx="798" cy="88" r="11.5" fill="{BG_SKY}" />')

    # Map each day into (col, row, screen_x, screen_y)
    tiles = []
    for idx, day in enumerate(days_data):
        c = idx // rows
        r = idx % rows
        cx = origin_x + c * dc_x + r * dr_x
        cy = origin_y + c * dc_y + r * dr_y
        tiles.append((cy, cx, c, r, day))

    # Strict back-to-front painter's algorithm ordering
    tiles.sort(key=lambda t: (t[0], t[1]))

    # Ground plane pass
    for cy, cx, c, r, day in tiles:
        base = (
            f"{cx:.1f},{cy:.1f} "
            f"{cx + tile_w / 2:.1f},{cy + tile_h / 2:.1f} "
            f"{cx:.1f},{cy + tile_h:.1f} "
            f"{cx - tile_w / 2:.1f},{cy + tile_h / 2:.1f}"
        )
        if day["count"] == 0:
            is_blueprint = seeded(r * 41 + c * 17 + 3) > 0.52
            if is_blueprint:
                parts.append(
                    f'<polygon points="{base}" fill="{BLUEPRINT_FILL}" '
                    f'stroke="{BLUEPRINT_STROKE}" stroke-width="0.9" stroke-dasharray="2.5,2" />'
                )
            else:
                parts.append(
                    f'<polygon points="{base}" fill="{EMPTY_FILL}" stroke="{EMPTY_STROKE}" stroke-width="0.6" />'
                )
        else:
            parts.append(
                f'<polygon points="{base}" fill="{EMPTY_FILL}" stroke="{EMPTY_STROKE}" stroke-width="0.6" />'
            )

    # Building pass + remember active site for the amber tower crane
    crane_target = None
    for cy, cx, c, r, day in tiles:
        count = day["count"]
        if count <= 0:
            continue

        level, h = map_count_to_level_and_height(count)

        top_pts = (
            f"{cx:.1f},{cy - h:.1f} "
            f"{cx + tile_w / 2:.1f},{cy + tile_h / 2 - h:.1f} "
            f"{cx:.1f},{cy + tile_h - h:.1f} "
            f"{cx - tile_w / 2:.1f},{cy + tile_h / 2 - h:.1f}"
        )
        left_pts = (
            f"{cx - tile_w / 2:.1f},{cy + tile_h / 2 - h:.1f} "
            f"{cx:.1f},{cy + tile_h - h:.1f} "
            f"{cx:.1f},{cy + tile_h:.1f} "
            f"{cx - tile_w / 2:.1f},{cy + tile_h / 2:.1f}"
        )
        right_pts = (
            f"{cx:.1f},{cy + tile_h - h:.1f} "
            f"{cx + tile_w / 2:.1f},{cy + tile_h / 2 - h:.1f} "
            f"{cx + tile_w / 2:.1f},{cy + tile_h / 2:.1f} "
            f"{cx:.1f},{cy + tile_h:.1f}"
        )

        parts.append(f'<polygon points="{left_pts}" fill="{LEFT_COLORS[level]}" />')
        parts.append(f'<polygon points="{right_pts}" fill="{RIGHT_COLORS[level]}" />')
        parts.append(f'<polygon points="{top_pts}" fill="{TOP_COLORS[level]}" opacity="0.96" />')

        # Lit windows on both visible faces
        floors = max(0, int((h - 8) / floor_h))
        for f in range(floors):
            for w in range(win_cols):
                wr_l = seeded(r * 311 + c * 59 + f * 17 + w)
                if wr_l > 0.48:
                    wx = cx - tile_w * 0.40 + w * dx_win_l
                    wy = cy + tile_h * 0.44 - h + 5 + f * floor_h + w * dy_win_l
                    wc = WIN_MAIN if wr_l > 0.84 else WIN_ALT
                    op = 0.65 + (wr_l - 0.48) * 0.65
                    parts.append(
                        f'<rect x="{wx:.1f}" y="{wy:.1f}" width="{win_w}" height="{win_h}" '
                        f'fill="{wc}" opacity="{op:.2f}" />'
                    )
                wr_r = seeded(r * 521 + c * 73 + f * 19 + w)
                if wr_r > 0.64:
                    wx = cx + 2.4 + w * dx_win_r
                    wy = cy + tile_h * 0.84 - h + 5 + f * floor_h - w * dy_win_r
                    wc = WIN_MAIN if wr_r > 0.90 else WIN_ALT
                    op = 0.45 + (wr_r - 0.64) * 0.75
                    parts.append(
                        f'<rect x="{wx:.1f}" y="{wy:.1f}" width="{win_w - 0.2:.1f}" height="{win_h - 0.2:.1f}" '
                        f'fill="{wc}" opacity="{op:.2f}" />'
                    )

        # Pick the tallest building in the most recent third as the active construction crane site
        if c >= max(0, cols - 4):
            if crane_target is None or h >= crane_target[2]:
                crane_target = (cx, cy, h)

    # Fallback: if the last 4 weeks are quiet, place the crane on the tallest building overall
    if crane_target is None:
        for cy, cx, c, r, day in tiles:
            if day["count"] > 0:
                _, h = map_count_to_level_and_height(day["count"])
                if crane_target is None or h >= crane_target[2]:
                    crane_target = (cx, cy, h)

    # Amber tower crane (Netrunner Clean signature)
    if crane_target is not None:
        cx, cy, h = crane_target
        base_y = cy + tile_h * 0.45 - h
        top_y = base_y - 26
        parts.append('<g opacity="0.95">')
        parts.append(f'  <line x1="{cx:.1f}" y1="{base_y:.1f}" x2="{cx:.1f}" y2="{top_y:.1f}" stroke="{AMBER}" stroke-width="1.6" />')
        parts.append(f'  <line x1="{cx - 10:.1f}" y1="{top_y + 4:.1f}" x2="{cx + 26:.1f}" y2="{top_y + 4:.1f}" stroke="{AMBER}" stroke-width="1.5" />')
        parts.append(f'  <line x1="{cx:.1f}" y1="{top_y:.1f}" x2="{cx + 20:.1f}" y2="{top_y + 4:.1f}" stroke="{AMBER}" stroke-width="0.9" opacity="0.85" />')
        parts.append(f'  <line x1="{cx + 22:.1f}" y1="{top_y + 4:.1f}" x2="{cx + 22:.1f}" y2="{top_y + 15:.1f}" stroke="{TEXT_MUTED}" stroke-width="0.8" stroke-dasharray="2,1.5" />')
        parts.append(f'  <circle cx="{cx:.1f}" cy="{top_y:.1f}" r="2.2" fill="{AMBER}" />')
        parts.append(f'  <circle cx="{cx + 26:.1f}" cy="{top_y + 4:.1f}" r="2.0" fill="{AMBER}" />')
        parts.append("</g>")

    # Stats readout (top-left, right under command line)
    busiest_text = (
        f'busiest <tspan fill="{TEXT_BRIGHT}" font-weight="700">{format_short_date(busiest["date"])}</tspan> ({busiest["count"]})'
        if busiest and busiest["count"] > 0
        else "first towers incoming"
    )
    parts.append(
        '<text x="22" y="76" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" '
        f'font-size="11" fill="{TEXT_MUTED}">'
        f'<tspan fill="#00E5FF" font-weight="700">{total:,}</tspan> contributions · '
        f'{active_days} active days · {busiest_text}</text>'
    )

    # Bottom-left legend
    parts.append(
        f'<g transform="translate(22, {height - 26})" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11" fill="{TEXT_MUTED}">'
    )
    parts.append('  <text x="0" y="9">0 = blueprint</text>')
    for i, color in enumerate(TOP_COLORS):
        parts.append(f'  <rect x="{96 + i * 14}" y="0" width="9" height="9" fill="{color}" rx="1" />')
    parts.append('  <text x="158" y="9">1 → 7+ contributions/day</text>')
    parts.append("</g>")

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate isometric Contribution City SVG.")
    parser.add_argument("--username", default="rafael3790", help="GitHub username")
    parser.add_argument("--days", type=int, default=90, help="Number of trailing days (e.g. 90, 180, 365)")
    parser.add_argument("--output", default="assets/contribution-city.svg", help="Output SVG path")
    parser.add_argument("--sample", action="store_true", help="Render with sample data instead of API")
    args = parser.parse_args()

    if args.sample:
        data = sample_contributions(args.days)
    else:
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not token:
            print("Error: GITHUB_TOKEN env var is required (or pass --sample).", file=sys.stderr)
            return 1
        data = fetch_contributions(args.username, args.days, token)

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_svg(data, args.days), encoding="utf-8")
    print(f"Generated {out_path} ({len(data)} days, {sum(d['count'] for d in data)} contributions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
