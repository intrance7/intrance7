#!/usr/bin/env python3
"""
3D Infotainment HUD Vector Renderer for github.com/intrance7
Mathematically projects 3D perspective cockpit geometry, rotary gauges,
isometric 3D project schematics, exploded 3D architecture slabs, and a
53-week 3D isometric contribution terrain directly into crisp pure SVGs.

Zero external runtime dependencies (stdlib only: math, json, os, urllib, subprocess).
Works both locally (via `gh api graphql` or `GITHUB_TOKEN`) and in GitHub Actions.
"""

from __future__ import annotations
import json
import math
import os
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)

USER = "intrance7"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    login
    bio
    location
    followers { totalCount }
    following { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      totalRepositoryContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
    repositories(first: 50, ownerAffiliations: OWNER, isFork: false, orderBy: {field: PUSHED_AT, direction: DESC}) {
      totalCount
      nodes {
        name
        isPrivate
        stargazerCount
        forkCount
        languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name }
          }
        }
      }
    }
  }
}
"""


def fetch_github_telemetry() -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USER}}).encode("utf-8")

    if token:
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=payload,
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "intrance7-3d-hud-renderer",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
    else:
        out = subprocess.check_output(
            ["gh", "api", "graphql", "--input", "-"],
            input=payload,
        )
        raw = json.loads(out.decode("utf-8"))

    u = raw["data"]["user"]
    cc = u["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]

    pub_repos = [r for r in u["repositories"]["nodes"] if not r["isPrivate"]]
    stars = sum(r["stargazerCount"] for r in pub_repos)
    forks = sum(r["forkCount"] for r in pub_repos)

    lang_bytes: dict[str, int] = {}
    for r in pub_repos:
        for edge in r["languages"]["edges"]:
            lname = edge["node"]["name"]
            lang_bytes[lname] = lang_bytes.get(lname, 0) + edge["size"]

    total_bytes = max(sum(lang_bytes.values()), 1)
    top_langs = sorted(lang_bytes.items(), key=lambda kv: -kv[1])
    langs_pct = [(k, round(v * 100.0 / total_bytes, 1), v) for k, v in top_langs]

    repo_stars = {r["name"]: (r["stargazerCount"], r["forkCount"]) for r in pub_repos}

    active_days = sum(1 for d in days if d["contributionCount"] > 0)
    peak_day = max(days, key=lambda d: d["contributionCount"]) if days else {"contributionCount": 0, "date": ""}

    # Current & longest streak from calendar
    longest_streak = 0
    cur = 0
    for d in days:
        if d["contributionCount"] > 0:
            cur += 1
            longest_streak = max(longest_streak, cur)
        else:
            cur = 0

    monthly: dict[str, int] = {}
    for d in days:
        m = d["date"][:7]
        monthly[m] = monthly.get(m, 0) + d["contributionCount"]
    monthly_series = sorted(monthly.items())[-12:]

    return {
        "login": u["login"],
        "followers": u["followers"]["totalCount"],
        "following": u["following"]["totalCount"],
        "total_contribs": cal["totalContributions"],
        "commits": cc["totalCommitContributions"],
        "prs": cc["totalPullRequestContributions"],
        "restricted": cc["restrictedContributionsCount"],
        "weeks": weeks,
        "days": days,
        "active_days": active_days,
        "peak_count": peak_day["contributionCount"],
        "peak_date": peak_day["date"],
        "longest_streak": longest_streak,
        "pub_repo_count": len(pub_repos),
        "stars": stars,
        "forks": forks,
        "langs_pct": langs_pct,
        "monthly_series": monthly_series,
        "repo_stars": repo_stars,
        "synced_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }


# ---------------------------------------------------------------------------
# 3D Projection & SVG Primitives
# ---------------------------------------------------------------------------

def esc(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def polar_xy(cx: float, cy: float, r: float, deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    return cx + r * math.cos(rad), cy + r * math.sin(rad)


def arc_path(cx: float, cy: float, r: float, start_deg: float, end_deg: float) -> str:
    x1, y1 = polar_xy(cx, cy, r, start_deg)
    x2, y2 = polar_xy(cx, cy, r, end_deg)
    sweep = end_deg - start_deg
    large = 1 if abs(sweep) > 180 else 0
    direction = 1 if sweep >= 0 else 0
    return f"M {x1:.2f} {y1:.2f} A {r:.2f} {r:.2f} 0 {large} {direction} {x2:.2f} {y2:.2f}"


def chamfer_rect(x: float, y: float, w: float, h: float, c: float = 14.0) -> str:
    """Octagonal avionics/infotainment chamfered glass frame path."""
    return (
        f"M {x+c:.1f} {y:.1f} "
        f"L {x+w-c:.1f} {y:.1f} "
        f"L {x+w:.1f} {y+c:.1f} "
        f"L {x+w:.1f} {y+h-c:.1f} "
        f"L {x+w-c:.1f} {y+h:.1f} "
        f"L {x+c:.1f} {y+h:.1f} "
        f"L {x:.1f} {y+h-c:.1f} "
        f"L {x:.1f} {y+c:.1f} Z"
    )


def iso_point(x: float, y: float, z: float, ox: float, oy: float, sx: float = 1.0, sy: float = 0.52) -> tuple[float, float]:
    """True isometric projection: x -> down-right, y -> down-left, z -> vertical up."""
    px = ox + (x - y) * sx
    py = oy + (x + y) * sy - z
    return px, py


def iso_box(
    x: float, y: float, z0: float,
    dx: float, dy: float, dz: float,
    ox: float, oy: float,
    sx: float, sy: float,
    c_top: str, c_left: str, c_right: str,
    stroke: str = "none", stroke_op: float = 0.0, fill_op: float = 1.0,
) -> str:
    """Renders an extruded 3D isometric rectangular prism (left, right, top faces)."""
    # 8 corners
    p000 = iso_point(x, y, z0, ox, oy, sx, sy)
    p100 = iso_point(x + dx, y, z0, ox, oy, sx, sy)
    p010 = iso_point(x, y + dy, z0, ox, oy, sx, sy)
    p110 = iso_point(x + dx, y + dy, z0, ox, oy, sx, sy)

    p001 = iso_point(x, y, z0 + dz, ox, oy, sx, sy)
    p101 = iso_point(x + dx, y, z0 + dz, ox, oy, sx, sy)
    p011 = iso_point(x, y + dy, z0 + dz, ox, oy, sx, sy)
    p111 = iso_point(x + dx, y + dy, z0 + dz, ox, oy, sx, sy)

    st = f' stroke="{stroke}" stroke-opacity="{stroke_op:.2f}" stroke-width="0.7"' if stroke != "none" else ""
    fo = f' fill-opacity="{fill_op:.2f}"' if fill_op < 0.999 else ""

    # Front-left face: (x, y+dy) -> (x+dx, y+dy)
    left_pts = f"{p010[0]:.2f},{p010[1]:.2f} {p110[0]:.2f},{p110[1]:.2f} {p111[0]:.2f},{p111[1]:.2f} {p011[0]:.2f},{p011[1]:.2f}"
    # Front-right face: (x+dx, y) -> (x+dx, y+dy)
    right_pts = f"{p100[0]:.2f},{p100[1]:.2f} {p110[0]:.2f},{p110[1]:.2f} {p111[0]:.2f},{p111[1]:.2f} {p101[0]:.2f},{p101[1]:.2f}"
    # Top face
    top_pts = f"{p001[0]:.2f},{p001[1]:.2f} {p101[0]:.2f},{p101[1]:.2f} {p111[0]:.2f},{p111[1]:.2f} {p011[0]:.2f},{p011[1]:.2f}"

    out = []
    if dz > 0.2:
        out.append(f'<polygon points="{left_pts}" fill="{c_left}"{fo}{st}/>')
        out.append(f'<polygon points="{right_pts}" fill="{c_right}"{fo}{st}/>')
    out.append(f'<polygon points="{top_pts}" fill="{c_top}"{fo}{st}/>')
    return "\n".join(out)


COMMON_STYLES = """
      .sans { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, Roboto, Helvetica, Arial, sans-serif; }
      .mono { font-family: ui-monospace, SFMono-Regular, "Cascadia Mono", "JetBrains Mono", Menlo, Consolas, monospace; font-variant-numeric: tabular-nums; }
      @keyframes pulseLed {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.35; }
      }
      @keyframes sweepSpin {
        from { transform: rotate(0deg); }
        to { transform: rotate(360deg); }
      }
      @keyframes dashFlow {
        to { stroke-dashoffset: -48; }
      }
      @keyframes scanVert {
        0%, 100% { transform: translateY(0px); opacity: 0.75; }
        50% { transform: translateY(78px); opacity: 0.95; }
      }
      @keyframes floatSlow {
        0%, 100% { transform: translateY(0px); }
        50% { transform: translateY(-4px); }
      }
      .led { animation: pulseLed 2.4s ease-in-out infinite; }
      .bus-flow { stroke-dasharray: 5 7; animation: dashFlow 2.6s linear infinite; }
      .scan-bar { animation: scanVert 4.8s ease-in-out infinite; }
      .float-3d { animation: floatSlow 5.2s ease-in-out infinite; }
