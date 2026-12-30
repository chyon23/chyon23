"""Builds the profile SVGs (dark neon theme).

  python assets/make_assets.py            all assets (needs network: GitHub data)
  python assets/make_assets.py --live     only the live sky: banner, mascot, finding (used by the workflow)
  python assets/make_assets.py --selftest check the sky logic
"""
import json
import math
import random
import sys
import re
import shutil
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape as esc

OUT = Path(__file__).parent
USER = "chyon23"
T = dict(bg="#0B0D14", panel="#121624", panel2="#181D2E", ink="#ECEAF4", muted="#8D93A8", rule="#262C40",
         violet="#A78BFA", cyan="#67E8F9", pink="#F472B6", amber="#FBBF24")
SANS = "'Segoe UI', -apple-system, Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Consolas, 'Liberation Mono', monospace"
NO_MOTION = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"

# Stylised night of sleep: (minutes, stage). 0=Wake 1=REM 2=Light 3=Deep. Illustrative, not data.
NIGHT = [(12,0),(18,2),(34,3),(16,2),(10,1),(8,2),(30,3),(20,2),(18,1),(4,0),(26,2),(14,3),
         (22,2),(26,1),(30,2),(6,0),(24,2),(32,1),(22,2),(10,0)]


def text(x, y, s, size=14, font=SANS, color="ink", anchor="start", weight=400, cls=""):
    c = f' class="{cls}"' if cls else ""
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'fill="{T.get(color, color)}" text-anchor="{anchor}"{c}>{esc(s)}</text>')


def wrap(s, n):
    lines, cur = [], ""
    for word in s.split():
        if len(cur) + len(word) + 1 > n and cur:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return lines + [cur]


DEFS = (f'<defs><marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto">'
        f'<path d="M0,0 L8,4 L0,8 z" fill="{T["muted"]}"/></marker>'
        f'<linearGradient id="edge" x1="0" x2="1"><stop offset="0" stop-color="{T["violet"]}"/>'
        f'<stop offset="1" stop-color="{T["cyan"]}"/></linearGradient>'
        f'<filter id="glow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="3.5" result="b"/>'
        f'<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>')


def svg(w, h, label, body, style="", frame=True):
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{esc(label)}">\n{DEFS}\n' + (f"<style>{style}{NO_MOTION}</style>\n" if style else ""))
    if frame:
        head += (f'<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="14" fill="{T["bg"]}" stroke="{T["rule"]}"/>\n'
                 f'<rect x="24" y="0" width="{w-48}" height="2" fill="url(#edge)"/>\n')
    return head + "\n".join(body) + "\n</svg>"


def box(x, y, w, h, label, sub=None, hl=False):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{T["panel2"]}" '
           f'stroke="{T["violet"] if hl else T["rule"]}" stroke-width="{1.6 if hl else 1}"/>']
    cy = y + h / 2
    if sub:
        out.append(text(x + w / 2, cy - 4, label, 15, anchor="middle", weight=600))
        out.append(text(x + w / 2, cy + 15, sub, 11.5, MONO, "violet" if hl else "muted", "middle"))
    else:
        out.append(text(x + w / 2, cy + 5, label, 15, anchor="middle", weight=600))
    return "\n".join(out)


def arrow(x1, y1, x2, y2):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{T["muted"]}" stroke-width="1.2" marker-end="url(#arr)"/>'


# ---------------------------------------------------------------- banner art (follows the time of day in Dhaka)
DHAKA = timezone(timedelta(hours=6))  # no DST in Bangladesh
LAT, LON = 23.81, 90.41
SKIES = {  # sky top, middle, horizon; far hills, near hills
    "night": ["#06070D", "#1A1240", "#0B0D14", "#141033", "#0B0D14"],
    "dawn":  ["#2B3270", "#F29A86", "#FFD9A8", "#5A3A6E", "#1B1530"],
    "dusk":  ["#1F2A5C", "#E8603C", "#FFB070", "#4A2C5E", "#1B1530"],
    "day":   ["#1F66C9", "#6DB1F0", "#E3F1FA", "#5C8FB0", "#1F4438"],
}


def mix(a, b, f):
    f = min(max(f, 0), 1)
    ca, cb = (int(a[i:i + 2], 16) for i in (1, 3, 5)), (int(b[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * f):02X}" for x, y in zip(ca, cb))


def sun_times(d):
    """Approximate sunrise and sunset in Dhaka local hours (within ~15 min; ignores the equation of time)."""
    decl = math.radians(-23.44 * math.cos(2 * math.pi * (d.timetuple().tm_yday + 10) / 365))
    half = math.degrees(math.acos(-math.tan(math.radians(LAT)) * math.tan(decl))) / 15
    noon = 12 + (90 - LON) * 4 / 60  # Dhaka sits 0.4 deg east of the UTC+6 meridian
    return noon - half, noon + half


def sky_state(now):
    """Sun position on its arc (0..1, None at night), elevation (-1 night .. 0 horizon .. 1 high noon), phase name."""
    t = now.hour + now.minute / 60
    rise, sset = sun_times(now.date())
    noon = (rise + sset) / 2
    if rise <= t <= sset:
        p = (t - rise) / (sset - rise)
        elev = math.sin(math.pi * p)
    else:
        p = None
        gap = min((rise - t) % 24, (t - sset) % 24)  # hours to the nearest sunrise or sunset
        elev = -min(gap / 1.25, 1)
    if elev < -0.6:
        phase = "night"
    elif elev < 0.3:
        phase = "sunrise" if t < noon else "sunset"
    else:
        phase = "morning" if t < noon - 1.5 else "noon" if t < noon + 1.5 else "afternoon"
    return p, elev, phase, t < noon


def valley_photo(now):
    """The screenshot of the 3D river valley that matches the hour."""
    phase = sky_state(now)[2]
    return OUT / f"valley-{phase if phase in ('night', 'sunrise', 'sunset') else 'day'}.jpg"


def palette(elev, morning):
    gold = SKIES["dawn" if morning else "dusk"]
    if elev <= 0:
        return [mix(n, g, 1 + elev) for n, g in zip(SKIES["night"], gold)]
    return [mix(g, d, elev / 0.45) for g, d in zip(gold, SKIES["day"])]


# ---- moon phase
def moon_phase(now):
    """0 = new moon, 0.5 = full moon (mean synodic month from the 2000-01-06 18:14 UTC new moon)."""
    ref = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)
    return ((now - ref).total_seconds() / 86400 / 29.530588853) % 1


def moon_path(cx, cy, r, p):
    """Lit part of the moon as seen from the northern hemisphere: waxing lit on the right."""
    k = math.cos(2 * math.pi * p)
    waxing, crescent = p < 0.5, k > 0
    rx = abs(k) * r
    return (f"M{cx},{cy - r} A{r},{r} 0 0 {1 if waxing else 0} {cx},{cy + r} "
            f"A{rx:.2f},{r} 0 0 {int(waxing != crescent)} {cx},{cy - r} Z")


# ---- Bangla calendar (Bangladesh, revised 2019: first six months 31 days, Falgun 29 or 30)
BN_MONTHS = ["Boishakh", "Joishtho", "Asharh", "Srabon", "Bhadro", "Ashwin", "Kartik", "Ogrohayon", "Poush", "Magh",
             "Falgun", "Choitro"]
BN_SEASONS = ["summer", "monsoon", "autumn", "late autumn", "winter", "spring"]


def bangla_date(d):
    year = d.year if (d.month, d.day) >= (4, 14) else d.year - 1
    n = (d - date(year, 4, 14)).days
    leap = (year + 1) % 4 == 0 and ((year + 1) % 100 != 0 or (year + 1) % 400 == 0)  # Falgun falls in year+1
    lengths = [31] * 6 + [30] * 4 + [30 if leap else 29, 30]
    m = 0
    while n >= lengths[m]:
        n -= lengths[m]
        m += 1
    return n + 1, m, year - 593


def bangla_label(d):
    day, m, year = bangla_date(d)
    return f"{d.day} {d:%B %Y} · {BN_SEASONS[m // 2]}", m // 2  # English date, season by Bangla ritu


# ---- live Dhaka weather (Open-Meteo, no key)
def weather():
    try:
        w = fetch(f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}"
                  "&current=weather_code,cloud_cover,visibility&timezone=Asia%2FDhaka")["current"]
        return dict(code=int(w["weather_code"]), cover=float(w["cloud_cover"]), vis=float(w["visibility"]))
    except Exception as e:  # a weather outage must never block the sky
        print("weather unavailable:", e)
        return None


def weather_kind(wx):
    if not wx:
        return None
    c = wx["code"]
    if c >= 95:
        return "thunderstorm"
    if 61 <= c <= 67 or 80 <= c <= 82:
        return "rain"
    if 51 <= c <= 57:
        return "drizzle"
    if c in (45, 48):
        return "fog"
    if wx["vis"] < 3000:
        return "haze"
    return "overcast" if wx["cover"] >= 80 else "partly cloudy" if wx["cover"] >= 25 else "clear"


def stage_at(frac):
    total = sum(m for m, _ in NIGHT)
    acc = 0
    for m, s in NIGHT:
        acc += m
        if acc >= frac * total:
            return s
    return NIGHT[-1][1]


# ---- landscape kit shared by the banner, the city and the river. No blur filters: soft light is radial gradients,
# so the looping animations stay cheap, and horizontal lines keep their glow (a filter drops zero-height shapes).
WET = ("rain", "drizzle", "thunderstorm")
LABEL = "#D5DAE6"  # small print on the dark foreground of the live scenes


def ridge(seed, W, H, y, amp, waves=(1.3, 2.9, 6.1, 13.7)):
    """A natural ridgeline: summed waves, each finer and lower than the last, closed at the bottom edge."""
    r = random.Random(seed)
    ph = [r.uniform(0, 6.28) for _ in waves]
    pts = [f"{x},{y - amp * sum(math.sin(f * 6.28 * x / 1200 + a) / (k + 1) ** 1.25 for k, (f, a) in enumerate(zip(waves, ph))):.1f}"
           for x in range(0, W + 12, 12)]
    return f"M0,{H} L" + " L".join(pts) + f" L{W},{H} Z"


