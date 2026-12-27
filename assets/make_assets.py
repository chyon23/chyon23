"""Builds the profile SVGs (light + dark). Run: python assets/make_assets.py  (needs network for the language bar)"""
import json
import urllib.request
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape as esc

OUT = Path(__file__).parent
USER = "chyon23"
THEMES = {
    "light": dict(bg="#F7F5F0", panel="#EFEBE3", ink="#17202B", muted="#5B6573", rule="#D9D2C5",
                  accent="#B4612F", soft="#2F5D62"),
    "dark":  dict(bg="#0F151C", panel="#151D26", ink="#E9E5DB", muted="#8E98A5", rule="#2A3542",
                  accent="#D98A52", soft="#7FB0AC"),
}
SERIF = "Georgia, 'Times New Roman', serif"
SANS = "'Segoe UI', -apple-system, Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Consolas, 'Liberation Mono', monospace"

# Stylised night of sleep: (minutes, stage). 0=Wake 1=REM 2=Light 3=Deep. Illustrative, not data.
NIGHT = [(12,0),(18,2),(34,3),(16,2),(10,1),(8,2),(30,3),(20,2),(18,1),(4,0),(26,2),(14,3),
         (22,2),(26,1),(30,2),(6,0),(24,2),(32,1),(22,2),(10,0)]


def text(x, y, s, t, size=14, font=SANS, color="ink", anchor="start"):
    return (f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{t[color]}" '
            f'text-anchor="{anchor}">{esc(s)}</text>')


def wrap(s, n):
    lines, cur = [], ""
    for word in s.split():
        if len(cur) + len(word) + 1 > n and cur:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return lines + [cur]


def svg(w, h, label, body, t, style=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{esc(label)}">\n<defs><marker id="arr" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" '
            f'markerHeight="7" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="{t["muted"]}"/></marker></defs>\n'
            f'{style}<rect x="0.5" y="0.5" width="{w-1}" height="{h-1}" rx="12" fill="{t["bg"]}" stroke="{t["rule"]}"/>\n'
            + "\n".join(body) + "\n</svg>")


def box(t, x, y, w, h, label, sub=None, hl=False):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="7" fill="{t["panel"]}" '
           f'stroke="{t["accent"] if hl else t["rule"]}" stroke-width="{1.5 if hl else 1}"/>']
    cy = y + h / 2
    if sub:
        out.append(text(x + w / 2, cy - 4, label, t, 15, anchor="middle"))
        out.append(text(x + w / 2, cy + 15, sub, t, 11.5, MONO, "accent" if hl else "muted", "middle"))
    else:
        out.append(text(x + w / 2, cy + 5, label, t, 15, anchor="middle"))
    return "\n".join(out)