"""


# ---------------------------------------------------------------------------
# 1. PANORAMIC 3D COCKPIT CLUSTER (assets/hud-cockpit.svg — 1200x430)
# ---------------------------------------------------------------------------

def render_cockpit(data: dict) -> str:
    W, H = 1200, 430

    # Perspective floor & ceiling grid inside center spatial viewport (cx=600, horizon y=198)
    vp_x, vp_y = 600.0, 196.0
    persp_lines = []

    # Floor perspective rays fanning from vanishing point to floor y=362 (clamped to x=[375..825])
    for i in range(-9, 10):
        bx = vp_x + i * 44.0
        t0 = 0.18
        x0 = vp_x + (bx - vp_x) * t0
        y0 = vp_y + (360.0 - vp_y) * t0
        op = max(0.04, 0.22 - abs(i) * 0.018)
        persp_lines.append(
            f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{bx:.1f}" y2="360" stroke="#38BDF8" stroke-opacity="{op:.3f}" stroke-width="0.9"/>'
        )
    # Floor depth cross-lines (1/z perspective spacing)
    for k in range(1, 11):
        z = k * 0.42
        t = 1.0 / (1.0 + z)
        # map t in (0..1) so close is y=360, far is y=225
        depth_t = 0.18 + 0.82 * (1.0 - k / 11.0) ** 1.75
        y = vp_y + (360.0 - vp_y) * depth_t
        half_w = 215.0 * (0.35 + 0.65 * depth_t)
        op = 0.05 + 0.16 * depth_t
        persp_lines.append(
            f'<line x1="{vp_x - half_w:.1f}" y1="{y:.1f}" x2="{vp_x + half_w:.1f}" y2="{y:.1f}" stroke="#38BDF8" stroke-opacity="{op:.3f}" stroke-width="0.85"/>'
        )

    # Ceiling subtle perspective rays
    for i in range(-6, 7):
        tx = vp_x + i * 48.0
        t0 = 0.25
        x0 = vp_x + (tx - vp_x) * t0
        y0 = vp_y + (64.0 - vp_y) * t0
        op = max(0.03, 0.12 - abs(i) * 0.014)
        persp_lines.append(
            f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{tx:.1f}" y2="64" stroke="#38BDF8" stroke-opacity="{op:.3f}" stroke-width="0.75"/>'
        )

    # Center 3D Wireframe Geodesic / Toroidal Spatial Core (projected with 3D pitch=24deg, roll=-11deg)
    pitch = math.radians(24.0)
    roll = math.radians(-11.0)
    R_sphere = 68.0
    scx, scy = 600.0, 208.0

    def proj3d(X: float, Y: float, Z: float) -> tuple[float, float, float]:
        # Rotate around Z (roll), then X (pitch)
        x1 = X * math.cos(roll) - Y * math.sin(roll)
        y1 = X * math.sin(roll) + Y * math.cos(roll)
        z1 = Z
        y2 = y1 * math.cos(pitch) - z1 * math.sin(pitch)
        z2 = y1 * math.sin(pitch) + z1 * math.cos(pitch)
        fov = 340.0
        scale = fov / (fov + z2 + 40.0)
        return scx + x1 * scale, scy + y2 * scale, z2

    mesh_paths = []
    # Latitude rings on 3D sphere
    for lat_deg in (-60, -35, -12, 12, 35, 60):
        lat = math.radians(lat_deg)
        r_ring = R_sphere * math.cos(lat)
        y_ring = R_sphere * math.sin(lat)
        pts_front = []
        pts_back = []
        for step in range(0, 73):
            lon = math.radians(step * 5.0)
            px, py, pz = proj3d(r_ring * math.cos(lon), y_ring, r_ring * math.sin(lon))
            if pz <= 0:
                pts_front.append(f"{px:.1f},{py:.1f}")
            else:
                pts_back.append(f"{px:.1f},{py:.1f}")
        # Full ring subtle, front arc brighter
        full_pts = " ".join(
            f"{proj3d(r_ring * math.cos(math.radians(s*5)), y_ring, r_ring * math.sin(math.radians(s*5)))[0]:.1f},"
            f"{proj3d(r_ring * math.cos(math.radians(s*5)), y_ring, r_ring * math.sin(math.radians(s*5)))[1]:.1f}"
            for s in range(73)
        )
        color = "#00F5A0" if abs(lat_deg) <= 15 else "#38BDF8"
        op = 0.42 if abs(lat_deg) <= 15 else 0.24
        mesh_paths.append(f'<polyline points="{full_pts}" fill="none" stroke="{color}" stroke-opacity="{op}" stroke-width="1"/>')

    # Longitude meridians on 3D sphere
    for lon_deg in range(0, 180, 30):
        lon = math.radians(lon_deg)
        pts = []
        for step in range(0, 73):
            a = math.radians(step * 5.0)
            X = R_sphere * math.sin(a) * math.cos(lon)
            Y = R_sphere * math.cos(a)
            Z = R_sphere * math.sin(a) * math.sin(lon)
            px, py, _ = proj3d(X, Y, Z)
            pts.append(f"{px:.1f},{py:.1f}")
        mesh_paths.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#38BDF8" stroke-opacity="0.22" stroke-width="0.95"/>')

    # Outer tilted 3D LiDAR orbital ring with nodes
    orbit_pts = []
    orbit_nodes = []
    for step in range(0, 91):
        a = math.radians(step * 4.0)
        X = 112.0 * math.cos(a)
        Y = 14.0 * math.sin(a * 2.0)
        Z = 112.0 * math.sin(a)
        px, py, pz = proj3d(X, Y, Z)
        orbit_pts.append(f"{px:.1f},{py:.1f}")
        if step in (12, 38, 66):
            nc = "#00F5A0" if step == 12 else ("#FF7A3D" if step == 38 else "#38BDF8")
            orbit_nodes.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="{nc}"/>')
            orbit_nodes.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="7.5" fill="none" stroke="{nc}" stroke-opacity="0.45" stroke-width="1"/>')
    mesh_paths.append(f'<polyline points="{" ".join(orbit_pts)}" fill="none" stroke="#00F5A0" stroke-opacity="0.55" stroke-width="1.3" class="bus-flow"/>')
    mesh_paths.extend(orbit_nodes)

    # 3D Coordinate Triad at center core
    ax_o = proj3d(0, 0, 0)
    ax_x = proj3d(88, 0, 0)
    ax_y = proj3d(0, -80, 0)
    ax_z = proj3d(0, 0, -88)
    axes_svg = f"""
      <line x1="564" y1="168" x2="580" y2="168" stroke="#38BDF8" stroke-opacity="0.35" stroke-width="1"/>
      <line x1="620" y1="168" x2="636" y2="168" stroke="#38BDF8" stroke-opacity="0.35" stroke-width="1"/>
      <line x1="572" y1="248" x2="584" y2="248" stroke="#38BDF8" stroke-opacity="0.35" stroke-width="1"/>
      <line x1="616" y1="248" x2="628" y2="248" stroke="#38BDF8" stroke-opacity="0.35" stroke-width="1"/>
      <line x1="{ax_o[0]:.1f}" y1="{ax_o[1]:.1f}" x2="{ax_x[0]:.1f}" y2="{ax_x[1]:.1f}" stroke="#FF7A3D" stroke-opacity="0.85" stroke-width="1.3"/>
      <text x="{ax_x[0]+6:.1f}" y="{ax_x[1]+3:.1f}" fill="#FF7A3D" font-size="9.5" font-weight="700" class="mono">+X</text>
      <line x1="{ax_o[0]:.1f}" y1="{ax_o[1]:.1f}" x2="{ax_y[0]:.1f}" y2="{ax_y[1]:.1f}" stroke="#00F5A0" stroke-opacity="0.85" stroke-width="1.3"/>
      <text x="{ax_y[0]+6:.1f}" y="{ax_y[1]+2:.1f}" fill="#00F5A0" font-size="9.5" font-weight="700" class="mono">+Y</text>
      <line x1="{ax_o[0]:.1f}" y1="{ax_o[1]:.1f}" x2="{ax_z[0]:.1f}" y2="{ax_z[1]:.1f}" stroke="#38BDF8" stroke-opacity="0.85" stroke-width="1.3"/>
      <text x="{ax_z[0]-18:.1f}" y="{ax_z[1]+10:.1f}" fill="#38BDF8" font-size="9.5" font-weight="700" class="mono">+Z</text>
      <circle cx="{ax_o[0]:.1f}" cy="{ax_o[1]:.1f}" r="3.5" fill="#FFFFFF"/>
    """

    # Azimuth compass ticks along top of center viewport (x=420..780, y=64)
    compass_svg = []
    for idx, deg_val in enumerate(range(60, 96, 1)):
        cx_t = 425 + idx * 10
        major = (deg_val % 5 == 0)
        th = 8 if major else 4
        op = 0.55 if major else 0.22
        compass_svg.append(f'<line x1="{cx_t}" y1="54" x2="{cx_t}" y2="{54+th}" stroke="#94A3B8" stroke-opacity="{op}" stroke-width="1"/>')
        if deg_val % 10 == 0:
            compass_svg.append(f'<text x="{cx_t}" y="73" text-anchor="middle" fill="#64748B" font-size="8.5" class="mono">{deg_val:03d}°</text>')
    # Center heading marker at 077° E (Gurugram longitude 77.03E!)
    compass_svg.append('<polygon points="595,48 600,54 605,48" fill="#00F5A0"/>')

    # Right Bay: Twin Automotive Rotary Gauges
    # Gauge 1: Output Tachometer (cx=915, cy=188, r=72) — sweep 135 deg to 405 deg (270 deg sweep)
    def build_tach(cx: float, cy: float, r: float, pct: float, accent: str, val_str: str, unit_str: str, sub_str: str) -> str:
        s_deg, e_deg = 135.0, 405.0
        span = e_deg - s_deg
        act_deg = s_deg + span * max(0.05, min(1.0, pct))
        ticks = []
        for t_i in range(28):
            ang = s_deg + (span / 27.0) * t_i
            is_maj = (t_i % 3 == 0)
            r_out = r + 10
            r_in = r + (3 if is_maj else 6)
            x1, y1 = polar_xy(cx, cy, r_in, ang)
            x2, y2 = polar_xy(cx, cy, r_out, ang)
            lit = ang <= act_deg + 0.5
            tc = accent if lit else "#334155"
            top = 0.85 if (lit and is_maj) else (0.45 if lit else (0.55 if is_maj else 0.28))
            tw = 1.6 if is_maj else 1.0
            ticks.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{tc}" stroke-opacity="{top}" stroke-width="{tw}"/>')

        bg_arc = arc_path(cx, cy, r, s_deg, e_deg)
        fg_arc = arc_path(cx, cy, r, s_deg, act_deg)
        in_arc = arc_path(cx, cy, r - 11, s_deg, e_deg)
        nx, ny = polar_xy(cx, cy, r, act_deg)

        return f"""
        <g>
          <circle cx="{cx}" cy="{cy}" r="{r+17}" fill="#070B12" fill-opacity="0.88" stroke="#1E293B" stroke-width="1.2"/>
          <circle cx="{cx}" cy="{cy}" r="{r-20}" fill="#0A101A" stroke="#1E293B" stroke-opacity="0.7" stroke-width="1"/>
          {"".join(ticks)}
          <path d="{bg_arc}" fill="none" stroke="#1E293B" stroke-width="6.5" stroke-linecap="round"/>
          <path d="{in_arc}" fill="none" stroke="#1E293B" stroke-opacity="0.5" stroke-width="1.2" stroke-dasharray="2 4"/>
          <path d="{fg_arc}" fill="none" stroke="{accent}" stroke-width="6.5" stroke-linecap="round" filter="url(#softGlow)"/>
          <circle cx="{nx:.1f}" cy="{ny:.1f}" r="4.2" fill="#FFFFFF" stroke="{accent}" stroke-width="2"/>
          <text x="{cx}" y="{cy-2}" text-anchor="middle" fill="#F8FAFC" font-size="25" font-weight="800" letter-spacing="-0.8" class="mono">{esc(val_str)}</text>
          <text x="{cx}" y="{cy+15}" text-anchor="middle" fill="{accent}" font-size="9.5" font-weight="700" letter-spacing="1.2" class="mono">{esc(unit_str)}</text>
          <text x="{cx}" y="{cy+54}" text-anchor="middle" fill="#94A3B8" font-size="10" font-weight="600" letter-spacing="0.6" class="mono">{esc(sub_str)}</text>
        </g>
        """

    total_c = data["total_contribs"]
    # Normalize against 650 annual target so gauge sits around ~80% dynamic redline zone
    g1 = build_tach(908, 184, 58, min(0.94, total_c / 640.0), "#00F5A0", str(total_c), "OPS / YR", f"{data['commits']} COMMITS · {data['prs']} PRS")

    # Gauge 2: Multi-segment Language Torque Dial (cx=1086, cy=184, r=58)
    langs = data["langs_pct"]
    ts_pct = next((p for k, p, _ in langs if k == "TypeScript"), 76.8)
    py_pct = next((p for k, p, _ in langs if k == "Python"), 13.8)
    js_pct = next((p for k, p, _ in langs if k == "JavaScript"), 7.7)

    def build_lang_dial(cx: float, cy: float, r: float) -> str:
        s_deg, span = 135.0, 270.0
        a1 = s_deg + span * (ts_pct / 100.0)
        a2 = a1 + span * (py_pct / 100.0)
        a3 = min(405.0, a2 + max(6.0, span * (js_pct / 100.0)))

        ticks = []
        for t_i in range(28):
            ang = s_deg + (span / 27.0) * t_i
            is_maj = (t_i % 3 == 0)
            x1, y1 = polar_xy(cx, cy, r + (3 if is_maj else 6), ang)
            x2, y2 = polar_xy(cx, cy, r + 10, ang)
            tc = "#38BDF8" if ang <= a1 else ("#00F5A0" if ang <= a2 else "#FF7A3D")
            ticks.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{tc}" stroke-opacity="{0.75 if is_maj else 0.35}" stroke-width="{1.5 if is_maj else 1.0}"/>')

        return f"""
        <g>
          <circle cx="{cx}" cy="{cy}" r="{r+17}" fill="#070B12" fill-opacity="0.88" stroke="#1E293B" stroke-width="1.2"/>
          <circle cx="{cx}" cy="{cy}" r="{r-20}" fill="#0A101A" stroke="#1E293B" stroke-opacity="0.7" stroke-width="1"/>
          {"".join(ticks)}
          <path d="{arc_path(cx, cy, r, s_deg, 405.0)}" fill="none" stroke="#1E293B" stroke-width="6.5" stroke-linecap="round"/>
          <path d="{arc_path(cx, cy, r, s_deg, max(s_deg+4, a1-3))}" fill="none" stroke="#38BDF8" stroke-width="6.5" stroke-linecap="round" filter="url(#softGlow)"/>
          <path d="{arc_path(cx, cy, r, a1+2, max(a1+5, a2-2))}" fill="none" stroke="#00F5A0" stroke-width="6.5" stroke-linecap="round"/>
          <path d="{arc_path(cx, cy, r, a2+2, max(a2+5, a3))}" fill="none" stroke="#FF7A3D" stroke-width="6.5" stroke-linecap="round"/>
          <text x="{cx}" y="{cy-2}" text-anchor="middle" fill="#F8FAFC" font-size="23" font-weight="800" letter-spacing="-0.8" class="mono">{ts_pct:.0f}%</text>
          <text x="{cx}" y="{cy+15}" text-anchor="middle" fill="#38BDF8" font-size="9.5" font-weight="700" letter-spacing="1.2" class="mono">TYPESCRIPT</text>
          <text x="{cx}" y="{cy+54}" text-anchor="middle" fill="#94A3B8" font-size="10" font-weight="600" letter-spacing="0.4" class="mono">PY {py_pct:.0f}% · JS {js_pct:.0f}% · YARA</text>
        </g>
        """

    g2 = build_lang_dial(1080, 184, 58)

    outer_frame = chamfer_rect(2, 2, W - 4, H - 4, 22)
    inner_bezel = chamfer_rect(14, 14, W - 28, H - 28, 16)
    left_panel = chamfer_rect(28, 52, 344, 310, 14)
    right_panel = chamfer_rect(816, 52, 356, 310, 14)

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="chassisBg" x1="0" y1="0" x2="{W}" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#05070B"/>
      <stop offset="50%" stop-color="#0A101C"/>
      <stop offset="100%" stop-color="#05070C"/>
    </linearGradient>
    <radialGradient id="viewportDepth" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(600 198) scale(340 210)">
      <stop offset="0%" stop-color="#0E2238" stop-opacity="0.58"/>
      <stop offset="55%" stop-color="#091322" stop-opacity="0.25"/>
      <stop offset="100%" stop-color="#05070B" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="rimHighlight" x1="0" y1="0" x2="{W}" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.45"/>
      <stop offset="35%" stop-color="#00F5A0" stop-opacity="0.28"/>
      <stop offset="70%" stop-color="#1E293B" stop-opacity="0.5"/>
      <stop offset="100%" stop-color="#FF7A3D" stop-opacity="0.35"/>
    </linearGradient>
    <linearGradient id="topSpecular" x1="120" y1="0" x2="1080" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0"/>
      <stop offset="25%" stop-color="#38BDF8" stop-opacity="0.75"/>
      <stop offset="50%" stop-color="#00F5A0" stop-opacity="0.9"/>
      <stop offset="75%" stop-color="#38BDF8" stop-opacity="0.75"/>
      <stop offset="100%" stop-color="#38BDF8" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="glassCard" x1="0" y1="52" x2="0" y2="362" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#0C1320" stop-opacity="0.86"/>
      <stop offset="100%" stop-color="#070B13" stop-opacity="0.92"/>
    </linearGradient>
    <filter id="softGlow" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="2.4" result="blur"/>
      <feMerge>
        <feMergeNode in="blur"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    <clipPath id="cockpitClip">
      <path d="{inner_bezel}"/>
    </clipPath>
    <clipPath id="centerVpClip">
      <rect x="380" y="46" width="440" height="316" rx="12"/>
    </clipPath>
    <style>{COMMON_STYLES}</style>
  </defs>

  <!-- Outer Anodized Cockpit Housing -->
  <path d="{outer_frame}" fill="#030508" stroke="url(#rimHighlight)" stroke-width="1.5"/>
  <path d="{inner_bezel}" fill="url(#chassisBg)" stroke="#1E293B" stroke-width="1.1"/>

  <g clip-path="url(#cockpitClip)">
    <!-- Top Curved Glass Fresnel Highlight -->
    <rect x="140" y="14" width="920" height="2" fill="url(#topSpecular)"/>

    <!-- Top Cockpit Status Bar -->
    <rect x="14" y="14" width="1172" height="28" fill="#080D16" fill-opacity="0.9"/>
    <line x1="14" y1="42" x2="1186" y2="42" stroke="#1E293B" stroke-width="1"/>
    <circle cx="34" cy="28" r="3.8" fill="#00F5A0" class="led"/>
    <text x="46" y="32" fill="#00F5A0" font-size="10" font-weight="700" letter-spacing="1.4" class="mono">HMI.3D // SYS.ONLINE</text>
    <text x="218" y="32" fill="#64748B" font-size="10" font-weight="600" letter-spacing="1.1" class="mono">ID: INTRANCE7</text>
    <text x="600" y="32" text-anchor="middle" fill="#94A3B8" font-size="10" font-weight="700" letter-spacing="1.8" class="mono">28.4595° N · 77.0266° E // GURUGRAM, IN</text>
    <text x="1168" y="32" text-anchor="end" fill="#64748B" font-size="10" font-weight="600" letter-spacing="1.0" class="mono">RENDER: 60 FPS · VECTOR 3D</text>

    <!-- CENTER BAY: 3D Perspective Spatial LiDAR Viewport -->
    <g clip-path="url(#centerVpClip)">
      <rect x="380" y="46" width="440" height="316" fill="url(#viewportDepth)"/>
      {"".join(persp_lines)}
      <!-- Horizon Line -->
      <line x1="385" y1="{vp_y}" x2="815" y2="{vp_y}" stroke="#38BDF8" stroke-opacity="0.32" stroke-width="1" stroke-dasharray="3 5"/>

      <!-- Azimuth Compass Tape -->
      {"".join(compass_svg)}

      <!-- HUD Corner Reticle Brackets -->
      <path d="M 394 74 L 394 58 L 410 58" stroke="#38BDF8" stroke-opacity="0.65" stroke-width="1.4"/>
      <path d="M 806 74 L 806 58 L 790 58" stroke="#38BDF8" stroke-opacity="0.65" stroke-width="1.4"/>
      <path d="M 394 338 L 394 354 L 410 354" stroke="#38BDF8" stroke-opacity="0.65" stroke-width="1.4"/>
      <path d="M 806 338 L 806 354 L 790 354" stroke="#38BDF8" stroke-opacity="0.65" stroke-width="1.4"/>

      <!-- 3D Projected Geodesic Spatial Mesh + LiDAR Orbit -->
      <g class="float-3d">
        {"".join(mesh_paths)}
        {axes_svg}
      </g>

      <!-- Spatial Viewport Telemetry Overlays -->
      <text x="402" y="98" fill="#38BDF8" font-size="9.5" font-weight="700" letter-spacing="1.1" class="mono">SPATIAL CORE // WEBGL · XAI</text>
      <text x="402" y="112" fill="#64748B" font-size="9" class="mono">FOV 65° · PITCH +24° · ROLL -11°</text>

      <rect x="398" y="320" width="132" height="24" rx="5" fill="#070C14" fill-opacity="0.86" stroke="#1E293B"/>
      <text x="464" y="336" text-anchor="middle" fill="#00F5A0" font-size="9.5" font-weight="700" class="mono">FRAME: &lt;16.6ms</text>

      <rect x="670" y="320" width="132" height="24" rx="5" fill="#070C14" fill-opacity="0.86" stroke="#1E293B"/>
      <text x="736" y="336" text-anchor="middle" fill="#38BDF8" font-size="9.5" font-weight="700" class="mono">REPOS: {data['pub_repo_count']} PUBLIC</text>
    </g>

    <!-- LEFT BAY: Operator Identity & Active Subsystems -->
    <path d="{left_panel}" fill="url(#glassCard)" stroke="#1E293B" stroke-width="1.2"/>
    <path d="M 44 52 L 196 52" stroke="#00F5A0" stroke-width="2"/>

    <text x="48" y="80" fill="#00F5A0" font-size="10.5" font-weight="700" letter-spacing="1.6" class="mono">OPERATOR // @INTRANCE7</text>
    <text x="48" y="122" fill="#F8FAFC" font-size="36" font-weight="800" letter-spacing="-1.1" class="sans">Tanishq Sethi</text>
    <rect x="48" y="134" width="96" height="22" rx="5" fill="#00F5A0" fill-opacity="0.1" stroke="#00F5A0" stroke-opacity="0.35"/>
    <text x="96" y="149" text-anchor="middle" fill="#00F5A0" font-size="10.5" font-weight="700" letter-spacing="0.8" class="mono">inTR4NCE</text>
    <rect x="152" y="134" width="198" height="22" rx="5" fill="#111827" stroke="#1E293B"/>
    <text x="251" y="149" text-anchor="middle" fill="#CBD5E1" font-size="10" font-weight="600" class="mono">B.Tech CSE · Cyber Security</text>

    <text x="48" y="182" fill="#94A3B8" font-size="12.5" class="mono">&gt; "Writing code that works… eventually."</text>

    <line x1="48" y1="198" x2="352" y2="198" stroke="#1E293B" stroke-width="1"/>

    <!-- Hardware Domain Annunciators -->
    <g transform="translate(48, 212)" class="mono">
      <rect x="0" y="0" width="304" height="38" rx="7" fill="#0A101A" stroke="#1E293B"/>
      <rect x="0" y="0" width="3.5" height="38" rx="1.5" fill="#38BDF8"/>
      <text x="14" y="16" fill="#F1F5F9" font-size="11" font-weight="700">3D WEBGL &amp; REAL-TIME VISION</text>
      <text x="14" y="30" fill="#64748B" font-size="9.5">Three.js · R3F · GLSL Shaders · MediaPipe 478pt</text>

      <rect x="0" y="46" width="304" height="38" rx="7" fill="#0A101A" stroke="#1E293B"/>
      <rect x="0" y="46" width="3.5" height="38" rx="1.5" fill="#00F5A0"/>
      <text x="14" y="62" fill="#F1F5F9" font-size="11" font-weight="700">STATIC MALWARE &amp; XAI ENGINES</text>
      <text x="14" y="76" fill="#64748B" font-size="9.5">PE32+ Binary Parsing · YARA · SHAP Attribution</text>

      <rect x="0" y="92" width="304" height="38" rx="7" fill="#0A101A" stroke="#1E293B"/>
      <rect x="0" y="92" width="3.5" height="38" rx="1.5" fill="#FF7A3D"/>
      <text x="14" y="108" fill="#F1F5F9" font-size="11" font-weight="700">FULL-STACK PRODUCTION WEB</text>
      <text x="14" y="122" fill="#64748B" font-size="9.5">Next.js 16 · FastAPI · Postgres · Redis · WASM</text>
    </g>

    <!-- RIGHT BAY: Dual Rotary Instrument Cluster -->
    <path d="{right_panel}" fill="url(#glassCard)" stroke="#1E293B" stroke-width="1.2"/>
    <path d="M 1020 52 L 1156 52" stroke="#38BDF8" stroke-width="2"/>
    <text x="836" y="80" fill="#38BDF8" font-size="10.5" font-weight="700" letter-spacing="1.5" class="mono">TELEMETRY // LIVE CLUSTER</text>
    <text x="1152" y="80" text-anchor="end" fill="#64748B" font-size="9.5" class="mono">★ {data['stars']} · ⑂ {data['forks']}</text>

    {g1}
    {g2}

    <!-- Digital Odometer Strip under Gauges -->
    <g transform="translate(834, 272)" class="mono">
      <rect x="0" y="0" width="102" height="72" rx="7" fill="#090E17" stroke="#1E293B"/>
      <text x="51" y="22" text-anchor="middle" fill="#64748B" font-size="9" font-weight="700" letter-spacing="0.8">PEAK / DAY</text>
      <text x="51" y="46" text-anchor="middle" fill="#FF7A3D" font-size="20" font-weight="800">{data['peak_count']}</text>
      <text x="51" y="62" text-anchor="middle" fill="#475569" font-size="8.5">{esc(data['peak_date'][5:] or '09-03')}</text>

      <rect x="110" y="0" width="102" height="72" rx="7" fill="#090E17" stroke="#1E293B"/>
      <text x="161" y="22" text-anchor="middle" fill="#64748B" font-size="9" font-weight="700" letter-spacing="0.8">ACTIVE DAYS</text>
      <text x="161" y="46" text-anchor="middle" fill="#00F5A0" font-size="20" font-weight="800">{data['active_days']}</text>
      <text x="161" y="62" text-anchor="middle" fill="#475569" font-size="8.5">STREAK {data['longest_streak']}D</text>

      <rect x="220" y="0" width="100" height="72" rx="7" fill="#090E17" stroke="#1E293B"/>
      <text x="270" y="22" text-anchor="middle" fill="#64748B" font-size="9" font-weight="700" letter-spacing="0.8">FOLLOWERS</text>
      <text x="270" y="46" text-anchor="middle" fill="#38BDF8" font-size="20" font-weight="800">{data['followers']}</text>
      <text x="270" y="62" text-anchor="middle" fill="#475569" font-size="8.5">{data['stars']} STARS</text>
    </g>

    <!-- BOTTOM INFOTAINMENT DOCK BAR -->
    <rect x="14" y="374" width="1172" height="42" fill="#070B13" fill-opacity="0.95"/>
    <line x1="14" y1="374" x2="1186" y2="374" stroke="#1E293B" stroke-width="1"/>

    <g transform="translate(36, 384)" class="mono" font-size="10" font-weight="700">
      <rect x="0" y="0" width="184" height="22" rx="5" fill="#00F5A0" fill-opacity="0.1" stroke="#00F5A0" stroke-opacity="0.35"/>
      <text x="92" y="15" text-anchor="middle" fill="#00F5A0">[01] ZERAVYNEX · XAI</text>

      <rect x="196" y="0" width="196" height="22" rx="5" fill="#38BDF8" fill-opacity="0.1" stroke="#38BDF8" stroke-opacity="0.35"/>
      <text x="294" y="15" text-anchor="middle" fill="#38BDF8">[02] HAIRCUTAI · 3D 60FPS</text>

      <rect x="404" y="0" width="192" height="22" rx="5" fill="#FF7A3D" fill-opacity="0.1" stroke="#FF7A3D" stroke-opacity="0.35"/>
      <text x="500" y="15" text-anchor="middle" fill="#FF7A3D">[03] AKSHARSETU · R3F</text>

      <rect x="608" y="0" width="214" height="22" rx="5" fill="#A78BFA" fill-opacity="0.1" stroke="#A78BFA" stroke-opacity="0.35"/>
      <text x="715" y="15" text-anchor="middle" fill="#C4B5FD">[04] SETHI ALUMINIUM · 3D</text>

      <text x="1128" y="15" text-anchor="end" fill="#64748B" font-size="9.5">SYNC // {esc(data['synced_utc'])}</text>
    </g>
  </g>
</svg>
"""