def treeline(seed, W, H, y, size):
    """A bank of foliage: overlapping crowns of uneven width and height."""
    r = random.Random(seed)
    x, dy, d = -10.0, 0.0, f"M-10,{H} L-10,{y}"
    while x < W + 10:
        w = size * r.uniform(.7, 1.9)
        nxt = r.uniform(-.55, .35) * size  # crowns meet at uneven heights, so they merge into one canopy
        d += f" q{w * r.uniform(.3, .7):.1f},{nxt - dy - size * r.uniform(.5, 1.5):.1f} {w:.1f},{nxt - dy:.1f}"
        x, dy = x + w, nxt
    return d + f" V{H} Z"


def palm(x, y, s, color, lean=1, seed=0):
    """Coconut palm: tapered leaning trunk; each frond is a rib plus a dashed stroke that reads as leaflets."""
    r = random.Random(seed)
    tx, ty = x + 26 * s * lean, y - 104 * s
    out = [f'<path d="M{x - 3.4 * s:.1f},{y} Q{x + 2 * s * lean - 2 * s:.1f},{y - 60 * s:.1f} {tx - 1.3 * s:.1f},{ty:.1f} '
           f'L{tx + 1.3 * s:.1f},{ty:.1f} Q{x + 6 * s * lean + 2 * s:.1f},{y - 58 * s:.1f} {x + 3.4 * s:.1f},{y} Z" fill="{color}"/>',
           f'<g fill="none" stroke="{color}" class="sway" style="transform-origin:{tx:.0f}px {ty:.0f}px;animation-delay:-{r.uniform(0, 5):.1f}s">']
    for a in (-172, -148, -120, -92, -62, -34, -8, 22, 160):
        a = math.radians(a + r.uniform(-7, 7))
        L = s * r.uniform(42, 54)
        ex, ey = L * math.cos(a), L * math.sin(a) + .5 * L  # tips droop
        d = f"M{tx:.1f},{ty:.1f} q{ex * .5:.1f},{L * math.sin(a) * .95 - 5 * s:.1f} {ex:.1f},{ey:.1f}"
        out.append(f'<path d="{d}" stroke-width="{1.5 * s:.1f}"/>'
                   f'<path d="{d}" stroke-width="{7.5 * s:.1f}" stroke-dasharray="{1.2 * s:.1f} {.8 * s:.1f}" stroke-opacity=".8"/>'
                   f'<path d="{d}" stroke-width="{12 * s:.1f}" stroke-dasharray="0 {L * .22:.1f}{f" {1.1 * s:.1f} {1.1 * s:.1f}" * 11} 999" stroke-opacity=".75"/>')
    return "".join(out) + "</g>"


def cloud(cx, cy, s, seed):
    """Flat-based cumulus: one outline of arcs, lit from above, with a smaller bright crown inside."""
    r = random.Random(seed)

    def outline(k, dy):
        n = 7
        xs = [-88 + 176 * i / n + (r.uniform(-7, 7) if 0 < i < n else 0) for i in range(n + 1)]
        ys = [0] + [-34 * math.sin(math.pi * i / n) ** .8 * r.uniform(.75, 1.2) for i in range(1, n)] + [0]
        d = f"M{cx + xs[0] * s * k:.1f},{cy + dy:.1f}"
        for i in range(1, n + 1):
            rad = math.hypot(xs[i] - xs[i - 1], ys[i] - ys[i - 1]) * s * k * .56
            d += f" A{rad:.1f},{rad:.1f} 0 0 1 {cx + xs[i] * s * k:.1f},{cy + dy + ys[i] * s * k:.1f}"
        return d + " Z"
    return f'<path d="{outline(1, 0)}" fill="url(#cl)"/><path d="{outline(.66, -9 * s)}" fill="url(#cl)" opacity=".8"/>'


def hut(x, y, s, wall, night):
    """Village hut with the curved do-chala roof of Bengal; its window is lit after dark."""
    win = mix("#2A2F45", "#FFD27A", night)
    return (f'<g transform="translate({x},{y}) scale({s})">'
            + (f'<circle cx="16" cy="-13" r="46" fill="url(#lamp)" opacity="{night:.2f}"/>' if night else "")
            + f'<rect x="-24" y="-26" width="56" height="26" fill="{mix(wall, "#000000", .25)}"/>'
            f'<path d="M-36,-20 Q-30,-44 4,-48 Q38,-44 44,-20 Q4,-32 -36,-20 Z" fill="{wall}"/>'
            f'<rect x="10" y="-19" width="11" height="9" fill="{win}"/><rect x="-10" y="-20" width="10" height="20" fill="#000" opacity=".35"/></g>')


def grass(seed, x0, x1, y, h, stem, plume):
    """Kash grass: a few clumps that sway together."""
    r = random.Random(seed)
    out = []
    for _ in range(int((x1 - x0) / 7)):
        x, k, l = r.uniform(x0, x1), h * r.uniform(.55, 1.15), r.uniform(2, 12)
        out.append(f'<path d="M{x:.0f},{y} q{l * .2:.1f},{-k * .6:.0f} {l:.0f},{-k:.0f}" stroke="{stem}" stroke-width="1.3"/>'
                   f'<path d="M{x + l * .75:.1f},{y - k * .82:.1f} q{l * .2:.1f},{-k * .16:.1f} {l * .55:.1f},{-k * .32:.1f}" stroke="{plume}" stroke-width="3" stroke-opacity=".75"/>')
    return f'<g class="sway" style="transform-origin:{(x0 + x1) / 2:.0f}px {y}px" fill="none" stroke-linecap="round">' + "".join(out) + "</g>"


def light_at(sc, now, top, hz):
    """Where the sun or moon hangs in a scene, its colour and how strongly it shines through the weather."""
    p, elev, _, morning, kind, cover, _, night, _ = sc
    veil = 1 - .75 * cover if kind in WET + ("overcast", "fog") else 1
    if elev > -.35:
        return ("sun", 80 + (p if p is not None else (0 if morning else 1)) * 1040, hz - 14 - max(elev, -.25) * (hz - 14 - top),
                mix("#FF7A30", "#FFF6CC", elev / .6), veil)
    return "moon", 940, top + 26, "#CFC6FF", veil * night


def backdrop(sc, now, W, H, hz, top=78, r=30, clouds=(), stars=90):
    """Sky, stars, sun or moon and clouds down to the horizon line hz."""
    p, elev, phase, morning, kind, cover, (c0, c1, c2, far, near), night, day = sc
    body_kind, x, y, core, shine = light_at(sc, now, top, hz)
    gold = max(0, 1 - abs(elev) / .45)  # strongest while the sun sits on the horizon
    lit = mix(mix("#4A5173", "#FFD9C2", 1 + min(elev, 0)), "#FFFFFF", day)
    base = mix(mix("#1D2138", "#B0607A", 1 + min(elev, 0)), "#A9C6E2", day)
    if kind in WET:
        lit, base = mix(lit, "#8A92A3", .6), mix(base, "#4A5163", .7)
    rad = lambda i, cx, cy, R, stops: (f'<radialGradient id="{i}" gradientUnits="userSpaceOnUse" cx="{cx:.0f}" cy="{cy:.0f}" r="{R}">'
                                       + "".join(f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a:.2f}"/>' for o, c, a in stops)
                                       + "</radialGradient>")
    out = [f'<defs><linearGradient id="sky" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="{hz + 20}"><stop offset="0" stop-color="{c0}"/>'
           f'<stop offset=".62" stop-color="{c1}"/><stop offset="1" stop-color="{c2 if elev > -.9 else mix(c1, "#3A2A6E", .5)}"/></linearGradient>'
           f'<linearGradient id="cl" x1="0" y1="0" x2="0" y2="1"><stop offset=".1" stop-color="{lit}"/><stop offset="1" stop-color="{base}" stop-opacity="0"/></linearGradient>'
           '<radialGradient id="lamp"><stop offset="0" stop-color="#FFD27A" stop-opacity=".6"/><stop offset="1" stop-color="#FFB84D" stop-opacity="0"/></radialGradient>'
           + rad("halo", x, y, 250, [(o, core, a * shine * (1 if body_kind == "sun" else .55)) for o, a in ((0, .95), (.13, .55), (.4, .18), (1, 0))])
           + rad("burn", x, hz, 560, [(0, core, .6 * gold * shine), (.5, core, .2 * gold * shine), (1, core, 0)])
           + f'<clipPath id="frame"><rect width="{W}" height="{H}" rx="14"/></clipPath></defs>',
           f'<g clip-path="url(#frame)"><rect width="{W}" height="{H}" fill="url(#sky)"/>']
    if night:
        rs = random.Random(23)
        out.append(f'<g fill="#fff" opacity="{night * (1 - .8 * cover if kind else 1):.2f}">')
        for i in range(stars):
            tw = f' class="tw" style="animation-delay:-{rs.uniform(0, 5):.1f}s"' if i % 9 == 0 else ""
            out.append(f'<circle cx="{rs.uniform(0, W):.0f}" cy="{rs.uniform(0, hz - 20):.0f}" r="{rs.uniform(.4, 1.3):.1f}" opacity="{rs.uniform(.2, .7):.2f}"{tw}/>')
        out.append("</g>")
    if gold:
        out.append(f'<rect width="{W}" height="{H}" fill="url(#burn)"/>')
    if gold > .2 and shine > .9:  # low sun: a few broad rays
        rays = "".join(f"M{x:.0f},{y:.0f} L{x + 900 * math.cos(math.radians(a)):.0f},{y + 900 * math.sin(math.radians(a)):.0f} "
                       f"L{x + 900 * math.cos(math.radians(a + 5)):.0f},{y + 900 * math.sin(math.radians(a + 5)):.0f} Z " for a in range(-176, 0, 19))
        out.append(f'<path d="{rays}" fill="url(#halo)" opacity="{.45 * gold:.2f}"/>')
    out.append(f'<rect width="{W}" height="{H}" fill="url(#halo)"/>')
    if body_kind == "sun":
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}" fill="{mix(core, "#FFFFFF", .35)}" opacity="{0 if kind in WET else shine:.2f}"/>')
    else:
        R = r * 1.35
        out.append(f'<g opacity="{shine:.2f}"><circle cx="{x}" cy="{y}" r="{R:.1f}" fill="#EDE9FE" opacity=".09"/>'
                   f'<path id="lune" d="{moon_path(x, y, R, moon_phase(now))}" fill="#F3F0FF"/><clipPath id="lc"><use href="#lune"/></clipPath>'
                   '<g clip-path="url(#lc)" fill="#C9C1EA" opacity=".55">'
                   + "".join(f'<circle cx="{x + a * R:.1f}" cy="{y + b * R:.1f}" r="{c * R:.1f}"/>'
                             for a, b, c in ((-.45, -.3, .2), (-.2, .35, .26), (.35, -.4, .15), (.45, .2, .22), (-.6, .15, .1), (.05, -.1, .1))) + "</g></g>")
    n = round(cover * len(clouds)) if kind else len(clouds) // 2
    if n:
        if kind in WET:  # a low, dark cloud deck
            out.append(f'<linearGradient id="deck" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#262C3C" stop-opacity=".75"/><stop offset="1" stop-color="#262C3C" stop-opacity="0"/></linearGradient>'
                       f'<rect width="{W}" height="{hz}" fill="url(#deck)"/>')
        out.append('<g class="drift">' + "".join(cloud(cx, cy, s, i) for i, (cx, cy, s) in enumerate(clouds[:n])) + "</g>")
    return out