def arrow(t, x1, y1, x2, y2):
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{t["muted"]}" stroke-width="1.2" marker-end="url(#arr)"/>'


# ---------------------------------------------------------------- hero
def hero(t):
    W, H = 1200, 470
    x0, y0, w, h = 150, 300, 986, 120
    lvl = lambda s: y0 + s * h / 3
    body = []
    for i in range(25):  # faint hour grid behind the night
        x = x0 + i * w / 24
        body.append(f'<line x1="{x:.1f}" y1="{y0-14}" x2="{x:.1f}" y2="{y0+h+8}" stroke="{t["rule"]}" stroke-opacity="0.45"/>')
    for i, name in enumerate(["Wake", "REM", "Light", "Deep"]):
        body.append(f'<line x1="{x0}" y1="{lvl(i)}" x2="{x0+w}" y2="{lvl(i)}" stroke="{t["rule"]}"/>')
        body.append(text(x0 - 16, lvl(i) + 4, name, t, 11, MONO, "muted", "end"))
    for i, hr in enumerate(["23:00", "01:00", "03:00", "05:00", "07:00"]):
        body.append(text(x0 + i * w / 4, y0 + h + 30, hr, t, 11, MONO, "muted", "middle"))
    total = sum(m for m, _ in NIGHT)
    x, pts, rem, prev = x0, [], [], None
    for m, s in NIGHT:
        x2 = x + m * w / total
        if prev is not None:  # low-confidence band at each stage change
            a, b = sorted((lvl(prev), lvl(s)))
            body.append(f'<rect class="u" x="{x-7:.1f}" y="{a}" width="14" height="{b-a}" fill="{t["accent"]}" fill-opacity="0.12"/>')
        pts += [(x, lvl(s)), (x2, lvl(s))]
        if s == 1:
            rem.append((x, x2, lvl(s)))
        x, prev = x2, s
    d = "M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    body.append(f'<path class="line" pathLength="1" d="{d}" fill="none" stroke="{t["ink"]}" stroke-width="1.8"/>')
    for a, b, y in rem:
        body.append(f'<line class="rem" x1="{a:.1f}" y1="{y}" x2="{b:.1f}" y2="{y}" stroke="{t["accent"]}" stroke-width="5"/>')
    body += [
        text(64, 72, f"github.com/{USER}", t, 14, MONO, "accent"),
        text(1136, 72, "Dhaka, Bangladesh", t, 13, MONO, "muted", "end"),
        text(60, 166, "Chyon Adhikary", t, 86, SERIF),
        text(64, 214, "Machine learning for wearable sensing, and software that turns", t, 22),
        text(64, 244, "messy business data into figures people can trust.", t, 22),
    ]
    # one-time draw-in; static under reduced motion
    style = ("<style>.line{stroke-dasharray:1;stroke-dashoffset:0;animation:d 2.6s ease-out both}"
             "@keyframes d{from{stroke-dashoffset:1}}.rem,.u{animation:f .8s ease-out 2.2s both}"
             "@keyframes f{from{opacity:0}}@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>\n")
    return svg(W, H, "Chyon Adhikary: machine learning for wearable sensing, and software for business data", body, t, style)


# ---------------------------------------------------------------- research figure
def research(t):
    W, H = 1200, 540
    body = [text(40, 62, "Undergraduate thesis · wearable sleep staging", t, 13, MONO, "accent"),
            text(38, 112, "TCSeq-Net", t, 44, SERIF)]
    y = 140
    for line in wrap("Sleep staging from a wristband. Wrist accelerometry and heart rate go in; Wake, Light, Deep "
                     "or REM comes out for every 30-second epoch, together with how sure the model is.", 62):
        y += 26
        body.append(text(40, y, line, t, 17))
    body.append(f'<line x1="40" y1="{y+30}" x2="580" y2="{y+30}" stroke="{t["rule"]}"/>')
    stats = [("0.628", "macro-F1 over 43 subjects, subject-wise 5-fold CV"),
             ("+0.021", "over a time-aware CNN+TCN, p = 0.002"),
             ("66.6%", "accuracy when the 30% least certain epochs are deferred (from 61.0%)")]
    for i, (num, lab) in enumerate(stats):
        x = 40 + i * 185
        body.append(text(x - 2, y + 96, num, t, 46, SERIF, "accent" if i == 2 else "ink"))
        for j, line in enumerate(wrap(lab, 21)):
            body.append(text(x, y + 126 + j * 19, line, t, 13, MONO, "muted"))
    body.append(f'<line x1="40" y1="{H-70}" x2="580" y2="{H-70}" stroke="{t["rule"]}"/>')
    body.append(text(40, H - 42, "PyTorch · NumPy · pandas · SciPy · scikit-learn", t, 13, MONO, "muted"))
    body.append(text(580, H - 42, "BIDSleep", t, 13, MONO, "muted", "end"))
    # architecture, top to bottom
    L, R, FW, HW = 640, 1160, 520, 245
    body.append(text(L, 40, "Architecture", t, 12, MONO, "muted"))
    body += [box(t, L, 56, HW, 44, "Wrist accelerometry"), box(t, R - HW, 56, HW, 44, "Heart rate (PPG)"),
             arrow(t, L + HW / 2, 100, L + HW / 2, 130), arrow(t, R - HW / 2, 100, R - HW / 2, 130),
             box(t, L, 132, HW, 50, "Residual 1D CNN", "per 30-s epoch"),
             box(t, R - HW, 132, HW, 50, "Residual 1D CNN", "per 30-s epoch"),
             arrow(t, L + HW / 2, 182, L + HW / 2, 212), arrow(t, R - HW / 2, 182, R - HW / 2, 212),
             box(t, L, 214, FW, 54, "Cross-modal attention", "learned softmax gate · circadian Fourier time"),
             arrow(t, L + FW / 2, 268, L + FW / 2, 298),
             box(t, L, 300, FW, 54, "Bi-GRU + Transformer", "60-minute context"),
             arrow(t, L + FW / 2, 354, L + FW / 2, 384),
             box(t, L, 386, FW, 54, "Evidential Dirichlet head", "a stage and a confidence", hl=True),
             arrow(t, L + HW / 2, 440, L + HW / 2, 470), arrow(t, R - HW / 2, 440, R - HW / 2, 470),
             box(t, L, 472, HW, 44, "Stage  W · L · D · REM"), box(t, R - HW, 472, HW, 44, "Unsure → defer to review")]
    return svg(W, H, "TCSeq-Net: wrist sleep staging, macro-F1 0.628 on BIDSleep, architecture diagram", body, t)


# ---------------------------------------------------------------- project cards
def project(t, H, kicker, title, body_text, facts, stack, nodes):
    W = 580
    body = [f'<rect x="1" y="1" width="{W-2}" height="150" rx="11" fill="{t["panel"]}"/>',
            f'<rect x="1" y="140" width="{W-2}" height="11" fill="{t["panel"]}"/>',
            f'<line x1="0" y1="151" x2="{W}" y2="151" stroke="{t["rule"]}"/>',
            text(22, 34, "How it works", t, 12, MONO, "muted")]
    nw, gap = 124, 14
    for i, (lab, sub) in enumerate(nodes):
        x = 22 + i * (nw + gap)
        body.append(box(t, x, 48, nw, 58, lab, sub, hl=(i == len(nodes) - 1)))
        if i:
            body.append(arrow(t, x - gap, 77, x - 2, 77))
    body += [text(30, 190, kicker, t, 12, MONO, "accent"), text(29, 224, title, t, 28, SERIF)]
    y = 236
    for line in wrap(body_text, 66):
        y += 23
        body.append(text(30, y, line, t, 15.5))
    y += 10
    for f in facts:
        y += 22
        body.append(f'<rect x="30" y="{y-6}" width="7" height="2" fill="{t["soft"]}"/>')
        body.append(text(46, y, f, t, 14, color="muted"))
    body.append(f'<line x1="30" y1="{H-54}" x2="{W-30}" y2="{H-54}" stroke="{t["rule"]}"/>')
    body.append(text(30, H - 26, stack, t, 13, MONO, "muted"))
    return svg(W, H, f"{title}: {body_text}", body, t), y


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


# ---------------------------------------------------------------- languages (real data)
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "profile-assets"})) as r:
        return json.load(r)