# ---------------------------------------------------------------------------
# 2. TACTILE 3D BEVELED HARDWARE DOCK BUTTONS (assets/btn-*.svg)
# ---------------------------------------------------------------------------

def render_dock_button(code: str, label: str, sub: str, accent: str, icon_svg: str, width: int = 280) -> str:
    H = 54
    outer = chamfer_rect(1.5, 1.5, width - 3, H - 3, 10)
    return f"""<svg width="{width}" height="{H}" viewBox="0 0 {width} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="btnBg_{code}" x1="0" y1="0" x2="0" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#101827"/>
      <stop offset="100%" stop-color="#070B12"/>
    </linearGradient>
    <style>{COMMON_STYLES}</style>
  </defs>
  <path d="{outer}" fill="url(#btnBg_{code})" stroke="#1E293B" stroke-width="1.3"/>
  <path d="M 14 2 L {width-14} 2" stroke="{accent}" stroke-opacity="0.65" stroke-width="1.5"/>
  <rect x="14" y="11" width="32" height="32" rx="7" fill="{accent}" fill-opacity="0.12" stroke="{accent}" stroke-opacity="0.4"/>
  {icon_svg}
  <text x="58" y="24" fill="#F8FAFC" font-size="12" font-weight="700" letter-spacing="0.5" class="mono">{esc(label)}</text>
  <text x="58" y="40" fill="#64748B" font-size="10" font-weight="600" class="mono">{esc(sub)}</text>
  <text x="{width-18}" y="31" text-anchor="end" fill="{accent}" font-size="13" font-weight="700" class="mono">↗</text>
</svg>
"""