def hills(sc, W, H, hz, scale=1.0):
    """Three ridges that pale toward the horizon, each standing in mist, then a dark treeline."""
    _, elev, _, _, _, _, (_, c1, c2, far, near), night, _ = sc
    haze = mix(c2, c1, .5) if elev > -.9 else "#2A2160"
    out = []
    for i, (dy, amp, f) in enumerate(((26, 34, .62), (12, 26, .34), (1, 17, .08))):
        c = mix(far, haze, f)
        out.append(f'<linearGradient id="rg{i}" gradientUnits="userSpaceOnUse" x1="0" y1="{hz - (dy + amp) * scale:.0f}" x2="0" y2="{hz + 6}">'
                   f'<stop offset="0" stop-color="{c}"/><stop offset="1" stop-color="{mix(c, haze, .75)}"/></linearGradient>'
                   f'<path d="{ridge(40 + i, W, H, hz - dy * scale, amp * scale)}" fill="url(#rg{i})"/>')
    out.append(f'<path d="{treeline(9, W, H, hz - 2, 11 * scale)}" fill="{mix(far, near, .55)}"/>')
    return out


def rain_and_fog(kind, W, H):
    out = []
    if kind in ("fog", "haze"):
        a = .7 if kind == "fog" else .32
        out.append(f'<linearGradient id="mist" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#E5E7EB" stop-opacity="0"/><stop offset=".6" stop-color="#E5E7EB" stop-opacity="{a}"/>'
                   f'<stop offset="1" stop-color="#E5E7EB" stop-opacity="{a * .35:.2f}"/></linearGradient><rect width="{W}" height="{H}" fill="url(#mist)"/>')
    if kind in WET:
        if kind == "thunderstorm":
            out.append(f'<rect class="flash" width="{W}" height="{H}" fill="#fff"/>')
        rr = random.Random(7)
        out.append('<g stroke="#DCE6F5" stroke-linecap="round">')
        for _ in range(70 if kind == "drizzle" else 180):
            x, y, near_ = rr.uniform(0, W + 120), rr.uniform(-H, H), rr.random()
            out.append(f'<line class="drop" style="animation-delay:-{rr.uniform(0, 1.2):.2f}s" x1="{x:.0f}" y1="{y:.0f}" x2="{x - 4 - 4 * near_:.0f}" '
                       f'y2="{y + 12 + 14 * near_:.0f}" stroke-width="{.7 + near_:.1f}" stroke-opacity="{.25 + .4 * near_:.2f}"/>')
        out.append("</g>")
    return out


def glade(x, y0, y1, color, op, w0, w1, seed=2):
    """Broken light on water under the sun or moon, widening toward the viewer."""
    r = random.Random(seed)
    out = [f'<g fill="{color}" opacity="{op:.2f}">']
    y = y0
    while y < y1:
        f = (y - y0) / (y1 - y0)
        for _ in range(2):
            w = (w0 + (w1 - w0) * f) * r.uniform(.25, 1)
            out.append(f'<rect class="shim" style="animation-delay:-{r.uniform(0, 3):.1f}s" x="{x - w / 2 + r.uniform(-.35, .35) * (w0 + (w1 - w0) * f):.0f}" '
                       f'y="{y:.1f}" width="{w:.0f}" height="{1.2 + 1.6 * f:.1f}" rx="1" opacity="{r.uniform(.35, .95) * (1 - .55 * f):.2f}"/>')
        y += 3.5 + 5 * f
    return "".join(out) + "</g>"


SCENE_CSS = (".tw{animation:tw 3.5s ease-in-out infinite}@keyframes tw{50%{opacity:.1}}"
             ".drift{animation:dr 60s ease-in-out infinite alternate}@keyframes dr{to{transform:translateX(36px)}}"
             ".sway{animation:sw 6s ease-in-out infinite alternate}@keyframes sw{from{transform:rotate(-1.2deg)}to{transform:rotate(1.6deg)}}"
             ".shim{animation:sm 2.8s ease-in-out infinite alternate}@keyframes sm{to{opacity:.12;transform:translateX(5px)}}"
             ".drop{animation:dp 1.2s linear infinite}@keyframes dp{to{transform:translate(-160px,840px)}}"
             ".flash{opacity:0;animation:fl 9s infinite}@keyframes fl{0%,90%,94%,100%{opacity:0}91%,93%{opacity:.5}}")


def banner(now=None, wx=None, days=None):
    now = now or datetime.now(DHAKA)
    W, H, hz = 1200, 420, 318
    sc = scene(now, wx)
    p, elev, phase, morning, kind, cover, (_, c1, c2, far, near), night, day = sc
    body = backdrop(sc, now, W, H, hz, clouds=((700, 96, 1), (1060, 70, .8), (470, 62, .6), (880, 150, .7), (1150, 165, .75),
                                               (610, 160, .5), (330, 140, .55), (780, 40, .5)))
    if night and days:  # constellation: one star per day with contributions, streaks joined by lines
        body.append(f'<g opacity="{night * (1 - .6 * cover if kind else 1):.2f}">')
        dates, pos = list(days), {}
        for i, d in enumerate(dates):
            if days[d]:
                pos[d] = (60 + i * 1080 / (len(dates) - 1), random.Random(d.toordinal()).uniform(48, 200))
        for d, (x, y) in pos.items():
            if nxt := pos.get(d + timedelta(1)):
                body.append(f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{nxt[0]:.1f}" y2="{nxt[1]:.1f}" stroke="{T["violet"]}" stroke-opacity=".55"/>')
        top_day = max(days, key=days.get)
        for d, (x, y) in pos.items():
            r, col = 1.4 + math.sqrt(min(days[d], 30)) * .5, T["cyan"] if d == top_day else "#FFFFFF"
            body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r * 2.8:.1f}" fill="{col}" opacity=".16"/><circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{col}"/>')
        body.append('<linearGradient id="trail"><stop stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#fff"/></linearGradient>'
                    '<line class="shoot" x2="90" y2="28" stroke="url(#trail)" stroke-width="2" stroke-linecap="round"/></g>')
    body += hills(sc, W, H, hz)
    if phase in ("sunrise", "morning") and kind not in WET + ("fog",):
        body.append(f'<g class="birds" stroke="{mix("#1E1B2E", "#1E3A54", day)}" stroke-width="1.8" fill="none" stroke-linecap="round">'
                    '<path d="M0,0 q7,-7 14,0 q7,-7 14,0"/><path d="M34,-14 q6,-6 12,0 q6,-6 12,0"/><path d="M22,14 q5,-5 10,0 q5,-5 10,0"/></g>')
    # a strip of river between the far bank and ours
    lk, lx, _, lc, shine = light_at(sc, now, 78, hz)
    body += [f'<linearGradient id="wtr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{mix(c2 if elev > -.9 else "#2A2160", far, .25)}"/>'
             f'<stop offset="1" stop-color="{mix(c1, near, .45)}"/></linearGradient><rect y="{hz + 2}" width="{W}" height="44" fill="url(#wtr)"/>',
             glade(lx, hz + 5, hz + 44, lc, .85 * shine, 60, 150)]
    # hypnogram: a line of light with REM in pink
    x0, y0, w, h = 60, 178, 1080, 102
    lvl = lambda s: y0 + s * h / 3
    total = sum(m for m, _ in NIGHT)
    x, pts, rem = x0, [], []
    for m, s in NIGHT:
        x2 = x + m * w / total
        pts += [(x, lvl(s)), (x2, lvl(s))]
        if s == 1:
            rem.append((x, x2, lvl(s)))
        x = x2
    d = "M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    line = mix(T["violet"], "#FFFFFF", day * .85)
    body.append(f'<linearGradient id="under" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{line}" stop-opacity=".13"/><stop offset="1" stop-color="{line}" stop-opacity="0"/></linearGradient>'
                f'<path class="rem" d="{d} V{y0 + h + 34} H{x0} Z" fill="url(#under)"/>')
    for sw, op in ((9, .12), (5, .22), (2, 1)):
        body.append(f'<path class="line" pathLength="1" d="{d}" fill="none" stroke="{line}" stroke-width="{sw}" stroke-opacity="{op}" stroke-linejoin="round"/>')
    for a, b, y in rem:
        body.append(f'<g class="rem" fill="{T["pink"]}"><rect x="{a:.1f}" y="{y - 7}" width="{b - a:.1f}" height="14" rx="7" opacity=".2"/>'
                    f'<rect x="{a:.1f}" y="{y - 2.2}" width="{b - a:.1f}" height="4.4" rx="2.2"/></g>')
    t = now.hour + now.minute / 60
    frac = ((t - 23) % 24) / 8
    if frac <= 1:  # night: mark where "now" falls on the 23:00 → 07:00 axis
        nx, ny = x0 + frac * w, lvl(stage_at(frac))
        body += [f'<circle class="pulse" cx="{nx:.1f}" cy="{ny}" r="9" fill="{T["cyan"]}" opacity=".35"/>',
                 f'<circle cx="{nx:.1f}" cy="{ny}" r="4.5" fill="{T["cyan"]}"/>', text(nx, ny - 16, f"now {now:%H:%M}", 12, MONO, "cyan", "middle")]
    # our bank: palms frame the view, a hut on the right, kash grass at the water's edge
    ink = mix(near, "#05070C", .35)
    plume = mix(mix(near, "#C9C1EA", .45), "#F4EFE2", max(day, .55 * (1 + min(elev, 0))))
    body += [f'<path d="{treeline(3, W, H, 372, 7)}" fill="{near}"/>',
             grass(1, 250, 430, 376, 40, ink, plume), grass(5, 745, 900, 376, 34, ink, plume),
             palm(96, 380, 1.18, ink, 1, 1), palm(58, 384, .86, ink, -.7, 2), palm(188, 380, .7, ink, .9, 3),
             palm(1108, 380, 1.08, ink, -1, 4), palm(1160, 384, .8, ink, .5, 5), hut(1018, 380, 1.05, mix(ink, "#8A6A48", .35 + .2 * day), night),
             f'<rect y="374" width="{W}" height="{H - 374}" fill="{near}"/>']
    body += rain_and_fog(kind, W, 372)
    date_label, season = bangla_label(now.date())
    if season == 5:  # spring (Boshonto): a few drifting petals
        pr = random.Random(3)
        for _ in range(14):
            body.append(f'<ellipse class="petal" style="animation-delay:-{pr.uniform(0, 12):.1f}s" cx="{pr.uniform(0, W):.0f}" '
                        f'cy="-10" rx="5" ry="3" fill="{T["pink"]}" opacity=".8"/>')
    label = mix(T["violet"], "#FFFFFF", max(day, 1 + min(elev, 0)))
    wx_txt = f" · {kind}" if kind else ""
    body += [text(48, 52, f"~/{USER}", 14, MONO, label, weight=600), text(48, 76, date_label, 14, MONO, label),
             text(48, 402, "data science · machine learning · wearable sensing · software", 13, MONO, LABEL),
             text(1152, 402, f"Dhaka {now:%H:%M} · {phase}{wx_txt}", 13, MONO, LABEL, "end")]
    if night and days:
        body.append(text(1152, 28, "stars: days I pushed code", 12, MONO, "muted", "end"))
    body.append("</g>")
    style = SCENE_CSS + (
        ".line{stroke-dasharray:1;stroke-dashoffset:0;animation:d 3s ease-out both}@keyframes d{from{stroke-dashoffset:1}}"
        ".rem{animation:f 1s ease-out 2.6s both}@keyframes f{from{opacity:0}}"
        ".shoot{opacity:0;animation:sh 11s linear 3s infinite}"
        "@keyframes sh{0%{opacity:0;transform:translate(180px,40px)}1%{opacity:1}"
        "7%{opacity:0;transform:translate(520px,150px)}100%{opacity:0;transform:translate(520px,150px)}}"
        ".birds{transform:translate(560px,130px);animation:bd 46s linear infinite}@keyframes bd{from{transform:translate(-80px,170px)}"
        "to{transform:translate(1280px,110px)}}"
        ".pulse{transform-box:fill-box;transform-origin:center;animation:pl 2s ease-out infinite}"
        "@keyframes pl{from{transform:scale(.6);opacity:.6}to{transform:scale(1.8);opacity:0}}"
        ".petal{animation:pt 12s linear infinite}@keyframes pt{to{transform:translate(-120px,440px) rotate(540deg)}}")
    return svg(W, H, f"Original artwork: a riverbank under the sky of Dhaka at {now:%H:%M} ({phase}{wx_txt}), with a neon sleep hypnogram",
               body, style, frame=False)