def language_totals():
    totals = {}
    for repo in get(f"https://api.github.com/users/{USER}/repos?per_page=100"):
        if repo["fork"]:
            continue
        for lang, n in get(repo["languages_url"]).items():
            totals[lang] = totals.get(lang, 0) + n
    return sorted(totals.items(), key=lambda kv: -kv[1])


def languages(t, langs):
    W, H = 1200, 150
    total = sum(n for _, n in langs)
    top = langs[:4] + ([("Other", sum(n for _, n in langs[4:]))] if len(langs) > 4 else [])
    colors = [t["accent"], t["soft"], t["ink"], t["muted"], t["rule"]]
    body = [text(40, 46, "Code in my public repositories, by bytes", t, 13, MONO, "muted"),
            text(1160, 46, f"GitHub API · {date.today():%b %Y}", t, 13, MONO, "muted", "end")]
    x, bw = 40, 1120
    for (name, n), c in zip(top, colors):
        seg = bw * n / total
        body.append(f'<rect x="{x:.1f}" y="66" width="{max(seg - 2, 2):.1f}" height="14" fill="{c}"/>')
        x += seg
    lx = 40
    for (name, n), c in zip(top, colors):
        label = f"{name}  {100 * n / total:.1f}%"
        body.append(f'<rect x="{lx}" y="104" width="10" height="10" fill="{c}"/>')
        body.append(text(lx + 18, 114, label, t, 13, MONO))
        lx += 34 + len(label) * 8
    return svg(W, H, "Language share across public repositories: " +
               ", ".join(f"{n} {100 * b / total:.1f}%" for n, b in top), body, t)


if __name__ == "__main__":
    langs = language_totals()
    assert langs, "no language data from GitHub API"
    for theme, t in THEMES.items():
        (OUT / f"banner-{theme}.svg").write_text(hero(t), encoding="utf-8")
        (OUT / f"card-tcseqnet-{theme}.svg").write_text(research(t), encoding="utf-8")
        (OUT / f"languages-{theme}.svg").write_text(languages(t, langs), encoding="utf-8")
        need = max(project(t, 600, **c)[1] for c in PROJECTS.values()) + 84  # equal heights for the pair
        for name, c in PROJECTS.items():
            (OUT / f"{name}-{theme}.svg").write_text(project(t, need, **c)[0], encoding="utf-8")
    print("ok", langs)