# ---------------------------------------------------------------------------
# 3. 3D ISOMETRIC PROJECT CARTRIDGES (assets/mod-*.svg — 590x316 each)
# ---------------------------------------------------------------------------

def render_module_card(
    slot: str,
    title: str,
    category: str,
    badge: str,
    accent: str,
    summary_1: str,
    summary_2: str,
    specs: list[tuple[str, str]],
    tags: list[str],
    diagram_svg: str,
) -> str:
    W, H = 590, 316
    frame = chamfer_rect(1.5, 1.5, W - 3, H - 3, 16)
    well = chamfer_rect(368, 52, 204, 198, 12)

    spec_rows = []
    for idx, (k, v) in enumerate(specs):
        ry = 152 + idx * 28
        spec_rows.append(
            f'<rect x="24" y="{ry}" width="334" height="23" rx="5" fill="#0A101B" stroke="#1E293B" stroke-opacity="0.85"/>'
            f'<text x="33" y="{ry+15}" fill="{accent}" font-size="9.5" font-weight="700" class="mono">{esc(k)}</text>'
            f'<text x="112" y="{ry+15}" fill="#CBD5E1" font-size="9.8" class="mono">{esc(v)}</text>'
        )

    tag_pills = []
    tx = 24
    for t in tags:
        tw = max(58, len(t) * 7 + 18)
        tag_pills.append(
            f'<rect x="{tx}" y="270" width="{tw}" height="24" rx="6" fill="#0D1422" stroke="#1E293B"/>'
            f'<text x="{tx + tw/2:.1f}" y="286" text-anchor="middle" fill="#E2E8F0" font-size="10" font-weight="600" class="mono">{esc(t)}</text>'
        )
        tx += tw + 8

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="mBg_{slot}" x1="0" y1="0" x2="{W}" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#070B12"/>
      <stop offset="60%" stop-color="#0B111D"/>
      <stop offset="100%" stop-color="#06090F"/>
    </linearGradient>
    <radialGradient id="mGlow_{slot}" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(470 148) scale(165 145)">
      <stop offset="0%" stop-color="{accent}" stop-opacity="0.20"/>
      <stop offset="100%" stop-color="{accent}" stop-opacity="0"/>
    </radialGradient>
    <style>{COMMON_STYLES}</style>
  </defs>

  <path d="{frame}" fill="url(#mBg_{slot})" stroke="#1E293B" stroke-width="1.4"/>
  <path d="{frame}" fill="url(#mGlow_{slot})"/>
  <path d="M 22 2 L 240 2" stroke="{accent}" stroke-width="2.4"/>

  <!-- Top Telemetry Header -->
  <text x="24" y="30" fill="{accent}" font-size="10" font-weight="700" letter-spacing="1.4" class="mono">[{esc(slot)}] // {esc(category)}</text>
  <rect x="448" y="14" width="122" height="24" rx="6" fill="{accent}" fill-opacity="0.11" stroke="{accent}" stroke-opacity="0.38"/>
  <text x="509" y="30" text-anchor="middle" fill="{accent}" font-size="10" font-weight="700" class="mono">{esc(badge)}</text>

  <!-- Title & Concise Non-Slop Technical Description -->
  <text x="24" y="76" fill="#F8FAFC" font-size="26" font-weight="800" letter-spacing="-0.6" class="sans">{esc(title)}</text>
  <text x="24" y="103" fill="#94A3B8" font-size="12.2" class="sans">{esc(summary_1)}</text>
  <text x="24" y="122" fill="#94A3B8" font-size="12.2" class="sans">{esc(summary_2)}</text>

  <!-- Precision Hardware Spec Rows -->
  {"".join(spec_rows)}

  <!-- Right 3D Isometric Spatial Viewport -->
  <path d="{well}" fill="#05080E" fill-opacity="0.88" stroke="#1E293B" stroke-width="1.1"/>
  {diagram_svg}

  <!-- Bottom Divider & Stack Pills -->
  <line x1="24" y1="258" x2="566" y2="258" stroke="#1E293B" stroke-width="1"/>
  {"".join(tag_pills)}
  <text x="566" y="286" text-anchor="end" fill="{accent}" font-size="11" font-weight="700" class="mono">OPEN REPO ↗</text>