# ---- finding of the day (real results from the TCSeq-Net manuscript)
FINDINGS = [
    "TCSeq-Net reached a population macro-F1 of 0.628 over 43 subjects, subject-wise 5-fold CV.",
    "It beat a CNN+BiLSTM baseline (macro-F1 0.528) with p = 1.1 × 10⁻¹².",
    "Against an input-matched CNN+TCN it gained +0.021 macro-F1 and improved 31 of 43 people.",
    "Motion and heart rate matter about equally: removing either stream drops macro-F1 to 0.574–0.581.",
    "Calibrating on one personal night hurt on average (−0.006); three nights gave the clearest gain (+0.005, p = 0.03).",
    "Deferring the 30% least certain epochs lifted accuracy from 61.0% to 66.6%.",
    "The model reads 60 minutes of context and encodes local time with multi-harmonic Fourier features.",
]


def finding(now=None):
    now = now or datetime.now(DHAKA)
    i = now.date().toordinal() % len(FINDINGS)
    W, H = 1200, 128
    body = [text(40, 44, "Finding of the day · TCSeq-Net", 13, MONO, "violet"),
            text(1160, 44, f"{i + 1} / {len(FINDINGS)}", 13, MONO, "muted", "end")]
    for j, line in enumerate(wrap(FINDINGS[i], 100)):
        body.append(text(40, 80 + j * 26, line, 19, weight=600))
    return svg(W, H, "Finding of the day: " + FINDINGS[i], body)


def scene(now, wx):
    """Everything the live scenes share: sun state, weather, colours, night and day strength."""
    p, elev, phase, morning = sky_state(now)
    kind = weather_kind(wx)
    cover = wx["cover"] / 100 if wx else 0.3
    top, mid, low, far, near = palette(elev, morning)
    if kind in ("overcast", "rain", "drizzle", "thunderstorm"):  # grey the sky under heavy cloud
        grey = 0.45 if kind == "overcast" else 0.6
        top, mid, low, far = (mix(c, "#5B6478" if elev > 0 else "#1C2030", grey) for c in (top, mid, low, far))
    night = min(max(-elev / 0.8, 0), 1)
    day = min(max(elev / 0.35, 0), 1)
    return p, elev, phase, morning, kind, cover, (top, mid, low, far, near), night, day


# ---------------------------------------------------------------- contribution city (live)
def skyline(now=None, wx=None, days=None):
    now = now or datetime.now(DHAKA)
    W, H, base = 1200, 340, 272
    sc = scene(now, wx)
    p, elev, phase, morning, kind, cover, (_, c1, c2, far, near), night, day = sc
    dates = list(days)
    weeks = [dates[max(0, i - 7):i] for i in range(len(dates), 0, -7)][::-1]
    sums = [sum(days[d] for d in wk) for wk in weeks]
    active = [sum(1 for d in wk if days[d]) for wk in weeks]
    peak = max(sums) or 1
    x0, x1 = 40, 1160
    bw = (x1 - x0) / len(weeks)
    body = backdrop(sc, now, W, H, base, top=70, r=22, stars=70,
                    clouds=((640, 92, .8), (860, 60, .6), (520, 130, .5), (980, 130, .6), (740, 150, .45), (1090, 50, .5)))
    body += hills(sc, W, H, base, .8)
    lamp_on = min(max(.25 - elev, 0) / .5, 1)  # windows and street lamps come on around sunset
    wall = mix(mix("#232A4A", "#4A3358", 1 + min(elev, 0)), "#5B7596", day)
    glass = mix("#141930", "#BBD3EA", day)
    glow = mix("#FFE9A8", T["amber"], night)
    body.append(f'<linearGradient id="wall" gradientUnits="userSpaceOnUse" x1="0" y1="{base - 182}" x2="0" y2="{base}"><stop stop-color="{mix(wall, "#FFFFFF", .16)}"/>'
                f'<stop offset="1" stop-color="{mix(wall, "#05070C", .3)}"/></linearGradient>')
    for i, (s, a) in enumerate(zip(sums, active)):
        h = 24 + 158 * math.sqrt(s / peak)
        x, w = x0 + i * bw + 1.2, bw - 2.4
        y, rr, face = base - h, random.Random(i), (bw - 2.4) * .74
        roof = rr.random()
        body.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="url(#wall)"/>'
                    f'<rect x="{x + face:.1f}" y="{y:.1f}" width="{w - face:.1f}" height="{h:.1f}" fill="#05070C" opacity=".32"/>'
                    f'<rect x="{x - 1:.1f}" y="{y - 2:.1f}" width="{w + 2:.1f}" height="3" fill="{mix(wall, "#FFFFFF", .34)}"/>')
        if roof < .3:  # rooftop water tank or mast, purely decorative
            body.append(f'<path d="M{x + 3:.1f},{y - 2:.1f} v-7 h6 v7 Z" fill="{mix(wall, "#05070C", .25)}"/>')
        elif roof < .5:
            body.append(f'<rect x="{x + face / 2:.1f}" y="{y - 13:.1f}" width="1.2" height="11" fill="{wall}"/>')
        for wy in range(int(y + 6), int(base - 7), 8):
            for wx_ in (x + 2.6, x + face / 2 - 1.2, x + face - 5):
                lit = a and rr.random() < a / 7 + .12
                body.append(f'<rect x="{wx_:.1f}" y="{wy}" width="3" height="4.4" fill="{glow if lit else glass}" opacity="{1 if lit else .5}"/>')
        if s == peak and s:
            cx = x + w / 2
            body.append(f'<rect x="{cx - .8:.1f}" y="{y - 20:.1f}" width="1.6" height="18" fill="{wall}"/><circle class="beacon" cx="{cx:.1f}" cy="{y - 21:.1f}" r="3" fill="#F87171"/>'
                        + text(x - 8, y + 6, f"{s} in one week", 12, MONO, "#FFFFFF", "end"))
    # pavement, asphalt that catches the light, lamps, trees
    road = mix("#0E111C", "#3A4557", day)
    body.append(f'<rect y="{base}" width="{W}" height="6" fill="{mix(road, "#FFFFFF", .22)}"/><rect y="{base + 6}" width="{W}" height="{H - base - 6}" fill="{road}"/>'
                f'<rect y="{base + 6}" width="{W}" height="26" fill="{c2}" opacity="{.05 + .1 * (kind in WET)}"/>')
    for i, a in enumerate(active):  # lit weeks spill warm light on the road
        if a and lamp_on:
            body.append(f'<ellipse cx="{x0 + (i + .5) * bw:.0f}" cy="{base + 12}" rx="{14 + 4 * a}" ry="9" fill="url(#lamp)" opacity="{.75 * lamp_on:.2f}"/>')
    for x in range(100, W, 143):
        body.append(f'<path d="M{x},{base + 5} V{base - 30} q0,-6 9,-6" fill="none" stroke="{mix(road, "#9AA5B8", .45)}" stroke-width="1.6"/>'
                    + (f'<circle cx="{x + 10}" cy="{base - 34}" r="26" fill="url(#lamp)" opacity="{lamp_on:.2f}"/><circle cx="{x + 10}" cy="{base - 35}" r="2.2" fill="#FFF1C9" opacity="{lamp_on:.2f}"/>'
                       f'<ellipse cx="{x + 10}" cy="{base + 11}" rx="40" ry="7" fill="url(#lamp)" opacity="{.6 * lamp_on:.2f}"/>' if lamp_on else ""))
    body.append(f'<line x1="0" y1="{base + 33}" x2="{W}" y2="{base + 33}" stroke="{LABEL}" stroke-dasharray="14 12" stroke-opacity=".35"/>')
    seen = set()
    for i, wk in enumerate(weeks):
        m = wk[-1].strftime("%b")
        if m not in seen and wk[-1].day <= 7:
            seen.add(m)
            body.append(text(x0 + i * bw + bw / 2, H - 14, m, 11, MONO, LABEL, "middle"))
    body += traffic(base + 4, night)
    body += rain_and_fog(kind, W, H)
    body += [text(40, 42, "Contribution city", 20, color="#FFFFFF", weight=700),
             text(40, 64, "one building per week · height = contributions · lit windows = days I pushed code", 12, MONO, "#F3F6FB"), "</g>"]
    style = SCENE_CSS + (".beacon{animation:bc 1.6s steps(1) infinite}@keyframes bc{50%{opacity:.15}}"
                         "@keyframes east{from{transform:translateX(-80px)}to{transform:translateX(1280px)}}")
    return svg(W, H, f"Contribution city: {len(weeks)} weekly buildings, {sum(sums)} contributions in 12 months",
               body, style, frame=False)


