"""Draw the README images as light and dark SVGs: python tools/readme_images.py

Writes docs/images/{hero,how-it-works,alert-routing}-{light,dark}.svg. Standard library only.
Edit the text here, never the SVGs, so both themes stay in step.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parents[1] / "docs" / "images"
SANS = "Inter,'Segoe UI','Helvetica Neue',Helvetica,Arial,sans-serif"
MONO = "Menlo,Consolas,'DejaVu Sans Mono',monospace"

THEMES = {
    "light": {
        "bg": "#ffffff",
        "fg": "#0f172a",
        "muted": "#475569",
        "card": "#f8fafc",
        "line": "#cbd5e1",
        "accent": "#0f766e",
        "accent_bg": "#e6f6f4",
        "amber": "#b45309",
        "amber_bg": "#fff4e5",
        "red": "#b91c1c",
        "red_bg": "#fdecec",
        "blue": "#1d4ed8",
        "blue_bg": "#e8efff",
        "grey": "#64748b",
        "grey_bg": "#f1f5f9",
        "panel": "#ffffff",
        "chip": "#f8fafc",
    },
    "dark": {
        "bg": "#0d1117",
        "fg": "#f1f5f9",
        "muted": "#b6c2d4",
        "card": "#161b22",
        "line": "#3b4655",
        "accent": "#2dd4bf",
        "accent_bg": "#0b2a28",
        "amber": "#fbbf24",
        "amber_bg": "#2a1d08",
        "red": "#f87171",
        "red_bg": "#3a1414",
        "blue": "#60a5fa",
        "blue_bg": "#10203d",
        "grey": "#94a3b8",
        "grey_bg": "#1c232d",
        "panel": "#0f141b",
        "chip": "#161b22",
    },
}


def text(x, y, s, size, fill, weight=None, anchor=None, mono=False, extra=""):
    attrs = f'x="{x}" y="{y}" font-size="{size}" fill="{fill}"'
    if weight:
        attrs += f' font-weight="{weight}"'
    if anchor:
        attrs += f' text-anchor="{anchor}"'
    if mono:
        attrs += f' font-family="{MONO}"'
    return f"<text {attrs}{extra}>{s}</text>"


def rect(x, y, w, h, fill, stroke=None, rx=12, sw=2, dash=None):
    s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}"'
    if stroke:
        s += f' stroke="{stroke}" stroke-width="{sw}"'
    if dash:
        s += f' stroke-dasharray="{dash}"'
    return s + "/>"


# CSS animations play inside an SVG shown as an image on GitHub (no script needed). Every element's
# resting state is its final state, so a viewer with reduced motion, or one that ignores CSS
# animation, sees the finished picture.
STYLE = """
.up{animation:up .6s cubic-bezier(.2,.7,.2,1) both}
.fade{animation:fade .8s ease-out both}
.grow{transform-box:fill-box;transform-origin:left center;animation:grow 1s cubic-bezier(.2,.7,.2,1) both}
.flow{stroke-dasharray:10 8;animation:flow 1.2s linear infinite}
.pulse{transform-box:fill-box;transform-origin:center;animation:pulse 2.4s ease-in-out infinite}
.blink{animation:blink 1.1s steps(1) infinite}
@keyframes up{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:none}}
@keyframes fade{from{opacity:0}to{opacity:1}}
@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@keyframes flow{to{stroke-dashoffset:-18}}
@keyframes pulse{0%,100%{transform:scale(1)}50%{transform:scale(1.06)}}
@keyframes blink{50%{opacity:0}}
@media (prefers-reduced-motion: reduce){*{animation:none!important}}
"""


def g(cls, items, delay=0.0, style=""):
    """Group items under an animation class, starting after `delay` seconds."""
    st = f"animation-delay:{delay:.2f}s;{style}" if delay or style else ""
    return f'<g class="{cls}"' + (f' style="{st}"' if st else "") + ">" + "".join(items) + "</g>"


def svg(w, h, label, body, bg, extra_style=""):
    lab = escape(label)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-label="{lab}"><title>{lab}</title><style>{STYLE}{extra_style}</style>'
        f'<rect width="{w}" height="{h}" fill="{bg}"/>'
        f'<g font-family="{SANS}">{"".join(body)}</g></svg>\n'
    )


def chip_row(x, y, labels, t, size=21, h=40, pad=18, gap=8):
    out = []
    for lab in labels:
        w = int(len(lab) * size * 0.56) + 2 * pad
        out.append(rect(x, y, w, h, t["chip"], t["line"], rx=8))
        out.append(text(x + w / 2, y + 27, escape(lab), size, t["fg"], anchor="middle"))
        x += w + gap
    return out


def still(cls, items, delay=0.0, style=""):
    """The hero is shown complete from the first frame: only its live parts move."""
    return g(cls, items) if cls == "pulse" else "".join(items)


# The needle sways around its reading and the value arc follows it: 1.8 degrees is 1% of the arc.
SWAY = [(0, 0.0), (20, -9.0), (45, 5.0), (70, -3.5), (100, 0.0)]


def gauge(cx, cy, r, frac, t, width=18):
    """Semicircle gauge: track, value arc and needle. The arc and needle move together, forever."""
    import math

    def pt(a):
        return cx + r * math.cos(a), cy - r * math.sin(a)

    x0, y0 = pt(math.pi)
    x1, y1 = pt(0)
    a = math.pi * (1 - frac)
    nx, ny = cx + (r - 26) * math.cos(a), cy - (r - 26) * math.sin(a)
    arc = f"M{x0:.1f} {y0:.1f} A{r} {r} 0 0 1 {x1:.1f} {y1:.1f}"
    return [
        f'<path d="{arc}" fill="none" stroke="{t["grey_bg"]}" stroke-width="{width}" stroke-linecap="round"/>',
        f'<path class="arc" pathLength="100" stroke-dasharray="{frac * 100:.1f} 200" d="{arc}" '
        f'fill="none" stroke="{t["accent"]}" stroke-width="{width}" stroke-linecap="round"/>',
        f'<g class="needle" style="transform-origin:{cx}px {cy}px">'
        f'<line x1="{cx}" y1="{cy}" x2="{nx:.1f}" y2="{ny:.1f}" stroke="{t["amber"]}" stroke-width="5" stroke-linecap="round"/></g>',
        f'<circle cx="{cx}" cy="{cy}" r="9" fill="{t["amber"]}"/>',
    ]


def live_style(frac, spark_w):
    needle = "".join(f"{p}%{{transform:rotate({d}deg)}}" for p, d in SWAY)
    arc = "".join(f"{p}%{{stroke-dasharray:{frac * 100 + d / 1.8:.1f} 200}}" for p, d in SWAY)
    return (
        ".needle{animation:needle 7s ease-in-out infinite}"
        ".arc{animation:arc 7s ease-in-out infinite}"
        ".scroll{animation:scroll 9s linear infinite}"
        f"@keyframes needle{{{needle}}}@keyframes arc{{{arc}}}"
        f"@keyframes scroll{{to{{transform:translateX(-{spark_w}px)}}}}"
    )


def spark(x, y, w, h, pts, color, threshold=None, tcolor=None, clip="s"):
    """A live graph: the line repeats once past the right edge and scrolls left, clipped to the panel."""
    step = w / len(pts)
    loop = pts + pts + pts[:1]
    d = " ".join(f"{'M' if i == 0 else 'L'}{x + i * step:.1f} {y + h - p * h:.1f}" for i, p in enumerate(loop))
    out = [f'<clipPath id="{clip}"><rect x="{x}" y="{y - 4}" width="{w}" height="{h + 8}"/></clipPath>']
    if threshold is not None:
        ty = y + h - threshold * h
        out.append(f'<line x1="{x}" y1="{ty:.1f}" x2="{x + w}" y2="{ty:.1f}" stroke="{tcolor}" stroke-width="2" stroke-dasharray="6 5"/>')
    out.append(
        f'<g clip-path="url(#{clip})"><path class="scroll" d="{d}" fill="none" stroke="{color}" '
        f'stroke-width="3" stroke-linejoin="round"/></g>'
    )
    return out


def hero(t):
    b = []
    b.append(
        still(
            "fade",
            [
                rect(40, 60, 330, 54, t["accent_bg"], t["accent"], rx=27),
                text(205, 97, "/gaugeloom:design", 28, t["accent"], anchor="middle", mono=True),
                f'<rect class="blink" x="352" y="74" width="3" height="28" fill="{t["accent"]}"/>',
            ],
        )
    )
    b.append(
        still("up", [text(36, 236, f'gauge<tspan fill="{t["accent"]}">loom</tspan>', 112, t["fg"], 800, extra=' letter-spacing="-4"')], 0.1)
    )
    b.append(
        still(
            "up",
            [
                text(40, 300 + 42 * i, line, 34, t["fg"], 700)
                for i, line in enumerate(["AWS alerts and dashboards,", "designed from your", "infrastructure code"])
            ],
            0.25,
        )
    )
    sub = ["A Claude Code plugin. It asks only what", "the code cannot tell it, and every alert", "comes with a reason and a first action."]
    b.append(still("up", [text(40, 444 + 34 * i, line, 24, t["muted"]) for i, line in enumerate(sub)], 0.4))
    chips = chip_row(40, 562, ["Terraform", "OpenTofu", "Terragrunt", "CloudFormation", "CDK"], t, size=20)
    for k in range(0, len(chips), 2):
        b.append(still("up", chips[k : k + 2], 0.55 + 0.08 * (k // 2)))

    # IaC card -> dashboard mock
    card = [rect(660, 210, 196, 196, t["card"], t["line"], rx=14), text(678, 252, "plan.json", 22, t["fg"], 700, mono=True)]
    card += [
        text(678, 290 + 32 * i, f, 17, t["muted"], mono=True)
        for i, f in enumerate(["aws_lb", "aws_ecs_service", "aws_db_instance", "aws_sqs_queue"])
    ]
    b.append(still("up", card, 0.5))
    b.append(f'<path class="flow" d="M856 308 H894" fill="none" stroke="{t["amber"]}" stroke-width="4"/>')
    b.append(f'<path d="M884 298 L898 308 L884 318" fill="none" stroke="{t["amber"]}" stroke-width="4"/>')

    frame = [
        rect(900, 30, 470, 580, t["panel"], t["accent"], rx=16, sw=3),
        rect(914, 12, 238, 30, t["bg"], rx=0),
        text(924, 37, "Dashboard: prod", 24, t["accent"], 700),
    ]
    b.append(still("fade", frame, 0.7))
    slo = [rect(924, 64, 210, 190, t["card"], t["line"]), text(940, 94, "Checkout SLO", 18, t["muted"], 600)]
    b.append(still("up", slo, 0.9))
    b += gauge(1029, 206, 70, 0.82, t)
    b.append(still("fade", [text(1029, 242, "99.9%", 22, t["fg"], 800, anchor="middle")], 2.2))
    b.append(still("up", [rect(1146, 64, 210, 88, t["card"], t["line"]), text(1160, 90, "p99 latency", 17, t["muted"], 600)], 1.0))
    b += spark(1160, 102, 182, 38, [0.3, 0.35, 0.28, 0.4, 0.38, 0.5, 0.42, 0.45, 0.4, 0.36], t["blue"], 0.8, t["red"], clip="lat")
    b.append(still("up", [rect(1146, 166, 210, 88, t["card"], t["line"]), text(1160, 192, "Queue age", 17, t["muted"], 600)], 1.1))
    b += spark(1160, 204, 182, 38, [0.2, 0.22, 0.2, 0.25, 0.3, 0.28, 0.6, 0.75, 0.5, 0.3], t["amber"], 0.7, t["red"], clip="age")
    rows = [
        ("PAGE", "Checkout burn rate 14.4x", "red"),
        ("PAGE", "No healthy targets", "red"),
        ("TICKET", "Queue older than 5 min", "amber"),
        ("TICKET", "RDS storage under 10%", "amber"),
        ("BOARD", "ECS CPU (no alert)", "grey"),
    ]
    y = 280
    for i, (sev, label, c) in enumerate(rows):
        badge = [rect(936, y + 9, 86, 28, t[c + "_bg"], t[c], rx=14, sw=1.5), text(979, y + 29, sev, 15, t[c], 800, anchor="middle")]
        row = [rect(924, y, 432, 46, t["card"], t["line"], rx=10)]
        row.append(still("pulse", badge) if i == 0 else "".join(badge))
        row.append(text(1036, y + 30, escape(label), 19, t["fg"]))
        b.append(still("up", row, 1.6 + 0.15 * i))
        y += 54
    b.append(still("fade", [text(924, 588, "Alert budget", 19, t["muted"]), rect(1050, 574, 230, 16, t["grey_bg"], rx=8)], 2.3))
    b.append(still("grow", [rect(1050, 574, 184, 16, t["accent"], rx=8)], 2.4))
    b.append(still("fade", [text(1356, 589, "12 / 15", 19, t["fg"], 700, anchor="end")], 3.0))
    return svg(1400, 640, "gaugeloom designs AWS alerts and dashboards from your infrastructure code", b, t["bg"], live_style(0.82, 182))


def how_it_works(t):
    steps = [
        ("Read the IaC", ["Plan or state JSON,", "templates, cdk.out.", "Never HCL."], "inventory.json"),
        ("Ask", ["Only what the code", "and your docs", "cannot answer."], "answers.yaml"),
        ("Design", ["SLO alerts first,", "verified metrics,", "budget of 15."], "design.json"),
        ("Preview", ["Edit thresholds in", "the page. Nothing is", "written yet."], "dashboard.html"),
        ("Generate", ["CloudWatch, Grafana,", "Prometheus, IaC patch.", "You deploy."], "alarms.yaml"),
    ]
    title = f'How <tspan fill="{t["accent"]}">gaugeloom</tspan> works'
    b = [g("up", [text(700, 92, title, 60, t["fg"], 800, anchor="middle", extra=' letter-spacing="-2"')])]
    w, gap, x0 = 254, 22, 20
    for i, (name, lines, file) in enumerate(steps):
        x = x0 + i * (w + gap)
        d = 0.3 + 0.45 * i
        card = [
            rect(x, 130, w, 300, t["card"], t["line"], rx=16),
            f'<circle cx="{x + 48}" cy="174" r="26" fill="{t["accent"]}"/>',
            text(x + 48, 185, str(i + 1), 30, t["bg"], 800, anchor="middle"),
            text(x + 22, 250, name, 30, t["fg"], 700),
        ]
        card += [text(x + 22, 288 + 28 * j, line, 19, t["muted"]) for j, line in enumerate(lines)]
        card.append(text(x + 22, 410, file, 18, t["accent"], 700, mono=True))
        b.append(g("up", card, d))
        if i < len(steps) - 1:
            b.append(g("grow", [rect(x + w, 172, gap, 4, t["accent"], rx=0)], d + 0.35))
    approve = [
        rect(1140, 112, 140, 34, t["amber_bg"], t["amber"], rx=17),
        text(1210, 135, "you approve", 18, t["amber"], 700, anchor="middle"),
    ]
    b.append(g("up", [g("pulse", approve)], 2.3))
    foot = f'Offline: no AWS account access, and it <tspan fill="{t["accent"]}">never deploys</tspan>'
    b.append(g("fade", [text(700, 486, foot, 28, t["muted"], anchor="middle")], 2.6))
    return svg(1400, 520, "How gaugeloom works: read the IaC, ask, design, preview, generate", b, t["bg"])


def alert_routing(t):
    head = text(40, 70, f'Where every <tspan fill="{t["accent"]}">signal</tspan> goes', 50, t["fg"], 800, extra=' letter-spacing="-1.5"')
    b = [g("up", [head])]
    b.append(
        g("fade", [text(40, 110, "Serverless example: API Gateway, 4 Lambda functions, SQS, DynamoDB, a nightly job", 21, t["muted"])], 0.2)
    )
    src = [
        rect(40, 150, 300, 300, t["card"], t["line"], rx=16),
        text(64, 200, "Every signal", 28, t["fg"], 700),
        text(64, 236, "the stack supports", 28, t["fg"], 700),
    ]
    src += [
        text(64, 290 + 28 * j, line, 19, t["muted"])
        for j, line in enumerate(["Verified AWS metrics", "per resource, plus a", "burn-rate SLO for each", "user journey."])
    ]
    src.append(text(64, 424, "metric-map.yaml", 18, t["accent"], 700, mono=True))
    b.append(g("up", src, 0.3))
    lanes = [
        ("red", "3", "Page", "Journey SLO burn rate, and causes that are definite and imminent"),
        ("amber", "12", "Ticket", "Causes and saturation: worth a look in working hours"),
        ("grey", "9", "Dashboard only", "Over the alert budget of 15: listed in the report as considered, not alerted"),
    ]
    for i, (c, n, title, desc) in enumerate(lanes):
        y = 150 + i * 104
        d = 0.8 + 0.4 * i
        b.append(
            g(
                "fade",
                [f'<path class="flow" d="M340 300 C400 300 400 {y + 44} 460 {y + 44}" fill="none" stroke="{t[c]}" stroke-width="4"/>'],
                d,
            )
        )
        lane = [
            rect(460, y, 900, 88, t[c + "_bg"], t[c], rx=14),
            text(520, y + 60, n, 44, t[c], 800, anchor="middle"),
            text(580, y + 40, title, 26, t["fg"], 700),
            text(580, y + 70, escape(desc), 19, t["muted"]),
        ]
        b.append(g("up", lane, d + 0.15))
    foot = "6 more are skipped because an SLO already covers them. Every alert has a threshold, a source and a first action."
    b.append(g("fade", [text(700, 520, foot, 20, t["muted"], anchor="middle")], 2.2))
    return svg(1400, 560, "Where every signal goes: 3 page, 12 ticket, 9 on the dashboard only, within an alert budget of 15", b, t["bg"])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn in [("hero", hero), ("how-it-works", how_it_works), ("alert-routing", alert_routing)]:
        for theme, t in THEMES.items():
            (OUT / f"{name}-{theme}.svg").write_text(fn(t))
    print(f"wrote 6 SVGs to {OUT}")


if __name__ == "__main__":
    main()