</svg>
"""


def build_project_diagrams() -> dict[str, str]:
    # 1. Zeravynex: 3D Exploded Isometric PE32+ Binary Inspection Stack + Vertical Laser Scan
    ox, oy = 444.0, 193.0
    slabs = []
    layers = [
        (0, "#1E293B", "#0F172A", "#090D16", "#38BDF8", "PE32+"),
        (29, "#1E3A5F", "#12263F", "#0C192C", "#38BDF8", "ENTROPY"),
        (58, "#064E3B", "#053B2D", "#03261D", "#00F5A0", "YARA"),
        (87, "#10B981", "#059669", "#047857", "#00F5A0", "SHAP XAI"),
    ]
    for z0, ct, cl, cr, st, lbl in layers:
        slabs.append(iso_box(0, 0, z0, 44, 44, 8, ox, oy, 1.05, 0.52, ct, cl, cr, st, 0.68, 0.88))
        lp = iso_point(46, 0, z0 + 6, ox, oy, 1.05, 0.52)
        slabs.append(f'<line x1="{lp[0]:.1f}" y1="{lp[1]:.1f}" x2="510" y2="{lp[1]:.1f}" stroke="{st}" stroke-opacity="0.45" stroke-width="0.9"/>')
        slabs.append(f'<text x="514" y="{lp[1]+3:.1f}" fill="{st}" font-size="7.8" font-weight="700" class="mono">{lbl}</text>')
    # Vertical data spine through center of all 4 isometric slabs
    p_bot = iso_point(22, 22, 0, ox, oy, 1.05, 0.52)
    p_top = iso_point(22, 22, 110, ox, oy, 1.05, 0.52)
    slabs.append(f'<line x1="{p_bot[0]:.1f}" y1="{p_bot[1]:.1f}" x2="{p_top[0]:.1f}" y2="{p_top[1]:.1f}" stroke="#00F5A0" stroke-width="1.5" class="bus-flow"/>')
    slabs.append(f'<line x1="380" y1="88" x2="558" y2="88" stroke="#00F5A0" stroke-opacity="0.55" stroke-width="1.3" class="scan-bar"/>')
    slabs.append('<text x="380" y="70" fill="#64748B" font-size="8.5" class="mono">3D PE DISASSEMBLY</text>')
    slabs.append('<text x="380" y="238" fill="#00F5A0" font-size="8.5" font-weight="700" class="mono">CODEQL · FASTAPI</text>')
    d_zera = "\n".join(slabs)

    # 2. HaircutAI Studio: 3D Projected Cranial Pose Wireframe + Volumetric Groom Crown + 4x4 Frustum
    cx, cy = 470.0, 156.0
    h_lines = ['<text x="380" y="70" fill="#64748B" font-size="8.5" class="mono">478-PT POSE MESH</text>']
    pitch, yaw = math.radians(16), math.radians(-22)

    def hp(x: float, y: float, z: float) -> tuple[float, float]:
        x1 = x * math.cos(yaw) + z * math.sin(yaw)
        z1 = -x * math.sin(yaw) + z * math.cos(yaw)
        y2 = y * math.cos(pitch) - z1 * math.sin(pitch)
        z2 = y * math.sin(pitch) + z1 * math.cos(pitch)
        s = 220.0 / (220.0 + z2)
        return cx + x1 * s, cy + y2 * s

    # Ellipsoid cranial wireframe
    for v_deg in (-55, -30, -5, 20, 45):
        vr = math.radians(v_deg)
        pts = []
        for u_deg in range(0, 365, 12):
            ur = math.radians(u_deg)
            X = 42 * math.cos(vr) * math.cos(ur)
            Y = 54 * math.sin(vr)
            Z = 46 * math.cos(vr) * math.sin(ur)
            px, py = hp(X, Y, Z)
            pts.append(f"{px:.1f},{py:.1f}")
        h_lines.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#38BDF8" stroke-opacity="0.32" stroke-width="0.95"/>')

    for u_deg in range(0, 180, 36):
        ur = math.radians(u_deg)
        pts = []
        for v_deg in range(-75, 80, 10):
            vr = math.radians(v_deg)
            X = 42 * math.cos(vr) * math.cos(ur)
            Y = 54 * math.sin(vr)
            Z = 46 * math.cos(vr) * math.sin(ur)
            px, py = hp(X, Y, Z)
            pts.append(f"{px:.1f},{py:.1f}")
        h_lines.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="#38BDF8" stroke-opacity="0.26" stroke-width="0.9"/>')

    # Volumetric hair card arcs over upper hemisphere (y < 0)
    for strand in range(-4, 5):
        u0 = math.radians(strand * 22 - 90)
        s_pts = []
        for t in range(0, 15):
            ang = -math.pi / 2 + t * 0.115
            rad_boost = 1.14 + 0.06 * math.sin(t * 0.5)
            X = 45 * rad_boost * math.cos(ang) * math.cos(u0)
            Y = 56 * rad_boost * math.sin(ang)
            Z = 49 * rad_boost * math.cos(ang) * math.sin(u0)
            px, py = hp(X, Y, Z)
            s_pts.append(f"{px:.1f},{py:.1f}")
        h_lines.append(f'<polyline points="{" ".join(s_pts)}" fill="none" stroke="#00F5A0" stroke-opacity="0.72" stroke-width="1.35"/>')

    # 3D Pose Bounding Box corners / axes
    o0 = hp(0, 0, 0)
    px_a = hp(64, 0, 0)
    py_a = hp(0, -68, 0)
    pz_a = hp(0, 0, -68)
    h_lines.append(f'<line x1="{o0[0]:.1f}" y1="{o0[1]:.1f}" x2="{px_a[0]:.1f}" y2="{px_a[1]:.1f}" stroke="#FF7A3D" stroke-width="1.2"/>')
    h_lines.append(f'<line x1="{o0[0]:.1f}" y1="{o0[1]:.1f}" x2="{py_a[0]:.1f}" y2="{py_a[1]:.1f}" stroke="#00F5A0" stroke-width="1.2"/>')
    h_lines.append(f'<line x1="{o0[0]:.1f}" y1="{o0[1]:.1f}" x2="{pz_a[0]:.1f}" y2="{pz_a[1]:.1f}" stroke="#38BDF8" stroke-width="1.2"/>')
    h_lines.append('<text x="380" y="238" fill="#38BDF8" font-size="8.5" font-weight="700" class="mono">ONE-EURO · 60 FPS</text>')
    d_hair = "\n".join(h_lines)

    # 3. AksharSetu: 3D Isometric Distributed Node Topology (Client R3F, WASM Scanner, Redis/L1, Postgres)
    ox3, oy3 = 468.0, 148.0
    ak = ['<text x="380" y="70" fill="#64748B" font-size="8.5" class="mono">3D NODE TOPOLOGY</text>']
    # Base platform grid
    ak.append(iso_box(-44, -44, -8, 94, 94, 4, ox3, oy3 + 30, 0.90, 0.47, "#0D1524", "#080D17", "#060A12", "#1E293B", 0.9))
    # 4 3D Isometric Service Cubes on the platform (back-to-front painter order)
    nodes = [
        (-36, -36, 26, 26, 26, "#38BDF8", "#0284C7", "#0369A1", "R3F", -18, -14),
        (14, -36, 26, 26, 20, "#00F5A0", "#059669", "#047857", "WASM", 26, -12),
        (-36, 14, 26, 26, 22, "#F59E0B", "#D97706", "#B45309", "REDIS", -28, -8),
        (14, 14, 26, 26, 32, "#FF7A3D", "#EA580C", "#C2410C", "PGSQL", 38, 18),
    ]
    c_r3f = iso_point(-23, -23, 4, ox3, oy3 + 30, 0.90, 0.47)
    c_wasm = iso_point(27, -23, 4, ox3, oy3 + 30, 0.90, 0.47)
    c_red = iso_point(-23, 27, 4, ox3, oy3 + 30, 0.90, 0.47)
    c_pg = iso_point(27, 27, 4, ox3, oy3 + 30, 0.90, 0.47)

    for nx, ny, dx, dy, dz, ct, cl, cr, lbl, lx_off, ly_off in nodes:
        ak.append(iso_box(nx, ny, -4, dx, dy, dz, ox3, oy3 + 30, 0.90, 0.47, ct, cl, cr, "#FFFFFF", 0.25, 0.9))
        tp = iso_point(nx + dx / 2, ny + dy / 2, dz - 4, ox3, oy3 + 30, 0.90, 0.47)
        ak.append(f'<line x1="{tp[0]:.1f}" y1="{tp[1]:.1f}" x2="{tp[0]+lx_off:.1f}" y2="{tp[1]+ly_off:.1f}" stroke="{ct}" stroke-opacity="0.7" stroke-width="0.9"/>')
        ak.append(f'<text x="{tp[0]+lx_off:.1f}" y="{tp[1]+ly_off-3:.1f}" text-anchor="middle" fill="{ct}" font-size="8" font-weight="700" class="mono">{lbl}</text>')

    ak.append(f'<line x1="{c_r3f[0]:.1f}" y1="{c_r3f[1]:.1f}" x2="{c_red[0]:.1f}" y2="{c_red[1]:.1f}" stroke="#FF7A3D" stroke-width="1.4" class="bus-flow"/>')
    ak.append(f'<line x1="{c_r3f[0]:.1f}" y1="{c_r3f[1]:.1f}" x2="{c_wasm[0]:.1f}" y2="{c_wasm[1]:.1f}" stroke="#00F5A0" stroke-width="1.4" class="bus-flow"/>')
    ak.append(f'<line x1="{c_red[0]:.1f}" y1="{c_red[1]:.1f}" x2="{c_pg[0]:.1f}" y2="{c_pg[1]:.1f}" stroke="#38BDF8" stroke-width="1.4" class="bus-flow"/>')
    ak.append('<text x="380" y="238" fill="#FF7A3D" font-size="8.5" font-weight="700" class="mono">70K+ BOOKS · LIVE WS</text>')
    d_akshar = "\n".join(ak)

    # 4. SethiAluminium: 3D Isometric Architectural Extrusion Frame & Facade Mullion Grid
    ox4, oy4 = 470.0, 184.0
    sa = ['<text x="380" y="70" fill="#64748B" font-size="8.5" class="mono">R3F ARCHITECTURAL 3D</text>']
    # Base plinth
    sa.append(iso_box(-34, -34, 0, 68, 68, 5, ox4, oy4, 0.96, 0.48, "#1E293B", "#0F172A", "#090D16", "#475569", 0.6))
    # 4 Structural vertical 3D aluminium columns
    cols = [(-30, -30), (22, -30), (-30, 22), (22, 22)]
    for cx_i, cy_i in cols:
        sa.append(iso_box(cx_i, cy_i, 5, 8, 8, 64, ox4, oy4, 0.96, 0.48, "#C4B5FD", "#8B5CF6", "#6D28D9", "#DDD6FE", 0.45, 0.9))
    # Mid-level & roof structural beams + translucent curtain-wall glass pane
    sa.append(iso_box(-30, -30, 36, 60, 60, 4, ox4, oy4, 0.96, 0.48, "#38BDF8", "#0284C7", "#0369A1", "#BAE6FD", 0.45, 0.45))
    sa.append(iso_box(-32, -32, 69, 64, 64, 6, ox4, oy4, 0.96, 0.48, "#DDD6FE", "#A78BFA", "#7C3AED", "#F5F3FF", 0.55, 0.92))
    sa.append('<text x="380" y="238" fill="#C4B5FD" font-size="8.5" font-weight="700" class="mono">THREE 0.186 · LENIS</text>')
    d_sethi = "\n".join(sa)

    return {
        "zeravynex": d_zera,
        "haircutai": d_hair,
        "aksharsetu": d_akshar,
        "sethialuminium": d_sethi,
    }


# ---------------------------------------------------------------------------
# 4. 3D ISOMETRIC EXPLODED ARCHITECTURE STACK (assets/hud-stack-3d.svg — 1200x340)
# ---------------------------------------------------------------------------

def render_stack_3d() -> str:
    W, H = 1200, 358
    outer = chamfer_rect(2, 2, W - 4, H - 4, 18)

    # Left side (x=30..470): 4 Exploded 3D Isometric Hardware Planes stacked vertically
    ox, oy = 246.0, 294.0
    planes = [
        # z0, top, left, right, border, code, title, items
        (
            0, "#1E293B", "#0F172A", "#090D16", "#FF7A3D",
            "L1 // DATA & INFRA",
            "Storage, Caching & CI Pipelines",
            "PostgreSQL · Prisma 6 · Redis + L1 Cache · Supabase · Docker · GitHub Actions · CodeQL",
        ),
        (
            44, "#172554", "#1E3A8A", "#0F172A", "#38BDF8",
            "L2 // RUNTIME & TRANSPORT",
            "APIs, Binary Streams & Event Buses",
            "FastAPI · Node.js · WebSockets (/ws/live) · Pusher · REST · Discord.js 14 · Uvicorn",
        ),
        (
            88, "#064E3B", "#065F46", "#022C22", "#00F5A0",
            "L3 // VISION & THREAT XAI",
            "Neural Parsing & Static Binary Engines",
            "MediaPipe 478-pt · RTX BiSeNet · PE32+ Static Parser · YARA · SHAP (XAI) · OpenCV",
        ),
        (
            132, "#2E1065", "#4C1D95", "#1E1B4B", "#C4B5FD",
            "L4 // 3D GRAPHICS & CLIENT",
            "WebGL Shaders & Reactive Interfaces",
            "TypeScript 5 · Next.js 16 · React 19 · Three.js / R3F · GLSL · GSAP · Tailwind 4 · WASM",
        ),
    ]

    slab_svg = []
    # Vertical bus pillars passing through all 4 corners of the exploded stack
    for px_c, py_c in [(-64, -64), (64, -64), (-64, 64), (64, 64)]:
        b0 = iso_point(px_c, py_c, 0, ox, oy, 1.24, 0.56)
        b1 = iso_point(px_c, py_c, 148, ox, oy, 1.24, 0.56)
        slab_svg.append(f'<line x1="{b0[0]:.1f}" y1="{b0[1]:.1f}" x2="{b1[0]:.1f}" y2="{b1[1]:.1f}" stroke="#334155" stroke-opacity="0.55" stroke-width="1" stroke-dasharray="3 4"/>')

    right_rows = []
    for idx, (z0, ct, cl, cr, accent, code, title, items) in enumerate(planes):
        slab_svg.append(iso_box(-72, -72, z0, 144, 144, 10, ox, oy, 1.24, 0.56, ct, cl, cr, accent, 0.8, 0.86))
        # Internal circuit grid lines on top face of each isometric plane
        for g in (-36, 0, 36):
            a0 = iso_point(g, -72, z0 + 10, ox, oy, 1.24, 0.56)
            a1 = iso_point(g, 72, z0 + 10, ox, oy, 1.24, 0.56)
            slab_svg.append(f'<line x1="{a0[0]:.1f}" y1="{a0[1]:.1f}" x2="{a1[0]:.1f}" y2="{a1[1]:.1f}" stroke="{accent}" stroke-opacity="0.22" stroke-width="0.8"/>')
            b0 = iso_point(-72, g, z0 + 10, ox, oy, 1.24, 0.56)
            b1 = iso_point(72, g, z0 + 10, ox, oy, 1.24, 0.56)
            slab_svg.append(f'<line x1="{b0[0]:.1f}" y1="{b0[1]:.1f}" x2="{b1[0]:.1f}" y2="{b1[1]:.1f}" stroke="{accent}" stroke-opacity="0.22" stroke-width="0.8"/>')

        # Right edge callout connector from 3D slab to right-hand avionics bay (ordered top=L4 down to bottom=L1)
        rev_idx = 3 - idx
        ry = 66 + rev_idx * 68
        anchor_3d = iso_point(72, 10, z0 + 5, ox, oy, 1.24, 0.56)
        mid_x = 448 + idx * 6
        slab_svg.append(
            f'<polyline points="{anchor_3d[0]:.1f},{anchor_3d[1]:.1f} {mid_x},{ry+27} 488,{ry+27}" '
            f'fill="none" stroke="{accent}" stroke-opacity="0.65" stroke-width="1.2"/>'
            f'<circle cx="{anchor_3d[0]:.1f}" cy="{anchor_3d[1]:.1f}" r="3" fill="{accent}"/>'
        )

        right_rows.append(f"""
        <g transform="translate(488, {ry})">
          <rect x="0" y="0" width="680" height="55" rx="9" fill="#090E18" stroke="#1E293B" stroke-width="1.1"/>
          <rect x="0" y="0" width="4" height="55" rx="2" fill="{accent}"/>
          <text x="18" y="21" fill="{accent}" font-size="10" font-weight="700" letter-spacing="1.2" class="mono">{esc(code)}</text>
          <text x="234" y="21" fill="#F8FAFC" font-size="12" font-weight="700" class="sans">{esc(title)}</text>
          <text x="18" y="41" fill="#94A3B8" font-size="11" class="mono">{esc(items)}</text>
        </g>
        """)

    # Central vertical data bus beam through core (0,0)
    c_bot = iso_point(0, 0, 0, ox, oy, 1.24, 0.56)
    c_top = iso_point(0, 0, 156, ox, oy, 1.24, 0.56)
    slab_svg.append(f'<line x1="{c_bot[0]:.1f}" y1="{c_bot[1]:.1f}" x2="{c_top[0]:.1f}" y2="{c_top[1]:.1f}" stroke="#00F5A0" stroke-width="2" class="bus-flow"/>')

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="stBg" x1="0" y1="0" x2="{W}" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#05080E"/>
      <stop offset="50%" stop-color="#0A101B"/>
      <stop offset="100%" stop-color="#060910"/>
    </linearGradient>
    <radialGradient id="stGlow" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(246 175) scale(210 155)">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#38BDF8" stop-opacity="0"/>
    </radialGradient>
    <style>{COMMON_STYLES}</style>
  </defs>

  <path d="{outer}" fill="url(#stBg)" stroke="#1E293B" stroke-width="1.4"/>
  <path d="{outer}" fill="url(#stGlow)"/>
  <path d="M 28 2 L 320 2" stroke="#38BDF8" stroke-width="2.2"/>

  <text x="28" y="30" fill="#38BDF8" font-size="10.5" font-weight="700" letter-spacing="1.6" class="mono">SYSTEM ARCHITECTURE // EXPLODED 3D RUNTIME STACK</text>
  <text x="1168" y="30" text-anchor="end" fill="#64748B" font-size="10" class="mono">LAYERS L1–L4 · FULL-STACK + 3D + XAI</text>

  {"".join(slab_svg)}
  {"".join(right_rows)}
</svg>
"""