# ---- traffic on the contribution city's road
def car(color, night):
    """A car facing right, wheels resting on y=0; headlight beam at night."""
    beam = f'<path d="M28,-7 l26,-5 v10 Z" fill="#FDE68A" opacity="{0.45 * night:.2f}"/>' if night else ""
    return (beam + f'<rect x="0" y="-10" width="28" height="7" rx="2.5" fill="{color}"/>'
            f'<path d="M6,-10 L9,-15 H19 L23,-10 Z" fill="{color}"/>'
            '<rect x="10" y="-14" width="8" height="3.5" fill="#0B0D14" opacity=".5"/>'
            '<circle cx="27.5" cy="-6.5" r="1.4" fill="#FDE68A"/><circle cx="0.5" cy="-6.5" r="1.3" fill="#F87171"/>'
            '<circle cx="6" cy="-2.5" r="2.6" fill="#0B0D14"/><circle cx="22" cy="-2.5" r="2.6" fill="#0B0D14"/>')


def traffic(base, night):
    # two cars in one lane, same slow speed, half a loop apart: a new car about every 50 s
    return [f'<g style="animation:east 100s linear -{off}s infinite"><g transform="translate(0,{base + 18})">{car(c, night)}</g></g>'
            for c, off in [(T["cyan"], 0), (T["amber"], 50)]]


# ---------------------------------------------------------------- river footer (live)
def nouka(night, day):
    """A sailing nouka: dark hull with upturned ends, bamboo canopy, patched sail, a lantern after dark."""
    wood, sail = mix("#0A0B12", "#3A2418", day), mix("#3B2A4A", "#D9653B", max(day, .35))
    return (f'<path d="M58,-6 V-112" stroke="{wood}" stroke-width="3"/><path d="M62,-108 Q112,-84 108,-26 Q84,-34 62,-30 Z" fill="{sail}"/>'
            f'<path d="M62,-82 Q92,-72 107,-58 L108,-42 Q84,-54 62,-56 Z" fill="#FFFFFF" opacity=".16"/>'
            f'<path d="M-14,-16 Q6,8 64,9 Q124,8 146,-20 Q122,-5 64,-5 Q8,-5 -14,-16 Z" fill="{wood}"/>'
            f'<path d="M-8,-12 Q12,-2 64,-1 Q118,-2 139,-15" fill="none" stroke="#FFFFFF" stroke-opacity=".18"/>'
            f'<path d="M14,-5 Q18,-28 36,-28 Q53,-28 56,-5 Z" fill="{mix(wood, "#A07A4A", .35)}"/>'
            f'<path d="M22,-5 Q25,-22 36,-28 M36,-5 V-28 M49,-5 Q47,-22 36,-28" fill="none" stroke="#000" stroke-opacity=".3"/>'
            f'<circle cx="124" cy="-39" r="4.4" fill="{wood}"/><path d="M124,-35 L122,-10 M124,-28 L133,-22" stroke="{wood}" stroke-width="4" stroke-linecap="round"/>'
            f'<path d="M136,-44 L126,20" stroke="{wood}" stroke-width="2"/>'
            + (f'<g opacity="{night:.2f}"><circle cx="8" cy="-24" r="46" fill="url(#lamp)"/><circle cx="8" cy="-24" r="3.6" fill="#FFF1C9"/>'
               + "".join(f'<rect class="shim" x="{8 - w / 2}" y="{y}" width="{w}" height="2" rx="1" fill="#FFD27A" opacity=".6"/>' for y, w in ((14, 26), (20, 18), (27, 22), (35, 12)))
               + "</g>" if night else ""))


def river(now=None, wx=None):
    now = now or datetime.now(DHAKA)
    W, H, hz = 1200, 330, 160
    sc = scene(now, wx)
    p, elev, phase, morning, kind, cover, (c0, c1, c2, far, near), night, day = sc
    _, lx, _, lc, shine = light_at(sc, now, 44, hz)
    ink = mix(near, "#05070C", .3)
    land = (hills(sc, W, hz + 2, hz, .9)
            + [palm(118, hz + 2, .74, ink, 1, 11), palm(164, hz + 2, .56, ink, .8, 12), palm(70, hz + 2, .6, ink, -.8, 13),
               palm(872, hz + 2, .66, ink, -1, 14), palm(1068, hz + 2, .78, ink, 1, 15), palm(1112, hz + 2, .55, ink, -.6, 16),
               hut(984, hz + 2, .72, mix(ink, "#8A6A48", .35 + .2 * day), night), hut(236, hz + 2, .6, mix(ink, "#8A6A48", .3 + .2 * day), night)])
    glint = c2 if elev > -.9 else "#3A2F7A"
    body = backdrop(sc, now, W, H, hz, top=44, r=22, stars=60,
                    clouds=((420, 66, .7), (700, 44, .55), (560, 92, .45), (1000, 58, .6), (290, 40, .5), (850, 88, .45)))
    body += [f'<g id="land">{"".join(land)}</g>',
             f'<linearGradient id="water" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{mix(glint, far, .3)}"/><stop offset=".35" stop-color="{mix(c1, near, .3)}"/>'
             f'<stop offset="1" stop-color="{mix(c0, "#05070C", .45 - .2 * day)}"/></linearGradient>'
             f'<clipPath id="wc"><rect y="{hz + 2}" width="{W}" height="{H}"/></clipPath><rect y="{hz + 2}" width="{W}" height="{H - hz}" fill="url(#water)"/>',
             f'<g clip-path="url(#wc)"><use href="#land" transform="translate(0,{2 * hz + 4}) scale(1,-1)" opacity=".38"/>',
             glade(lx, hz + 6, H - 8, lc, .9 * shine, 36, 170)]
    rr = random.Random(4)
    for _ in range(70):  # ripples: short and tight far away, long and loose up close
        f = rr.random() ** 1.4
        y, w = hz + 6 + f * (H - hz - 14), 12 + 90 * f * rr.uniform(.5, 1)
        body.append(f'<rect class="rip" style="animation-delay:-{rr.uniform(0, 6):.1f}s" x="{rr.uniform(-20, W):.0f}" y="{y:.0f}" width="{w:.0f}" '
                    f'height="{.8 + 1.1 * f:.1f}" rx="1" fill="{glint if rr.random() < .7 else "#05070C"}" opacity="{.16 + .2 * rr.random():.2f}"/>')
    boat = nouka(night, day)
    body += [f'</g><g class="boat"><g transform="translate(0,20) scale(1,-.5)" opacity=".28">{boat.partition("<g opacity")[0]}</g>{boat}</g>']
    body += [grass(8, -10, 120, H + 4, 62, ink, mix(ink, "#F4EFE2", .35 + .5 * day)), grass(12, 1090, 1210, H + 4, 56, ink, mix(ink, "#F4EFE2", .35 + .5 * day))]
    body += rain_and_fog(kind, W, H) + ["</g>"]
    style = SCENE_CSS + (".rip{animation:rp 6s ease-in-out infinite alternate}@keyframes rp{to{transform:translateX(26px)}}"
                         ".boat{transform:translate(520px,250px);animation:bt 90s ease-in-out infinite alternate}@keyframes bt{from{transform:translate(170px,248px)}"
                         "50%{transform:translate(520px,253px) rotate(.8deg)}to{transform:translate(880px,248px)}}")
    return svg(W, H, f"A sailing nouka on a river under the {phase} sky in Dhaka", body, style, frame=False)


# ---------------------------------------------------------------- static extras
def divider():
    W, H = 1200, 34
    glyph = "M546,20 L566,20 L566,8 L584,8 L584,26 L604,26 L604,14 L622,14 L622,20 L654,20"
    return svg(W, H, "", [
        f'<defs><linearGradient id="fade" x1="0" x2="1"><stop offset="0" stop-color="{T["violet"]}" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="{T["violet"]}" stop-opacity=".7"/></linearGradient>'
        f'<linearGradient id="fade2" x1="1" x2="0"><stop offset="0" stop-color="{T["cyan"]}" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="{T["cyan"]}" stop-opacity=".7"/></linearGradient></defs>',
        '<rect x="40" y="19" width="490" height="1.5" fill="url(#fade)"/>',
        '<rect x="670" y="19" width="490" height="1.5" fill="url(#fade2)"/>',
        f'<path d="{glyph}" fill="none" stroke="url(#edge)" stroke-width="2" filter="url(#glow)"/>'], frame=False)