# ---------------------------------------------------------------------------
# 5. 53-WEEK 3D ISOMETRIC CONTRIBUTION TERRAIN & WAVEFORM (assets/hud-telemetry-3d.svg)
# ---------------------------------------------------------------------------

def render_telemetry_3d(data: dict) -> str:
    W, H = 1200, 410
    outer = chamfer_rect(2, 2, W - 4, H - 4, 18)

    weeks = data["weeks"][-52:]  # 52 weeks x 7 days
    # Asymmetric isometric projection for 52x7 matrix so it spans nicely across left/center bay (x=55..800, y=95..375)
    # week index w in [0..51] goes down-right; day index d in [0..6] goes down-left
    ox, oy = 152.0, 134.0
    wx_step, wy_step = 11.4, 3.15   # per week step
    dx_step, dy_step = -11.0, 6.2   # per weekday step

    def grid_pt(w: float, d: float, z: float) -> tuple[float, float]:
        px = ox + w * wx_step + d * dx_step
        py = oy + w * wy_step + d * dy_step - z
        return px, py

    # Base isometric dark slate deck under the 52x7 terrain
    b0 = grid_pt(-0.6, -0.6, 0)
    b1 = grid_pt(52.4, -0.6, 0)
    b2 = grid_pt(52.4, 7.4, 0)
    b3 = grid_pt(-0.6, 7.4, 0)
    b2_low = (b2[0], b2[1] + 8)
    b3_low = (b3[0], b3[1] + 8)
    b1_low = (b1[0], b1[1] + 8)

    terrain_elems = [
        f'<polygon points="{b0[0]:.1f},{b0[1]:.1f} {b1[0]:.1f},{b1[1]:.1f} {b2[0]:.1f},{b2[1]:.1f} {b3[0]:.1f},{b3[1]:.1f}" fill="#090F1A" stroke="#1E293B" stroke-width="1.1"/>',
        f'<polygon points="{b3[0]:.1f},{b3[1]:.1f} {b2[0]:.1f},{b2[1]:.1f} {b2_low[0]:.1f},{b2_low[1]:.1f} {b3_low[0]:.1f},{b3_low[1]:.1f}" fill="#05080F" stroke="#1E293B" stroke-width="0.8"/>',
        f'<polygon points="{b1[0]:.1f},{b1[1]:.1f} {b2[0]:.1f},{b2[1]:.1f} {b2_low[0]:.1f},{b2_low[1]:.1f} {b1_low[0]:.1f},{b1_low[1]:.1f}" fill="#070C15" stroke="#1E293B" stroke-width="0.8"/>',
    ]

    # Color tiers by contribution count (top, left-shadow, right-lit)
    def prism_colors(c: int) -> tuple[str, str, str]:
        if c <= 0:
            return ("#111927", "#0B101A", "#0D1320")
        if c <= 2:
            return ("#0D9488", "#0F766E", "#115E59")
        if c <= 6:
            return ("#10B981", "#059669", "#047857")
        if c <= 15:
            return ("#00F5A0", "#10B981", "#059669")
        if c <= 30:
            return ("#38BDF8", "#0284C7", "#0369A1")
        return ("#FF7A3D", "#EA580C", "#C2410C")  # Peak overdrive spires!

    # Painter's algorithm: iterate w from 0..51, d from 0..6 (since wy_step > 0 and dy_step > 0, w+d increases frontward!)
    cw, cd = 0.74, 0.72
    peak_top_xy: tuple[float, float] | None = None
    peak_val_seen = 0
    for wi, wk in enumerate(weeks):
        for di, day in enumerate(wk["contributionDays"]):
            cnt = day["contributionCount"]
            # Log-scaled 3D extrusion height so 1 commit is visible (5px) and 72 commits towers at ~68px
            h = 2.0 if cnt == 0 else min(72.0, 5.5 + math.log2(cnt + 1) * 10.5)
            ct, cl, cr = prism_colors(cnt)

            p000 = grid_pt(wi, di, 0)
            p100 = grid_pt(wi + cw, di, 0)
            p010 = grid_pt(wi, di + cd, 0)
            p110 = grid_pt(wi + cw, di + cd, 0)

            p001 = grid_pt(wi, di, h)
            p101 = grid_pt(wi + cw, di, h)
            p011 = grid_pt(wi, di + cd, h)
            p111 = grid_pt(wi + cw, di + cd, h)

            if cnt > peak_val_seen:
                peak_val_seen = cnt
                peak_top_xy = ((p001[0] + p111[0]) / 2.0, (p001[1] + p111[1]) / 2.0)

            if cnt > 0:
                # Front-left face (d = di+cd)
                terrain_elems.append(
                    f'<polygon points="{p010[0]:.1f},{p010[1]:.1f} {p110[0]:.1f},{p110[1]:.1f} {p111[0]:.1f},{p111[1]:.1f} {p011[0]:.1f},{p011[1]:.1f}" fill="{cl}"/>'
                )
                # Front-right face (w = wi+cw)
                terrain_elems.append(
                    f'<polygon points="{p100[0]:.1f},{p100[1]:.1f} {p110[0]:.1f},{p110[1]:.1f} {p111[0]:.1f},{p111[1]:.1f} {p101[0]:.1f},{p101[1]:.1f}" fill="{cr}"/>'
                )
            # Top face
            terrain_elems.append(
                f'<polygon points="{p001[0]:.1f},{p001[1]:.1f} {p101[0]:.1f},{p101[1]:.1f} {p111[0]:.1f},{p111[1]:.1f} {p011[0]:.1f},{p011[1]:.1f}" fill="{ct}"/>'
            )

    if peak_top_xy and peak_val_seen > 0:
        px_p, py_p = peak_top_xy
        terrain_elems.append(
            f'<line x1="{px_p:.1f}" y1="{py_p-2:.1f}" x2="{px_p:.1f}" y2="{py_p-24:.1f}" stroke="#FF7A3D" stroke-width="1.3"/>'
            f'<circle cx="{px_p:.1f}" cy="{py_p-24:.1f}" r="2.6" fill="#FF7A3D"/>'
            f'<rect x="{px_p-44:.1f}" y="{py_p-45:.1f}" width="88" height="17" rx="4" fill="#090E17" stroke="#FF7A3D" stroke-opacity="0.65"/>'
            f'<text x="{px_p:.1f}" y="{py_p-33:.1f}" text-anchor="middle" fill="#FF7A3D" font-size="8.5" font-weight="700" class="mono">PEAK {peak_val_seen}/DAY</text>'
        )

    # Month markers along back-right / front-left edge of isometric deck
    seen_months = set()
    for wi, wk in enumerate(weeks):
        if not wk["contributionDays"]:
            continue
        m_str = wk["contributionDays"][0]["date"][:7]
        if m_str not in seen_months and wi % 4 == 0:
            seen_months.add(m_str)
            mp = grid_pt(wi, 7.9, 0)
            m_lbl = datetime.strptime(m_str, "%Y-%m").strftime("%b").upper()
            terrain_elems.append(
                f'<text x="{mp[0]:.1f}" y="{mp[1]+10:.1f}" text-anchor="middle" fill="#64748B" font-size="8.5" font-weight="700" class="mono">{m_lbl}</text>'
            )

    # Right Bay (x=786..1172): 12-Month Output Waveform & Altitude Telemetry Card
    m_series = data["monthly_series"]
    max_m = max((v for _, v in m_series), default=1) or 1
    chart_x, chart_y, chart_w, chart_h = 812.0, 106.0, 332.0, 134.0

    wave_pts = []
    bars_svg = []
    step_x = chart_w / max(1, len(m_series) - 1)
    for idx, (ym, val) in enumerate(m_series):
        px = chart_x + idx * step_x
        norm = val / max_m
        py = chart_y + chart_h - norm * (chart_h - 18)
        wave_pts.append((px, py, ym, val))

    poly_line = " ".join(f"{x:.1f},{y:.1f}" for x, y, _, _ in wave_pts)
    area_pts = f"{chart_x:.1f},{chart_y+chart_h:.1f} " + poly_line + f" {wave_pts[-1][0]:.1f},{chart_y+chart_h:.1f}"

    for frac in (0.25, 0.5, 0.75):
        gy = chart_y + chart_h * frac
        bars_svg.append(f'<line x1="{chart_x}" y1="{gy:.1f}" x2="{chart_x+chart_w}" y2="{gy:.1f}" stroke="#1E293B" stroke-opacity="0.45" stroke-width="0.8" stroke-dasharray="2 4"/>')

    for idx, (px, py, ym, val) in enumerate(wave_pts):
        m_short = ym[5:]
        bars_svg.append(f'<line x1="{px:.1f}" y1="{chart_y}" x2="{px:.1f}" y2="{chart_y+chart_h}" stroke="#1E293B" stroke-opacity="0.55" stroke-width="0.8"/>')
        if idx % 2 == 0 or idx == len(wave_pts) - 1:
            bars_svg.append(f'<text x="{px:.1f}" y="{chart_y+chart_h+15}" text-anchor="middle" fill="#64748B" font-size="8.5" class="mono">{m_short}</text>')
        if val > 0:
            dot_c = "#FF7A3D" if val == max_m else "#00F5A0"
            bars_svg.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{chart_y+chart_h:.1f}" stroke="{dot_c}" stroke-opacity="0.32" stroke-width="2.2"/>')
            bars_svg.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.2" fill="{dot_c}"/>')

    right_bay = chamfer_rect(790, 56, 380, 326, 14)

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="telBg" x1="0" y1="0" x2="{W}" y2="{H}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#05070C"/>
      <stop offset="55%" stop-color="#0A101C"/>
      <stop offset="100%" stop-color="#05080E"/>
    </linearGradient>
    <linearGradient id="waveFill" x1="0" y1="{chart_y}" x2="0" y2="{chart_y+chart_h}" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#00F5A0" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="#38BDF8" stop-opacity="0.02"/>
    </linearGradient>
    <style>{COMMON_STYLES}</style>
  </defs>

  <path d="{outer}" fill="url(#telBg)" stroke="#1E293B" stroke-width="1.4"/>
  <path d="M 28 2 L 356 2" stroke="#00F5A0" stroke-width="2.2"/>

  <text x="28" y="30" fill="#00F5A0" font-size="10.5" font-weight="700" letter-spacing="1.6" class="mono">SPATIAL TELEMETRY // 52-WEEK 3D ISOMETRIC CONTRIBUTION TERRAIN</text>
  <text x="760" y="30" text-anchor="end" fill="#64748B" font-size="10" class="mono">LIVE GRAPHQL MATRIX · {data['total_contribs']} OPS</text>

  <!-- 3D Isometric Contribution City -->
  <g>
    {"".join(terrain_elems)}
  </g>

  <!-- Elevation Legend -->
  <g transform="translate(34, 366)" class="mono" font-size="9.5" fill="#64748B">
    <text x="0" y="11" font-weight="700">ELEVATION:</text>
    <rect x="74" y="2" width="11" height="11" rx="2" fill="#111927" stroke="#1E293B"/>
    <text x="90" y="11">0</text>
    <rect x="108" y="2" width="11" height="11" rx="2" fill="#0D9488"/>
    <text x="124" y="11">1–2</text>
    <rect x="154" y="2" width="11" height="11" rx="2" fill="#10B981"/>
    <text x="170" y="11">3–6</text>
    <rect x="200" y="2" width="11" height="11" rx="2" fill="#00F5A0"/>
    <text x="216" y="11">7–15</text>
    <rect x="252" y="2" width="11" height="11" rx="2" fill="#38BDF8"/>
    <text x="268" y="11">16–30</text>
    <rect x="310" y="2" width="11" height="11" rx="2" fill="#FF7A3D"/>
    <text x="326" y="11">31+ (PEAK {data['peak_count']})</text>
  </g>

  <!-- Right Bay: 12-Month Velocity Waveform + Breakdown -->
  <path d="{right_bay}" fill="#080D16" fill-opacity="0.92" stroke="#1E293B" stroke-width="1.2"/>
  <text x="812" y="82" fill="#38BDF8" font-size="10" font-weight="700" letter-spacing="1.3" class="mono">12-MONTH OUTPUT VELOCITY</text>
  <text x="1144" y="82" text-anchor="end" fill="#00F5A0" font-size="10" font-weight="700" class="mono">MAX {max_m}/MO</text>

  <rect x="{chart_x}" y="{chart_y}" width="{chart_w}" height="{chart_h}" fill="#050911" stroke="#1E293B" stroke-width="0.9"/>
  {"".join(bars_svg)}
  <polygon points="{area_pts}" fill="url(#waveFill)"/>
  <polyline points="{poly_line}" fill="none" stroke="#00F5A0" stroke-width="2" stroke-linejoin="round"/>

  <!-- Precision Breakdown Counters -->
  <g transform="translate(812, 274)" class="mono">
    <rect x="0" y="0" width="160" height="42" rx="6" fill="#0B111D" stroke="#1E293B"/>
    <text x="12" y="17" fill="#64748B" font-size="8.5" font-weight="700">PUBLIC COMMITS</text>
    <text x="148" y="31" text-anchor="end" fill="#F8FAFC" font-size="15" font-weight="800">{data['commits']}</text>

    <rect x="172" y="0" width="160" height="42" rx="6" fill="#0B111D" stroke="#1E293B"/>
    <text x="184" y="17" fill="#64748B" font-size="8.5" font-weight="700">PULL REQUESTS</text>
    <text x="320" y="31" text-anchor="end" fill="#38BDF8" font-size="15" font-weight="800">{data['prs']}</text>

    <rect x="0" y="50" width="160" height="42" rx="6" fill="#0B111D" stroke="#1E293B"/>
    <text x="12" y="67" fill="#64748B" font-size="8.5" font-weight="700">PRIVATE / RESTRICTED</text>
    <text x="148" y="81" text-anchor="end" fill="#00F5A0" font-size="15" font-weight="800">{data['restricted']}</text>

    <rect x="172" y="50" width="160" height="42" rx="6" fill="#0B111D" stroke="#1E293B"/>
    <text x="184" y="67" fill="#64748B" font-size="8.5" font-weight="700">STARS / FORKS</text>
    <text x="320" y="81" text-anchor="end" fill="#FF7A3D" font-size="15" font-weight="800">{data['stars']} / {data['forks']}</text>
  </g>
</svg>
"""


# ---------------------------------------------------------------------------
# 6. BOTTOM CHASSIS STATUS RAIL (assets/hud-footer.svg — 1200x68)
# ---------------------------------------------------------------------------

def render_footer(data: dict) -> str:
    W, H = 1200, 68
    outer = chamfer_rect(2, 2, W - 4, H - 4, 14)
    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="fBg" x1="0" y1="0" x2="{W}" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#05080D"/>
      <stop offset="50%" stop-color="#0A101B"/>
      <stop offset="100%" stop-color="#05080D"/>
    </linearGradient>
    <style>{COMMON_STYLES}</style>
  </defs>
  <path d="{outer}" fill="url(#fBg)" stroke="#1E293B" stroke-width="1.3"/>
  <circle cx="30" cy="34" r="3.5" fill="#00F5A0" class="led"/>
  <text x="44" y="38" fill="#94A3B8" font-size="11" font-weight="600" letter-spacing="0.8" class="mono">
    <tspan fill="#F8FAFC" font-weight="700">TANISHQ SETHI (inTR4NCE)</tspan>
    <tspan fill="#475569"> // </tspan>
    <tspan fill="#94A3B8">GURUGRAM, IN</tspan>
    <tspan fill="#475569"> // </tspan>
    <tspan fill="#38BDF8">TS · PYTHON · THREE.JS · YARA</tspan>
  </text>
  <text x="1170" y="38" text-anchor="end" fill="#64748B" font-size="10" font-weight="600" letter-spacing="0.8" class="mono">AUTO-TELEMETRY · ZERO EXTERNAL WIDGETS</text>
</svg>
"""