def timeline():
    W, H = 1200, 210
    nodes = [("Degree", "BSc in CSE, AIUB", "focus on data science"),
             ("Research", "TCSeq-Net thesis", "wearable sleep staging"),
             ("Sep 2026 – Jan 2027", "Intern, Datasys Limited", "QA and operations, Dhaka"),
             ("Now", "MIS Platform", "moving to customer pilots")]
    body = [text(40, 40, "Journey", 13, MONO, "violet"),
            '<rect x="150" y="103" width="900" height="2" fill="url(#edge)"/>']
    for i, (k, t_, s) in enumerate(nodes):
        x = 150 + i * 300
        last = i == len(nodes) - 1
        if last:
            body.append(f'<circle class="pulse" cx="{x}" cy="104" r="14" fill="{T["cyan"]}" opacity=".35"/>')
        body += [f'<circle cx="{x}" cy="104" r="8" fill="{T["cyan"] if last else T["bg"]}" stroke="{T["cyan"] if last else T["violet"]}" '
                 f'stroke-width="2.5" filter="url(#glow)"/>',
                 text(x, 80, k, 12, MONO, "cyan" if last else "muted", "middle"),
                 text(x, 140, t_, 17, anchor="middle", weight=700),
                 text(x, 162, s, 13, color="muted", anchor="middle")]
    style = (".pulse{transform-box:fill-box;transform-origin:center;animation:pl 2.2s ease-out infinite}"
             "@keyframes pl{from{transform:scale(.6);opacity:.6}to{transform:scale(1.7);opacity:0}}")
    return svg(W, H, "Journey: BSc in CSE at AIUB; TCSeq-Net thesis; intern at Datasys Limited, Sep 2026 to Jan 2027; "
               "now MIS Platform pilots", body, style)


TOOL_RINGS = [("ML and research", ["py", "pytorch", "sklearn", "opencv", "latex"], 140, 60),
              ("backend, data and web", ["fastapi", "postgres", "redis", "docker", "react", "ts", "vite", "tailwind",
                                         "git", "github"], 235, 90)]


def tool_icon(name, prefix):
    # skillicons.dev icons (MIT); ids are prefixed so gradients from different icons never collide
    s = fetch(f"https://skillicons.dev/icons?i={name}&theme=dark", raw=True).strip()
    s = re.sub(r'id="([^"]+)"', rf'id="{prefix}\1"', s)
    s = re.sub(r'url\(#([^)]+)\)', rf'url(#{prefix}\1)', s)
    s = re.sub(r'href="#([^"]+)"', rf'href="#{prefix}\1"', s)
    return re.sub(r'^<svg width="[^"]+" height="[^"]+"', '<svg x="-23" y="-23" width="46" height="46"', s, count=1)


def tools():
    W, H, cx, cy = 1200, 560, 600, 286
    body = [f'<circle cx="{cx}" cy="{cy}" r="60" fill="{T["violet"]}" opacity=".25" filter="url(#glow)"/>',
            f'<circle cx="{cx}" cy="{cy}" r="44" fill="{T["panel2"]}" stroke="url(#edge)" stroke-width="2"/>',
            text(cx, cy + 5, f"~/{USER}", 13, MONO, "violet", "middle")]
    style = []
    for r_i, (label, names, r, secs) in enumerate(TOOL_RINGS):
        body.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{T["rule"]}" stroke-dasharray="4 8"/>')
        body.append(f'<g class="ring{r_i}">')
        for k, n in enumerate(names):
            a = 2 * math.pi * k / len(names) - math.pi / 2
            body.append(f'<g transform="translate({cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f})">'
                        f'<g class="up{r_i}">{tool_icon(n, f"t{r_i}{k}_")}</g></g>')
        body.append("</g>")
        d = "" if r_i % 2 == 0 else " reverse"
        style.append(f".ring{r_i}{{transform-origin:{cx}px {cy}px;animation:spin {secs}s linear infinite{d}}}"
                     f".up{r_i}{{transform-box:fill-box;transform-origin:center;animation:spin {secs}s linear infinite"
                     f"{' reverse' if not d else ''}}}")
    style.append("@keyframes spin{to{transform:rotate(360deg)}}")
    body += [text(40, H - 30, "inner ring: machine learning and research", 12, MONO, "violet"),
             text(1160, H - 30, "outer ring: backend, data and web", 12, MONO, "cyan", "end")]
    names = ", ".join(n for _, ns, _, _ in TOOL_RINGS for n in ns)
    return svg(W, H, f"Tools in orbit: {names}", body, "".join(style))