def main() -> None:
    data = fetch_github_telemetry()
    rs = data["repo_stars"]

    (ASSETS / "hud-cockpit.svg").write_text(render_cockpit(data), encoding="utf-8")

    # 4 Tactile Hardware Dock Buttons
    (ASSETS / "btn-linkedin.svg").write_text(
        render_dock_button(
            "li", "LINKEDIN", "tanishq-sethi", "#38BDF8",
            '<text x="30" y="32" text-anchor="middle" fill="#38BDF8" font-size="14" font-weight="800" class="sans">in</text>',
        ),
        encoding="utf-8",
    )
    (ASSETS / "btn-email.svg").write_text(
        render_dock_button(
            "em", "DIRECT MAIL", "tanishqsethi760@gmail.com", "#00F5A0",
            '<path d="M22 22H38V33H22V22ZM22 23L30 28.5L38 23" stroke="#00F5A0" stroke-width="1.6" stroke-linejoin="round"/>',
        ),
        encoding="utf-8",
    )
    (ASSETS / "btn-repos.svg").write_text(
        render_dock_button(
            "rp", "REPOSITORIES", f"{data['pub_repo_count']} Public · {data['stars']} Stars", "#FF7A3D",
            '<path d="M24 21H36V34H24V21ZM27 25H33M27 29H31" stroke="#FF7A3D" stroke-width="1.6" stroke-linecap="round"/>',
        ),
        encoding="utf-8",
    )
    (ASSETS / "btn-security.svg").write_text(
        render_dock_button(
            "zr", "ZERAVYNEX XAI", f"Flagship · ★ {rs.get('Zeravynex', (20, 12))[0]}", "#C4B5FD",
            '<path d="M30 20L23 23V28C23 31.8 26 34.8 30 36C34 34.8 37 31.8 37 28V23L30 20Z" stroke="#C4B5FD" stroke-width="1.6" stroke-linejoin="round"/>',
        ),
        encoding="utf-8",
    )

    diagrams = build_project_diagrams()

    z_s, z_f = rs.get("Zeravynex", (20, 12))
    (ASSETS / "mod-zeravynex.svg").write_text(
        render_module_card(
            slot="MOD-01",
            title="Zeravynex",
            category="STATIC MALWARE XAI",
            badge=f"★ {z_s} · ⑂ {z_f}",
            accent="#00F5A0",
            summary_1="Windows PE (.exe/.dll) static malware analyzer combining",
            summary_2="deterministic heuristics, YARA rules, and SHAP attribution.",
            specs=[
                ("PARSER", "PE32+ headers, imports & section entropy"),
                ("TRIAGE", "YARA rule engine + ML classification"),
                ("EXPLAIN", "SHAP feature attribution in React UI"),
            ],
            tags=["TypeScript", "Python", "FastAPI", "YARA", "SHAP"],
            diagram_svg=diagrams["zeravynex"],
        ),
        encoding="utf-8",
    )

    (ASSETS / "mod-haircutai.svg").write_text(
        render_module_card(
            slot="MOD-02",
            title="haircutai-studio",
            category="REAL-TIME 3D VISION",
            badge="60 FPS · 3D",
            accent="#38BDF8",
            summary_1="Zero-lag HD live haircut engine with 360° volumetric hair",
            summary_2="cards, Marschner/Kajiya-Kay shaders, and 3D head-pose lock.",
            specs=[
                ("TRACKING", "MediaPipe 478-pt 3D mesh + One-Euro filter"),
                ("SHADING", "Three.js hair cards + RTX BiSeNet 19-class"),
                ("STREAM", "Decoupled <16ms loop + FastAPI /ws/live"),
            ],
            tags=["Three.js", "Python", "FastAPI", "MediaPipe", "WebGL"],
            diagram_svg=diagrams["haircutai"],
        ),
        encoding="utf-8",
    )

    a_s, a_f = rs.get("AksharSetu", (4, 1))
    (ASSETS / "mod-aksharsetu.svg").write_text(
        render_module_card(
            slot="MOD-03",
            title="AksharSetu",
            category="DISTRIBUTED WEB & 3D",
            badge=f"★ {a_s} · ⑂ {a_f}",
            accent="#FF7A3D",
            summary_1="Book resale, 1-for-1 swaps, NGO donations, and a 70,000+",
            summary_2="public-domain reader built on Next.js 16 and R3F.",
            specs=[
                ("DATA", "Prisma + Postgres pooling + Redis/L1 SSR"),
                ("SCANNER", "ZXing-C++ WASM ISBN camera barcode scan"),
                ("REALTIME", "Pusher live chat, offers & shipment state"),
            ],
            tags=["Next.js 16", "React 19", "R3F", "Prisma", "Postgres"],
            diagram_svg=diagrams["aksharsetu"],
        ),
        encoding="utf-8",
    )

    (ASSETS / "mod-sethialuminium.svg").write_text(
        render_module_card(
            slot="MOD-04",
            title="SethiAluminium",
            category="WEBGL PRODUCT SYSTEM",
            badge="R3F · NEXT 16",
            accent="#C4B5FD",
            summary_1="3D-forward architectural fabrication showcase engineered",
            summary_2="with React Three Fiber, postprocessing, and strict budgets.",
            specs=[
                ("RENDER", "Three.js 0.186 + R3F 9 + Drei + PostFX"),
                ("MOTION", "GSAP timelines + Lenis + Framer Motion"),
                ("ADAPTIVE", "Desktop WebGL scenes with mobile fallbacks"),
            ],
            tags=["Next.js 16", "Three.js", "R3F", "GSAP", "Tailwind 4"],
            diagram_svg=diagrams["sethialuminium"],
        ),
        encoding="utf-8",
    )

    (ASSETS / "hud-stack-3d.svg").write_text(render_stack_3d(), encoding="utf-8")
    (ASSETS / "hud-telemetry-3d.svg").write_text(render_telemetry_3d(data), encoding="utf-8")
    (ASSETS / "hud-footer.svg").write_text(render_footer(data), encoding="utf-8")

    print(f"Rendered 11 3D HUD SVG assets successfully ({data['total_contribs']} contribs, {data['stars']} stars).")


if __name__ == "__main__":
    main()