def selftest():
    import xml.dom.minidom
    day0 = datetime(2026, 12, 28, tzinfo=DHAKA)
    rise, sset = sun_times(day0.date())
    assert 6 < rise < 7 and 17 < sset < 18, (rise, sset)  # Dhaka in late December: ~6:40 and ~17:20
    assert sky_state(day0.replace(hour=0))[2] == "night"
    shots = [valley_photo(day0.replace(hour=h, minute=mi)) for h, mi in ((0, 0), (6, 45), (12, 0), (17, 20))]
    assert [p.stem for p in shots] == ["valley-night", "valley-sunrise", "valley-day", "valley-sunset"] and all(p.exists() for p in shots)
    assert sky_state(day0.replace(hour=12))[2] == "noon" and sky_state(day0.replace(hour=12))[1] > 0.95
    assert sky_state(day0.replace(hour=6, minute=50))[2] == "sunrise"
    assert sky_state(day0.replace(hour=17, minute=10))[2] == "sunset"
    # moon: total solar eclipse new moon 2024-04-08 18:21 UTC, full moon 2024-04-23 23:49 UTC
    assert min(moon_phase(datetime(2024, 4, 8, 18, 21, tzinfo=timezone.utc)), 1 - moon_phase(datetime(2024, 4, 8, 18, 21, tzinfo=timezone.utc))) < 0.03
    assert abs(moon_phase(datetime(2024, 4, 23, 23, 49, tzinfo=timezone.utc)) - 0.5) < 0.03
    # Bangla calendar: Pohela Boishakh, Victory Day (1 Poush), Ekushe (8 Falgun)
    assert bangla_date(date(2026, 4, 14)) == (1, 0, 1433)
    assert bangla_date(date(2025, 12, 16)) == (1, 8, 1432)
    assert bangla_date(date(2027, 2, 21)) == (8, 10, 1433)
    assert bangla_date(date(2027, 4, 13)) == (30, 11, 1433)
    days = {date(2026, 1, 1) + timedelta(i): (5 if i in (300, 301, 302, 360) else 0) for i in range(365)}
    wxs = [None] + [dict(code=c, cover=v, vis=vis) for c, v, vis in
                    [(0, 0, 20000), (3, 95, 9000), (45, 100, 500), (63, 100, 4000), (95, 100, 3000), (2, 40, 1500)]]
    for m in range(0, 24 * 60, 30):
        t = day0 + timedelta(minutes=m)
        xml.dom.minidom.parseString(banner(t, wxs[m // 30 % len(wxs)], days))
        xml.dom.minidom.parseString(mascot(t, days))
        xml.dom.minidom.parseString(skyline(t, wxs[m // 30 % len(wxs)], days))
        xml.dom.minidom.parseString(river(t, wxs[m // 30 % len(wxs)]))
    xml.dom.minidom.parseString(divider())
    xml.dom.minidom.parseString(timeline())
    for d in range(len(FINDINGS)):
        xml.dom.minidom.parseString(finding(day0 + timedelta(d)))
    print("selftest ok")


# ---------------------------------------------------------------- typing line
def typing():
    W, H = 760, 56
    phrases = ["Machine learning for wearable sensing", "Sleep staging from a wristband",
               "Data-heavy software for local businesses"]
    n, slot = len(phrases), 4
    body = [f'<clipPath id="pill"><rect width="{W}" height="{H}" rx="28"/></clipPath>',
            f'<rect width="{W}" height="{H}" rx="28" fill="{T["bg"]}" stroke="{T["rule"]}"/>',
            '<g clip-path="url(#pill)">']  # keeps the sliding cover inside the pill on light pages
    style = [f"@keyframes show{{0%{{opacity:1}}{100 / n - 1:.1f}%{{opacity:1}}{100 / n:.1f}%,100%{{opacity:0}}}}"]
    for i, p in enumerate(phrases):
        est = len(p) * 11.2  # ~avg glyph width of 22px semibold sans
        x = (W - est) / 2
        style.append(f".p{i}{{opacity:0;animation:show {n * slot}s {i * slot}s infinite}}"
                     f".c{i}{{animation:t{i} {n * slot}s steps({len(p)}) {i * slot}s infinite}}"
                     f"@keyframes t{i}{{0%{{transform:translateX(0)}}{40 / n:.1f}%,100%{{transform:translateX({est + 8:.0f}px)}}}}")
        line = text(x, 36, p, 22, color="violet" if i != 1 else "cyan", weight=600)
        line = line.replace("<text ", f'<text textLength="{est:.0f}" lengthAdjust="spacing" ', 1)  # cursor lands on the last glyph
        body.append(f'<g class="p{i}">{line}'
                    f'<g class="c{i}"><rect x="{x - 2:.0f}" y="10" width="{est + 30:.0f}" height="36" fill="{T["bg"]}"/>'
                    f'<rect x="{x - 2:.0f}" y="14" width="2.5" height="28" fill="{T["ink"]}"/></g></g>')
    body.append("</g>")
    # static fallback under reduced motion: first phrase fully shown
    style.append("@media (prefers-reduced-motion:reduce){.p0{opacity:1}.c0 rect{display:none}}")
    return svg(W, H, "Machine learning for wearable sensing. Sleep staging from a wristband. "
               "Data-heavy software for local businesses.", body, "".join(style), frame=False)


# ---------------------------------------------------------------- sleeping moon mascot
def moon():
    W = H = 260
    rnd = random.Random(5)
    body = [f'<circle cx="130" cy="130" r="124" fill="{T["panel"]}" stroke="{T["rule"]}"/>']
    for _ in range(18):
        body.append(f'<circle cx="{rnd.uniform(40, 220):.0f}" cy="{rnd.uniform(30, 120):.0f}" r="{rnd.uniform(.6, 1.6):.1f}" fill="#fff" opacity=".6"/>')
    body += ['<g class="bob">',
             f'<circle cx="122" cy="146" r="78" fill="{T["violet"]}" opacity=".25" filter="url(#glow)"/>',
             '<circle cx="122" cy="146" r="68" fill="#EDE9FE"/>',
             '<circle cx="92" cy="114" r="9" fill="#DDD6FE"/><circle cx="152" cy="182" r="7" fill="#DDD6FE"/>'
             '<circle cx="160" cy="118" r="4" fill="#DDD6FE"/>',
             '<path d="M94,146 q11,9 22,0 M130,146 q11,9 22,0" stroke="#3B2F63" stroke-width="3.2" fill="none" stroke-linecap="round"/>',
             f'<ellipse cx="92" cy="166" rx="9" ry="5" fill="{T["pink"]}" opacity=".55"/>'
             f'<ellipse cx="154" cy="166" rx="9" ry="5" fill="{T["pink"]}" opacity=".55"/>',
             '<path d="M116,172 q7,5 14,0" stroke="#3B2F63" stroke-width="2.6" fill="none" stroke-linecap="round"/>',
             '</g>']
    for i, (x, y, s) in enumerate([(188, 98, 16), (204, 74, 21), (222, 48, 26)]):
        body.append(f'<g class="z" style="animation-delay:{i * 0.9}s">{text(x, y, "z" if i == 0 else "Z", s, SANS, "cyan", weight=700)}</g>')
    style = (".bob{animation:bob 3.2s ease-in-out infinite alternate}@keyframes bob{to{transform:translateY(5px)}}"
             ".z{animation:z 2.7s ease-in infinite}@keyframes z{0%{opacity:0;transform:translateY(8px)}"
             "30%{opacity:1}100%{opacity:0;transform:translateY(-10px)}}")
    return svg(W, H, "A sleeping moon, original mascot", body, style, frame=False)


def sun(phase, elev, morning):
    """Sun mascot: yawning at sunrise, wide awake by day, eyes closed and content at sunset."""
    W = H = 260
    top, mid = palette(elev, morning)[:2]
    face = mix("#FFA24C", "#FFD54A", elev / 0.5)
    ink = "#5A2E12"
    body = [f'<defs><linearGradient id="bk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/>'
            f'<stop offset="1" stop-color="{mid}"/></linearGradient></defs>',
            f'<circle cx="130" cy="130" r="124" fill="url(#bk)" stroke="{T["rule"]}"/>',
            '<g class="spin">']
    for k in range(12):
        a = math.radians(k * 30)
        x1, y1 = 130 + 84 * math.cos(a), 140 + 84 * math.sin(a)
        x2, y2 = 130 + (104 if k % 2 else 96) * math.cos(a), 140 + (104 if k % 2 else 96) * math.sin(a)
        body.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{face}" stroke-width="7" stroke-linecap="round"/>')
    body += ['</g><g class="bob">',
             f'<circle cx="130" cy="140" r="74" fill="{face}" opacity=".35" filter="url(#glow)"/>',
             f'<circle cx="130" cy="140" r="66" fill="{face}"/>',
             f'<ellipse cx="98" cy="160" rx="10" ry="6" fill="{T["pink"]}" opacity=".6"/>'
             f'<ellipse cx="162" cy="160" rx="10" ry="6" fill="{T["pink"]}" opacity=".6"/>']
    if phase == "sunrise":  # half-open, yawning
        body += [f'<path d="M98,134 h20 M142,134 h20" stroke="{ink}" stroke-width="3.4" stroke-linecap="round"/>',
                 f'<ellipse cx="130" cy="168" rx="8" ry="10" fill="{ink}"/>']
    elif phase == "sunset":  # eyes closed, content
        body += [f'<path d="M98,138 q10,-10 20,0 M142,138 q10,-10 20,0" stroke="{ink}" stroke-width="3.4" fill="none" stroke-linecap="round"/>',
                 f'<path d="M116,162 q14,12 28,0" stroke="{ink}" stroke-width="3" fill="none" stroke-linecap="round"/>']
    else:  # awake
        body += [f'<circle cx="108" cy="134" r="7" fill="{ink}"/><circle cx="152" cy="134" r="7" fill="{ink}"/>',
                 '<circle cx="110" cy="131" r="2.4" fill="#fff"/><circle cx="154" cy="131" r="2.4" fill="#fff"/>',
                 f'<path d="M110,158 q20,20 40,0" stroke="{ink}" stroke-width="3.4" fill="none" stroke-linecap="round"/>']
    body.append("</g>")
    style = (".spin{transform-origin:130px 140px;animation:spin 40s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}"
             ".bob{animation:bob 3.2s ease-in-out infinite alternate}@keyframes bob{to{transform:translateY(4px)}}")
    return svg(W, H, f"A {'sleepy' if phase == 'sunrise' else 'content' if phase == 'sunset' else 'smiling'} sun, "
               "original mascot", body, style, frame=False)


def mascot(now=None, days=None):
    """Moon at night, sun by day; drowsy after 3 quiet days, a sparkle on days with a push."""
    now = now or datetime.now(DHAKA)
    p, elev, phase, morning = sky_state(now)
    active = [d for d, c in (days or {}).items() if c]
    idle = (now.date() - max(active)).days if active else 0
    out = moon() if phase == "night" else sun("sunrise" if idle >= 3 and phase != "sunset" else phase, elev, morning)
    if active and max(active) == now.date():
        out = out.replace("</svg>", '<style>.sp{animation:sp 2.4s ease-in-out infinite}@keyframes sp{50%{opacity:.25}}</style>'
                          f'<path class="sp" d="M44,34 L49,47 L62,52 L49,57 L44,70 L39,57 L26,52 L39,47 Z" fill="{T["cyan"]}" '
                          'filter="url(#glow)"/></svg>')
    return out


# ---------------------------------------------------------------- research figure
def research():
    W, H = 1200, 540
    body = [text(40, 62, "Undergraduate thesis · wearable sleep staging", 13, MONO, "violet"),
            text(38, 112, "TCSeq-Net", 44, weight=700)]
    y = 140
    for line in wrap("Sleep staging from a wristband. Wrist accelerometry and heart rate go in; Wake, Light, Deep "
                     "or REM comes out for every 30-second epoch, together with how sure the model is.", 62):
        y += 26
        body.append(text(40, y, line, 17))
    body.append(f'<line x1="40" y1="{y+30}" x2="580" y2="{y+30}" stroke="{T["rule"]}"/>')
    stats = [("0.628", "macro-F1 over 43 subjects, subject-wise 5-fold CV", "ink"),
             ("+0.021", "over a time-aware CNN+TCN, p = 0.002", "violet"),
             ("66.6%", "accuracy when the 30% least certain epochs are deferred (from 61.0%)", "cyan")]
    for i, (num, lab, col) in enumerate(stats):
        x = 40 + i * 185
        body.append(text(x - 2, y + 96, num, 44, color=col, weight=700))
        for j, line in enumerate(wrap(lab, 21)):
            body.append(text(x, y + 126 + j * 19, line, 13, MONO, "muted"))
    body.append(f'<line x1="40" y1="{H-70}" x2="580" y2="{H-70}" stroke="{T["rule"]}"/>')
    body.append(text(40, H - 42, "PyTorch · NumPy · pandas · SciPy · scikit-learn", 13, MONO, "muted"))
    body.append(text(580, H - 42, "BIDSleep", 13, MONO, "muted", "end"))
    L, R, FW, HW = 640, 1160, 520, 245
    body.append(text(L, 40, "Architecture", 12, MONO, "muted"))
    body += [box(L, 56, HW, 44, "Wrist accelerometry"), box(R - HW, 56, HW, 44, "Heart rate (PPG)"),
             arrow(L + HW / 2, 100, L + HW / 2, 130), arrow(R - HW / 2, 100, R - HW / 2, 130),
             box(L, 132, HW, 50, "Residual 1D CNN", "per 30-s epoch"),
             box(R - HW, 132, HW, 50, "Residual 1D CNN", "per 30-s epoch"),
             arrow(L + HW / 2, 182, L + HW / 2, 212), arrow(R - HW / 2, 182, R - HW / 2, 212),
             box(L, 214, FW, 54, "Cross-modal attention", "learned softmax gate · circadian Fourier time"),
             arrow(L + FW / 2, 268, L + FW / 2, 298),
             box(L, 300, FW, 54, "Bi-GRU + Transformer", "60-minute context"),
             arrow(L + FW / 2, 354, L + FW / 2, 384),
             box(L, 386, FW, 54, "Evidential Dirichlet head", "a stage and a confidence", hl=True),
             arrow(L + HW / 2, 440, L + HW / 2, 470), arrow(R - HW / 2, 440, R - HW / 2, 470),
             box(L, 472, HW, 44, "Stage  W · L · D · REM"), box(R - HW, 472, HW, 44, "Unsure → defer to review")]
    return svg(W, H, "TCSeq-Net: wrist sleep staging, macro-F1 0.628 on BIDSleep, architecture diagram", body)


# ---------------------------------------------------------------- project cards
def project(H, kicker, title, body_text, facts, stack, nodes):
    W = 580
    body = [f'<rect x="1" y="3" width="{W-2}" height="148" rx="12" fill="{T["panel"]}"/>',
            f'<rect x="1" y="140" width="{W-2}" height="11" fill="{T["panel"]}"/>',
            f'<line x1="0" y1="151" x2="{W}" y2="151" stroke="{T["rule"]}"/>',
            text(22, 34, "How it works", 12, MONO, "muted")]
    nw, gap = 124, 14
    for i, (lab, sub) in enumerate(nodes):
        x = 22 + i * (nw + gap)
        body.append(box(x, 48, nw, 58, lab, sub, hl=(i == len(nodes) - 1)))
        if i:
            body.append(arrow(x - gap, 77, x - 2, 77))
    body += [text(30, 190, kicker, 12, MONO, "violet"), text(29, 224, title, 27, weight=700)]
    y = 236
    for line in wrap(body_text, 66):
        y += 23
        body.append(text(30, y, line, 15.5))
    y += 10
    for f in facts:
        y += 22
        body.append(f'<circle cx="34" cy="{y-5}" r="3" fill="{T["cyan"]}"/>')
        body.append(text(46, y, f, 14, color="muted"))
    body.append(f'<line x1="30" y1="{H-54}" x2="{W-30}" y2="{H-54}" stroke="{T["rule"]}"/>')
    body.append(text(30, H - 26, stack, 13, MONO, "muted"))
    return svg(W, H, f"{title}: {body_text}", body), y


PROJECTS = {
    "card-mis": dict(
        kicker="Product · MVP, moving to customer pilots", title="MIS Platform",
        body_text="Reporting layer for multi-branch businesses in Bangladesh. Branches send daily files by web, "
                  "email or Tally; the platform checks them and builds approved reports, KPIs and alerts.",
        facts=["Tenant isolation with Postgres row-level security", "TOTP two-factor sign-in, tamper-evident audit log",
               "Per-branch column mapping, row-level validation", "Bangla and English interface"],
        stack="FastAPI · PostgreSQL · React · TypeScript · Docker",
        nodes=[("Branch files", "web, email, Tally"), ("Validate", "types · ranges"),
               ("Approve", "MIS review"), ("Report", "KPIs · alerts")]),
    "card-starbase": dict(
        kicker="Product · computer vision", title="Starbase Vision Attendance",
        body_text="Face-recognition attendance for four businesses in Dhaka. A camera worker matches faces "
                  "against stored embeddings and syncs attendance events to the company ERP.",
        facts=["InsightFace embeddings searched with pgvector", "Borderline matches routed to an HR review queue",
               "Runs on a laptop CPU and webcam; GPU optional", "FastAPI service with an ERP webhook sync worker"],
        stack="InsightFace · pgvector · FastAPI · Redis · React",
        nodes=[("Camera", "webcam worker"), ("Embed", "InsightFace"),
               ("Match", "pgvector"), ("Sync", "ERP · HR review")]),
}


# ---------------------------------------------------------------- real GitHub data
def fetch(url, raw=False):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "profile-assets"})) as r:
        data = r.read().decode("utf-8")
    return data if raw else json.loads(data)


def contributions():
    # shortcut: scrapes the public contributions page; switch to the GraphQL API if GitHub changes its markup
    h = fetch(f"https://github.com/users/{USER}/contributions", raw=True)
    ids = {i: d for d, i in re.findall(r'data-date="([\d-]+)" id="(contribution-day-component-[\d-]+)"', h)}
    days = {}
    for i, tip in re.findall(r'for="(contribution-day-component-[\d-]+)"[^>]*>([^<]*)</tool-tip>', h):
        m = re.match(r"(\d+) contribution", tip)
        days[date.fromisoformat(ids[i])] = int(m.group(1)) if m else 0
    assert len(days) > 300, "contribution markup changed"
    return dict(sorted(days.items()))


def streak(days):
    d = max(days)
    if not days[d]:
        d -= timedelta(1)  # today may simply not have activity yet
    n, end = 0, d
    while days.get(d, 0):
        n, d = n + 1, d - timedelta(1)
    return n, d + timedelta(1), end


def languages_data():
    totals, repos = {}, 0
    for repo in fetch(f"https://api.github.com/users/{USER}/repos?per_page=100"):
        if repo["fork"]:
            continue
        repos += 1
        for lang, n in fetch(repo["languages_url"]).items():
            totals[lang] = totals.get(lang, 0) + n
    return sorted(totals.items(), key=lambda kv: -kv[1]), repos


def stats_card(days, repos, langs):
    W, H = 580, 300
    n, start, end = streak(days)
    busiest = max(days, key=days.get)
    total = sum(n for _, n in langs)
    rows = [("Contributions, last 12 months", str(sum(days.values())), "violet"),
            ("Own public repositories", str(repos), "cyan"),
            ("Busiest day", f"{busiest:%b %d} · {days[busiest]}", "pink"),
            ("Top language", f"{langs[0][0]} {100 * langs[0][1] / total:.0f}%", "amber")]
    body = [text(30, 50, "GitHub stats", 20, weight=700), text(30, 72, f"@{USER}", 12, MONO, "muted")]
    for i, (lab, val, col) in enumerate(rows):
        y = 118 + i * 42
        body += [f'<circle cx="36" cy="{y-5}" r="5" fill="{T[col]}"/>', text(52, y, lab, 15, color="muted"),
                 text(372, y, val, 15, anchor="end", weight=700)]
    cx, cy, r = 470, 158, 62
    body += [f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{T["rule"]}" stroke-width="10"/>',
             f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="url(#edge)" stroke-width="10" stroke-linecap="round" '
             f'pathLength="7" stroke-dasharray="{min(n, 7)} 7" transform="rotate(-90 {cx} {cy})" filter="url(#glow)"/>',
             text(cx, cy + 14, str(n), 42, anchor="middle", weight=700),
             text(cx, cy + r + 34, "day streak", 13, MONO, "violet", "middle"),
             text(cx, cy + r + 54, f"{start:%b %d} – {end:%b %d}" if n else "start one today", 12, MONO, "muted", "middle")]
    return svg(W, H, f"GitHub stats: {rows[0][1]} contributions in 12 months, {repos} public repositories, "
               f"{n}-day streak", body)


def languages_card(langs):
    W, H = 580, 300
    total = sum(n for _, n in langs)
    top = langs[:4] + ([("Other", sum(n for _, n in langs[4:]))] if len(langs) > 4 else [])
    colors = [T["violet"], T["cyan"], T["pink"], T["amber"], T["muted"]]
    body = [text(30, 50, "Most used languages", 20, weight=700),
            text(30, 72, f"by bytes · public repos · {date.today():%b %Y}", 12, MONO, "muted")]
    x = 30
    for (name, n), c in zip(top, colors):
        seg = 520 * n / total
        body.append(f'<rect x="{x:.1f}" y="94" width="{max(seg - 2, 2):.1f}" height="10" rx="3" fill="{c}"/>')
        x += seg
    for i, ((name, n), c) in enumerate(zip(top, colors)):
        y = 142 + i * 32
        pct = 100 * n / total
        body += [f'<circle cx="36" cy="{y-5}" r="5" fill="{c}"/>', text(52, y, name, 15),
                 f'<rect x="200" y="{y-10}" width="280" height="6" rx="3" fill="{T["panel2"]}"/>',
                 f'<rect x="200" y="{y-10}" width="{max(280 * pct / 100, 3):.1f}" height="6" rx="3" fill="{c}"/>',
                 text(550, y, f"{pct:.1f}%", 14, MONO, "muted", "end")]
    return svg(W, H, "Languages by bytes: " + ", ".join(f"{n} {100 * b / total:.1f}%" for n, b in top), body)


def activity(days):
    W, H = 1200, 330
    x0, x1, y0, y1 = 70, 1160, 90, 270
    vals = list(days.values())
    top = max(max(vals), 4)
    top = top + (-top % 4)
    px = lambda i: x0 + i * (x1 - x0) / (len(vals) - 1)
    py = lambda v: y1 - v * (y1 - y0) / top
    body = [text(W / 2, 46, "Contribution graph", 20, anchor="middle", weight=700),
            text(W / 2, 68, f"last 12 months · {sum(vals)} contributions", 12, MONO, "muted", "middle")]
    for k in range(5):
        v = top * k / 4
        body += [f'<line x1="{x0}" y1="{py(v):.1f}" x2="{x1}" y2="{py(v):.1f}" stroke="{T["rule"]}" stroke-dasharray="3 5"/>',
                 text(x0 - 12, py(v) + 4, f"{v:.0f}", 11, MONO, "muted", "end")]
    for i, d in enumerate(days):
        if d.day == 1:
            body.append(text(px(i), y1 + 26, f"{d:%b}", 11, MONO, "muted", "middle"))
    line = " L".join(f"{px(i):.1f},{py(v):.1f}" for i, v in enumerate(vals))
    body += [f'<defs><linearGradient id="fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{T["violet"]}" '
             f'stop-opacity=".45"/><stop offset="1" stop-color="{T["violet"]}" stop-opacity="0"/></linearGradient></defs>',
             f'<path d="M{x0},{y1} L{line} L{x1},{y1} Z" fill="url(#fill)"/>',
             f'<path d="M{line}" fill="none" stroke="{T["violet"]}" stroke-width="2" stroke-linejoin="round" filter="url(#glow)"/>']
    for i, v in enumerate(vals):
        if v:
            body.append(f'<circle cx="{px(i):.1f}" cy="{py(v):.1f}" r="3.5" fill="{T["cyan"]}"/>')
    return svg(W, H, f"Daily contributions over the last 12 months, {sum(vals)} in total", body)


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit()
    try:
        live_days = contributions()
    except Exception as e:  # the sky still draws without the constellation
        print("contributions unavailable:", e)
        live_days = None
    (OUT / "banner.svg").write_text(banner(wx=(wx_now := weather()), days=live_days), encoding="utf-8")
    (OUT / "mascot.svg").write_text(mascot(days=live_days), encoding="utf-8")
    (OUT / "finding.svg").write_text(finding(), encoding="utf-8")
    shutil.copyfile(valley_photo(datetime.now(DHAKA)), OUT / "valley.jpg")
    live_wx = wx_now
    (OUT / "river.svg").write_text(river(wx=live_wx), encoding="utf-8")
    if live_days:
        (OUT / "skyline.svg").write_text(skyline(wx=live_wx, days=live_days), encoding="utf-8")
    if "--live" in sys.argv:
        sys.exit()
    days = contributions()
    langs, repos = languages_data()
    assert langs, "no language data from GitHub API"
    assets = {"divider": divider(), "timeline": timeline(), "tools": tools(), "typing": typing(), "moon": moon(), "card-tcseqnet": research(),
              "stats": stats_card(days, repos, langs), "languages": languages_card(langs), "activity": activity(days)}
    need = max(project(600, **c)[1] for c in PROJECTS.values()) + 84  # equal heights for the pair
    assets.update({name: project(need, **c)[0] for name, c in PROJECTS.items()})
    for name, content in assets.items():
        (OUT / f"{name}.svg").write_text(content, encoding="utf-8")
    print("ok", sum(days.values()), repos, streak(days), langs[:2])
