"""A visual preview of the design and a catalog of every metric and alert.

* ``preview/dashboard.html``: one self-contained page that looks like the tool the user chose
  (CloudWatch console or Grafana, from the ``dashboard_home`` answer), laid out on the same
  24-column grid as the generated dashboard. Lines are sample data, labelled as such; the
  thresholds are real. Thresholds, severities and on/off are editable; "Export edits" gives the
  JSON that ``run.py learn`` turns into ``overrides.yaml``. No network, no external scripts.
* ``metrics-and-alerts.md``: every metric on the dashboard and every alert, with what it
  measures, why it is there, the threshold, the first action and the AWS source.

Both are written for every design, whether or not the IaC already had observability.
"""

from __future__ import annotations

import hashlib
import html
import math
import random

from . import generate

SEV_LABEL = {"page": "Page", "ticket": "Ticket", "digest": "Digest"}
SEV_ICON = {"page": "▲", "ticket": "●", "digest": "◆"}
SIGNAL_SHAPE = {"traffic": "wave", "errors": "spiky", "latency": "noisy", "saturation": "rising"}
PLATFORM_LABEL = {
    "cloudwatch": "CloudWatch",
    "grafana_ec2": "Grafana on EC2",
    "grafana_self_hosted": "Grafana self-hosted",
    "grafana_cloud": "Grafana Cloud",
    "amg": "Amazon Managed Grafana",
}

CSS = """
*{box-sizing:border-box}body{margin:0}
.cw{--bg:#f2f3f3;--panel:#fff;--text:#16191f;--muted:#5f6b7a;--border:#d5dbdb;--grid:#eaeded;--s1:#1f77b4;--crit:#d13212;
--serious:#ec7211;--ok:#1d8102;--bar:#232f3e;--accent:#0972d3;--area:0}
.gf{--bg:#111217;--panel:#181b1f;--text:#d8d9da;--muted:#8e9399;--border:#2c3235;--grid:#2a2d33;--s1:#73bf69;--crit:#f2495c;
--serious:#ff9830;--ok:#73bf69;--bar:#181b1f;--accent:#6e9fff;--area:1}
.root{background:var(--bg);color:var(--text);font:13px/1.4 "Amazon Ember","Helvetica Neue",Roboto,Arial,sans-serif;min-height:100vh}
.topbar{background:var(--bar);color:#fff;padding:10px 24px;display:flex;gap:18px;align-items:center;font-size:14px}
.gf .topbar{border-bottom:1px solid var(--border);color:var(--text)}
.topbar b{font-weight:700;letter-spacing:.2px}.topbar .crumb{opacity:.75}
.wrap{padding:16px 24px 40px}
h1{font-size:22px;font-weight:700;margin:0 0 2px}.gf h1{font-weight:500;font-size:20px}
.sub{color:var(--muted);margin:0 0 12px}
.toolbar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0 14px}
.seg{display:flex;border:1px solid var(--border);border-radius:4px;overflow:hidden;background:var(--panel)}
.seg span{padding:5px 11px;border-right:1px solid var(--border);color:var(--muted);font-size:12.5px}
.seg span:last-child{border:0}.seg .on{background:var(--accent);color:#fff}
.btn{border:1px solid var(--border);background:var(--panel);color:var(--text);border-radius:4px;padding:5px 12px;font:inherit;cursor:pointer}
.btn.primary{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
.cw .btn.primary{background:#ec7211;border-color:#ec7211}
.banner{border:1px solid var(--border);border-left:4px solid var(--accent);background:var(--panel);border-radius:4px;padding:8px 12px;margin:0 0 14px;color:var(--muted)}
.row{display:grid;grid-template-columns:repeat(24,1fr);gap:12px;margin-bottom:12px}
.w{background:var(--panel);border:1px solid var(--border);border-radius:4px;position:relative;min-width:0;display:flex;flex-direction:column}
.gf .w{border-radius:2px}
.wh{display:flex;align-items:center;gap:6px;padding:9px 12px 4px;font-weight:700}
.gf .wh{font-weight:500;padding:8px 12px 2px}
.wh .t{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}.wh .bd{flex-shrink:0;margin-right:auto;white-space:nowrap}
.wh .dots{color:var(--muted);letter-spacing:2px;flex-shrink:0}.wh .bd .badge:first-child{margin-left:0}
.wb{padding:0 12px 10px;flex:1}.desc{color:var(--muted);font-size:12px;margin:0 0 4px;min-height:2.8em}
h2{font-size:15px;font-weight:700;margin:20px 0 8px}.gf h2{font-weight:500;color:var(--text);border-bottom:1px solid var(--border);padding-bottom:4px}
h2 .sub{font-weight:400;margin-left:6px}
svg{display:block;width:100%;height:auto;overflow:visible}
.gl{stroke:var(--grid);stroke-width:1}.ax{fill:var(--muted);font-size:9px}
.ln{fill:none;stroke:var(--s1);stroke-width:1.6}.ar{fill:var(--s1);opacity:calc(.14*var(--area))}
.th{stroke-width:1.3;stroke-dasharray:5 3}.th.page{stroke:var(--crit)}.th.ticket{stroke:var(--serious)}.th.digest{stroke:var(--muted)}
.thl{font-size:9px;fill:var(--muted)}.cross{stroke:var(--muted);stroke-width:1;visibility:hidden}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--muted);margin-top:4px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.legend i.l{background:var(--s1)}.legend i.page{background:var(--crit)}.legend i.ticket{background:var(--serious)}.legend i.digest{background:var(--muted)}
.badge{font-size:11px;font-weight:700;border-radius:3px;padding:0 6px;margin-left:6px;border:1px solid var(--border);white-space:nowrap}
.badge.page{color:var(--crit);border-color:var(--crit)}.badge.ticket{color:var(--serious);border-color:var(--serious)}
.meta{font-size:12px;color:var(--muted);margin-top:6px}
.edit{display:flex;flex-wrap:wrap;gap:8px 12px;align-items:center;border-top:1px dashed var(--border);margin-top:8px;padding-top:7px;font-size:12px}
.edit input[type=number],.edit select{background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:3px;padding:2px 5px;font:inherit;width:96px}
.edit select{width:auto}.edit .chg{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.stat{font-size:34px;font-weight:300;line-height:1.1;padding:6px 12px 2px}.gf .stat{font-size:40px;font-weight:500}
.stat.page{color:var(--crit)}.stat.ok{color:var(--ok)}.stat small{font-size:12px;color:var(--muted);display:block;font-weight:400}
.alarms{list-style:none;margin:0;padding:0 12px 10px;font-size:12.5px}
.alarms li{display:flex;justify-content:space-between;gap:8px;padding:3px 0;border-bottom:1px solid var(--grid)}
.st{color:var(--ok);font-weight:700;white-space:nowrap}.st:before{content:"● "}
.tip{position:absolute;pointer-events:none;background:var(--panel);border:1px solid var(--border);border-radius:3px;padding:3px 7px;font-size:12px;visibility:hidden;white-space:nowrap;z-index:2}
table{border-collapse:collapse;width:100%;background:var(--panel);font-size:12.5px}
th,td{border:1px solid var(--border);padding:5px 8px;text-align:left;vertical-align:top}th{background:var(--bg)}
details{margin-top:18px}summary{cursor:pointer;font-weight:700}
#exp{display:none;margin-top:10px}#exp textarea{width:100%;height:150px;background:var(--panel);color:var(--text);border:1px solid var(--border);font:12px monospace}
.ln.s2{stroke:#ff7f0e}.ln.s3{stroke:#2ca02c}.ln.s4{stroke:#9467bd}.gf .ln.s2{stroke:#f2cc0c}.gf .ln.s3{stroke:#5794f2}
.legend i.s2{background:#ff7f0e}.legend i.s3{background:#2ca02c}.legend i.s4{background:#9467bd}
h3{font-size:13.5px;font-weight:700;margin:12px 0 6px;color:var(--text)}h3 .sub{font-weight:400;color:var(--muted);margin-left:6px}
.badge.have{color:var(--ok);border-color:var(--ok)}.w.have{opacity:.62}
.cov{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;padding:2px 12px 6px;font-size:12px;color:var(--muted)}
.cov b{display:block;font-size:22px;font-weight:400;color:var(--text)}
.why{columns:2 320px;column-gap:24px;margin:0;padding:4px 12px 10px 28px;font-size:12px;color:var(--muted)}
.why li{margin:2px 0;break-inside:avoid}.why .k{color:var(--text)}
@media (max-width:760px){.cov{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:900px){.row>.w{grid-column:1/-1!important}}
"""

JS = """
(function(){
var E={},orig={};
function key(el){return el.dataset.id+'|'+el.dataset.f}
document.querySelectorAll('[data-f]').forEach(function(el){orig[key(el)]=el.type==='checkbox'?el.checked:el.value});
function val(el){return el.type==='checkbox'?el.checked:el.value}
function sync(el){
  var k=key(el),v=val(el),id=el.dataset.id,f=el.dataset.f;
  document.querySelectorAll('[data-f]').forEach(function(o){if(key(o)===k){if(o.type==='checkbox')o.checked=v;else o.value=v;
    o.classList.toggle('chg',String(v)!==String(orig[k]))}});
  E[id]=E[id]||{};
  if(String(v)===String(orig[k]))delete E[id][f];else E[id][f]=f==='threshold'?parseFloat(v):v;
  if(!Object.keys(E[id]).length)delete E[id];
  if(f==='threshold')document.querySelectorAll('.thv[data-id="'+id+'"]').forEach(function(t){t.textContent=v});
}
document.querySelectorAll('[data-f]').forEach(function(el){el.addEventListener('change',function(){sync(el)})});
document.getElementById('export').addEventListener('click',function(){
  var out={gaugeloom_edits:1,stack:document.body.dataset.stack,alerts:{}};
  Object.keys(E).forEach(function(id){var e=E[id],o={};
    if('threshold' in e&&!isNaN(e.threshold))o.threshold=e.threshold;
    if('severity' in e)o.severity=e.severity;
    if('off' in e)o.disabled=e.off;
    if(Object.keys(o).length)out.alerts[id]=o});
  var txt=JSON.stringify(out,null,2),box=document.getElementById('exp');
  box.style.display='block';box.querySelector('textarea').value=txt;
  var a=box.querySelector('a');a.href='data:application/json;charset=utf-8,'+encodeURIComponent(txt);
  box.querySelector('p').textContent=Object.keys(out.alerts).length?'Save this as edits.json (or paste it to Claude) and run: run.py learn OUT edits.json':'No edits yet. Change a threshold, severity or on/off first.';
});
document.querySelectorAll('.w svg[data-points]').forEach(function(svg){
  var card=svg.closest('.w'),tip=card.querySelector('.tip'),cross=svg.querySelector('.cross');
  var pts=JSON.parse(svg.dataset.points),w=300,x0=34;
  svg.addEventListener('mousemove',function(e){
    var r=svg.getBoundingClientRect(),x=(e.clientX-r.left)/r.width*w,f=Math.max(0,Math.min(1,(x-x0)/(w-x0))),i=Math.round(f*(pts.length-1));
    var px=x0+i/(pts.length-1)*(w-x0);cross.setAttribute('x1',px);cross.setAttribute('x2',px);cross.style.visibility='visible';
    var hrs=Math.round((pts.length-1-i)*24/(pts.length-1));
    tip.textContent=(hrs?hrs+' h ago':'now')+' · sample data';
    tip.style.left=Math.min(e.clientX-card.getBoundingClientRect().left+10,card.clientWidth-130)+'px';tip.style.top='30px';tip.style.visibility='visible';});
  svg.addEventListener('mouseleave',function(){cross.style.visibility='hidden';tip.style.visibility='hidden'});
});
})();
"""


def _sample(seed: str, shape: str, n: int = 48) -> list[float]:
    rnd = random.Random(int(hashlib.sha256(seed.encode()).hexdigest()[:12], 16))
    pts = []
    for i in range(n):
        t = i / (n - 1)
        if shape == "wave":
            v = 0.45 + 0.25 * math.sin(t * 2 * math.pi - 1.2) + rnd.uniform(-0.04, 0.04)
        elif shape == "spiky":
            v = 0.08 + rnd.uniform(0, 0.06) + (0.35 if abs(t - 0.62) < 0.03 else 0)
        elif shape == "rising":
            v = 0.25 + 0.3 * t + rnd.uniform(-0.03, 0.03)
        else:
            v = 0.35 + rnd.uniform(-0.08, 0.08) + (0.15 if abs(t - 0.4) < 0.04 else 0)
        pts.append(round(min(0.95, max(0.02, v)), 3))
    return pts


def _is_lower(alert: dict | None) -> bool:
    return bool(alert and alert.get("comparison", "").startswith("Less"))


def _chart(seed: str, signal: str, alert: dict | None, label: str) -> str:
    """Sample line on a 300x100 plot. The threshold line is real; the y-axis shows only 0 and the
    threshold value, because the sample line has no real unit."""
    pts = _sample(seed, SIGNAL_SHAPE.get(signal, "noisy"))
    if _is_lower(alert):
        pts = [round(0.55 + p * 0.4, 3) for p in pts]  # below-threshold alarms: data sits above the line
    x0, w, h = 34, 300, 100
    base = h - 14  # room for the time axis
    pw = w - x0
    xs = [x0 + i / (len(pts) - 1) * pw for i in range(len(pts))]
    ys = [base - p * base for p in pts]
    path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(zip(xs, ys, strict=True)))
    parts = [f'<line class="gl" x1="{x0}" x2="{w}" y1="{base * k / 4:.1f}" y2="{base * k / 4:.1f}"/>' for k in range(5)]
    parts.append(f'<text class="ax" x="{x0 - 5}" y="{base + 3}" text-anchor="end">0</text>')
    parts.append(f'<path class="ar" d="{path} L{w},{base} L{x0},{base} Z"/><path class="ln" d="{path}"/>')
    for k, t in enumerate(("-24h", "-18h", "-12h", "-6h", "now")):
        parts.append(
            f'<text class="ax" x="{x0 + k * pw / 4:.1f}" y="{h}" text-anchor="{"start" if k == 0 else "end" if k == 4 else "middle"}">{t}</text>'
        )
    if alert:
        y = base * (0.75 if _is_lower(alert) else 0.12)
        parts.append(f'<line class="th {alert["severity"]}" x1="{x0}" x2="{w}" y1="{y:.1f}" y2="{y:.1f}"/>')
        parts.append(f'<text class="ax" x="{x0 - 5}" y="{y + 3:.1f}" text-anchor="end">{html.escape(_short(alert))}</text>')
    parts.append(f'<line class="cross" x1="{x0}" x2="{x0}" y1="0" y2="{base}"/>')
    return (
        f'<svg viewBox="0 0 {w} {h + 2}" role="img" aria-label="{html.escape(label)}: illustrative sample trend" data-points="{pts}">'
        + "".join(parts)
        + "</svg>"
    )


def _lines(seed: str, n: int) -> str:
    """Up to four sample lines on one plot, for a widget that already exists in the IaC."""
    x0, w, h = 34, 300, 100
    base = h - 14
    pw = w - x0
    parts = [f'<line class="gl" x1="{x0}" x2="{w}" y1="{base * k / 4:.1f}" y2="{base * k / 4:.1f}"/>' for k in range(5)]
    for s_i in range(max(1, min(n, 4))):
        pts = _sample(f"{seed}-{s_i}", ("wave", "noisy", "spiky", "rising")[s_i])
        xs = [x0 + i / (len(pts) - 1) * pw for i in range(len(pts))]
        path = " ".join(
            f"{'M' if i == 0 else 'L'}{x:.1f},{base - p * base * (1 - 0.18 * s_i):.1f}"
            for i, (x, p) in enumerate(zip(xs, pts, strict=True))
        )
        parts.append(f'<path class="ln{f" s{s_i + 1}" if s_i else ""}" d="{path}"/>')
    for k, t in enumerate(("-24h", "-18h", "-12h", "-6h", "now")):
        parts.append(
            f'<text class="ax" x="{x0 + k * pw / 4:.1f}" y="{h}" text-anchor="{"start" if k == 0 else "end" if k == 4 else "middle"}">{t}</text>'
        )
    return f'<svg viewBox="0 0 {w} {h + 2}" role="img" aria-label="illustrative sample trend">' + "".join(parts) + "</svg>"


def _series_name(sr: dict) -> str:
    if sr.get("label"):
        return str(sr["label"])
    dims = " ".join(f"{v}" for k, v in (sr.get("dims") or {}).items() if k not in ("Role", "Rule"))
    return f"{sr.get('metric')}{f' ({dims})' if dims else ''}"


def _short(alert: dict) -> str:
    t = generate._fmt_threshold(alert)
    return t.split(" ")[0] if len(t) > 7 else t


def _thr_label(alert: dict) -> str:
    value = html.escape(generate._fmt_threshold(alert))
    if alert["type"] in ("slo_burn", "ratio"):
        value += "%"
    return f"alerts {'below' if _is_lower(alert) else 'above'} {value}"


def _badge(sev: str) -> str:
    return f'<span class="badge {sev}">{SEV_ICON[sev]} {SEV_LABEL[sev]}</span>'


def _controls(a: dict, named: bool = False) -> str:
    """Editable fields for one alert. The same alert may appear on a card and in the table; both stay in sync."""
    i = html.escape(a["id"])
    opts = "".join(f'<option value="{s}"{" selected" if s == a["severity"] else ""}>{SEV_LABEL[s]}</option>' for s in SEV_LABEL)
    thr = ""
    if a["type"] == "metric":
        thr = f'<label>Threshold <input type="number" step="any" data-id="{i}" data-f="threshold" value="{a["threshold"]:g}"></label>'
    name = f"<strong>{html.escape(a['title'].split(': ')[-1])}</strong>" if named else ""
    return (
        f'<div class="edit">{name}{thr}<label>Severity <select data-id="{i}" data-f="severity">{opts}</select></label>'
        f'<label><input type="checkbox" data-id="{i}" data-f="off"> Turn off</label></div>'
    )


def _widget(cols: int, title: str, sub: str, body: str, badge: str = "") -> str:
    return (
        f'<div class="w" style="grid-column:span {cols}"><div class="wh"><span class="t">{title}'
        f'{f" <span class=sub>{sub}</span>" if sub else ""}</span><span class="bd">{badge}</span>'
        f'<span class="dots" aria-hidden="true">⋮</span></div>'
        f'<div class="wb">{body}</div><div class="tip" role="tooltip"></div></div>'
    )


def _legend(metric: str, stat: str, alert: dict | None) -> str:
    items = f'<span><i class="l"></i>{html.escape(metric)} ({html.escape(stat)})</span>'
    if alert:
        items += f'<span><i class="{alert["severity"]}"></i>{_thr_label(alert)}</span>'
    return f'<div class="legend">{items}</div>'


def preview_html(design: dict, mmap: dict) -> str:
    about = mmap.get("about") or {}
    e = html.escape
    platform = design.get("platform") or "cloudwatch"
    skin = "cw" if platform == "cloudwatch" else "gf"
    by_res: dict[tuple[str, str], dict] = {}
    for a in design["alerts"]:
        if a.get("metric"):
            by_res.setdefault((a.get("resource_id") or a["resource"], a["metric"]), a)
    sev_counts = {s: sum(1 for a in design["alerts"] if a["severity"] == s) for s in ("page", "ticket", "digest")}
    not_alerted = {(x.get("resource_id"), x.get("metric")): x["why"] for x in design.get("skipped") or [] if x.get("metric")}
    out = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{e(design['stack'])}: dashboard preview (gaugeloom)</title><style>{CSS}</style></head>",
        f'<body class="{skin}" data-stack="{e(design["stack"])}"><div class="root">',
    ]
    if skin == "cw":
        out.append(f'<div class="topbar"><b>CloudWatch</b><span class="crumb">Dashboards › {e(design["stack"])}</span></div>')
    else:
        out.append(
            f'<div class="topbar"><b>{e(PLATFORM_LABEL.get(platform, "Grafana"))}</b><span class="crumb">Dashboards › {e(design["stack"])}</span></div>'
        )
    out += [
        '<div class="wrap">',
        f"<h1>{e(design['stack'])}</h1>",
        f'<p class="sub">Preview of the {e(PLATFORM_LABEL.get(platform, platform))} dashboard gaugeloom will generate'
        + (f" for {e(design['region'])}" if design.get("region") else "")
        + ". Not the real console.</p>",
        '<div class="banner"><strong>Sample data.</strong> The lines are simulated to show each panel and where each alert fires; the '
        "thresholds are the real ones. Edit any threshold, severity or on/off, then press Export edits. "
        "Nothing is generated as code until you approve.</div>",
        '<div class="toolbar"><div class="seg">'
        + "".join(f"<span{' class=on' if t == '1d' else ''}>{t}</span>" for t in ("1h", "3h", "12h", "1d", "3d", "1w"))
        + '</div><span class="btn">Actions ▾</span><button class="btn primary" id="export" type="button">Export edits</button></div>',
        '<div id="exp"><p></p><textarea readonly aria-label="Exported edits"></textarea><a class="btn" download="edits.json">Download edits.json</a></div>',
    ]

    cov = design.get("coverage") or {}
    read = cov.get("read") or {}
    in_inventory = len(cov.get("monitored") or []) + len(cov.get("left_out") or [])

    # Top row: status tiles and the alarm list, like the first row of a real dashboard.
    top = []
    for label, n, cls, small in (
        ("Page alerts", sev_counts["page"], "page", ""),
        ("Ticket alerts", sev_counts["ticket"], "", ""),
        ("SLO journeys", len(design["journeys"]), "", ""),
        ("Watched", len(design["dashboards"]), "", f"of {in_inventory} resources found" if in_inventory else ""),
    ):
        top.append(_widget(3, e(label), "", f'<div class="stat {cls}">{n}{f"<small>{e(small)}</small>" if small else ""}</div>'))
    alarm_rows = (
        "".join(f'<li><span>{e(a["title"])}</span><span class="st">OK</span></li>' for a in design["alerts"] if a["severity"] == "page")
        or '<li><span>No page alerts</span><span class="st">OK</span></li>'
    )
    out.append(
        '<div class="row">'
        + "".join(top)
        + _widget(12, "Alarm status", "page alerts, sample state", f'<ul class="alarms">{alarm_rows}</ul>')
        + "</div>"
    )

    # What was read, so nothing looks skipped: the counts in one row, then one line per resource left out, with why.
    if cov:
        left = cov.get("left_out") or []
        unknown = sorted({u["type"] for u in cov.get("unsupported") or []})
        quiet = read.get("wiring", 0) + read.get("no_metrics", 0) + read.get("observability", 0)
        cells = [
            (read.get("total", 0), "resources read from the IaC"),
            (len(cov.get("monitored") or []), "watched on this dashboard"),
            (len(left), "read, not watched (why below)"),
            (len(unknown), "of a type gaugeloom does not know yet"),
            (
                quiet,
                f"with nothing to watch: {read.get('wiring', 0)} wiring, {read.get('no_metrics', 0)} IAM or network, "
                f"{read.get('observability', 0)} existing observability",
            ),
        ]
        why = [f'<li><span class="k">{e(i["title"])} {e(i["resource"])}</span>: {e(i["why"])}</li>' for i in left[:16]]
        if len(left) > 16:
            why.append(f"<li>and {len(left) - 16} more, listed in the design report</li>")
        if unknown:
            why.append(
                f'<li><span class="k">Not known yet</span>: {e(", ".join(unknown[:8]))}'
                + (f" and {len(unknown) - 8} more" if len(unknown) > 8 else "")
                + "</li>"
            )
        out.append(
            '<div class="row">'
            + _widget(
                24,
                "What gaugeloom read",
                (design.get("region") or "") + " · every resource in the plan or state JSON",
                '<div class="cov">'
                + "".join(f"<div><b>{n}</b>{e(label)}</div>" for n, label in cells)
                + "</div>"
                + (f'<ul class="why">{"".join(why)}</ul>' if why else ""),
            )
            + "</div>"
        )

    # Dashboards the IaC already has: drawn first, because the design builds on them.
    for dash in design.get("existing_dashboards") or []:
        graphs = [x for x in dash.get("widgets") or [] if x.get("type") == "metric"]
        if not graphs:
            continue
        header = next((x["title"] for x in dash.get("widgets") or [] if x.get("type") == "text"), "")
        out.append(
            f"<h2>Already in your IaC: CloudWatch dashboard {e(dash.get('name') or dash.get('id') or '')} "
            f"<span class='sub'>{len(graphs)} graphs, kept as they are{f' · {e(header)}' if header else ''}</span></h2><div class='row'>"
        )
        for i, wdg in enumerate(graphs):
            series = wdg.get("series") or []
            legend = "".join(
                f'<span><i class="{"l" if k == 0 else f"s{k + 1}"}"></i>{e(_series_name(sr))}</span>' for k, sr in enumerate(series[:4])
            ) + (f"<span>+{len(series) - 4} more</span>" if len(series) > 4 else "")
            region = wdg.get("region") or ""
            body = (
                _lines(f"{dash.get('name')}-{i}", len(series))
                + f'<div class="legend">{legend}</div>'
                + f'<div class="meta">{e(", ".join(sorted({sr["namespace"] for sr in series if sr.get("namespace")})))}{f" · {e(region)}" if region else ""}</div>'
            )
            out.append(_widget(6, e(wdg.get("title") or "untitled"), "", body, '<span class="badge have">in IaC</span>'))
        out.append("</div>")

    if design["journeys"]:
        out.append("<h2>User journeys <span class='sub'>SLOs</span></h2><div class='row'>")
        for j in design["journeys"]:
            days = (design.get("service_levels") or {}).get("window_days", 30)
            minutes = round((100 - j["availability_pct"]) / 100 * days * 24 * 60)
            slo = [a for a in design["alerts"] if a["type"] == "slo_burn" and a["resource"] == j["resource"]]
            alert = min(slo, key=lambda a: ["page", "ticket", "digest"].index(a["severity"])) if slo else None
            desc = (
                f'<p class="desc">{j["availability_pct"]}% availability: {minutes} minutes of error budget per {days} days'
                + (
                    f"; {j['latency_pct']:g}% of requests under {j['latency_ms']} ms"
                    if j.get("latency_ms") and j.get("latency_pct")
                    else ""
                )
                + ".</p>"
            )
            body = (
                desc
                + _chart(f"{j['name']}-slo", "errors", alert, j["name"])
                + _legend("error ratio %", "Average", alert)
                + '<div class="meta">Burn-rate alerts: page at 14.4x over 1 h and 5 min, ticket at 6x over 6 h and 30 min.</div>'
                + "".join(_controls(a, True) for a in slo)
            )
            out.append(_widget(8, e(j["name"]), "", body, "".join(_badge(a["severity"]) for a in slo)))
        out.append("</div>")

    groups = {g["id"]: g for g in design.get("groups") or []}
    current = None
    for dash in design["dashboards"]:
        if dash.get("group") != current:
            current = dash.get("group")
            g = groups.get(current) or {"title": "Other", "sub": ""}
            sub = f" <span class=sub>{e(g['sub'])}</span>" if g.get("sub") else ""
            out.append(f"<h2>{e(g['title'])}{sub}</h2>")
        title = dash.get("title") or dash["kind"].replace("_", " ")
        out.append(f"<h3>{e(title)} <span class='sub'>{e(dash['resource'])}</span></h3><div class='row'>")
        for m in dash["metrics"]:
            alert = by_res.get((dash.get("resource_id") or dash["resource"], m["metric"]))
            text = about.get(f"{dash['namespace']} {m['metric']}", "")
            have = m.get("existing")
            if alert:
                meta = f"Alert: {e(alert['title'])}. First action: {e(alert['action'])}"
            elif (dash.get("resource_id"), m["metric"]) in not_alerted:
                why = not_alerted[(dash.get("resource_id"), m["metric"])]
                meta = f"No new alert: {e(why[:1].upper() + why[1:])}."
            else:
                meta = "Dashboard only: watched, not alerted."
            if have and skin == "cw":
                meta = f"Already graphed on {e(have['dashboard'])} ({e(have['widget'])}); the new dashboard does not repeat it. " + (
                    meta if alert or meta.startswith("No new alert") else ""
                )
            elif have:
                meta = f"Also on the CloudWatch dashboard {e(have['dashboard'])} ({e(have['widget'])}). " + meta
            body = (
                f'<p class="desc">{e(text)}</p>'
                + _chart(f"{dash['resource']}-{m['metric']}", m.get("signal", ""), alert, m["metric"])
                + _legend(m["metric"], m["stat"], alert)
                + f'<div class="meta">{meta}</div>'
                + (_controls(alert) if alert else "")
            )
            badges = (_badge(alert["severity"]) if alert else "") + ('<span class="badge have">in IaC</span>' if have else "")
            card = _widget(8, e(m["metric"]), f"({e(m['stat'])})", body, badges)
            dim = have and not alert and skin == "cw"
            out.append(card.replace('<div class="w"', '<div class="w have"', 1) if dim else card)
        out.append("</div>")

    out.append(
        "<details open><summary>Every alert (editable)</summary><table><tr><th>Alert</th><th>Fires when</th><th>First action</th><th>Edit</th></tr>"
    )
    for a in design["alerts"]:
        out.append(
            f"<tr><td>{e(a['title'])}</td><td>{e(generate._fmt_threshold(a))}</td><td>{e(a['action'])}</td><td>{_controls(a)}</td></tr>"
        )
    out.append("</table></details>")
    out.append(f"<script>{JS}</script></div></div></body></html>")
    return "\n".join(out) + "\n"


def catalog_md(design: dict, mmap: dict) -> str:
    about = mmap.get("about") or {}
    L: list[str] = []
    w = L.append
    w(f"# Metrics and alerts: {design['stack']}\n")
    w(
        "Every metric the dashboards show and every alert the design creates, in plain language. "
        "`observability-design.md` explains the reasoning; `preview/dashboard.html` shows the layout.\n"
    )
    alerts_by = {}
    for a in design["alerts"]:
        alerts_by.setdefault((a.get("resource_id") or a["resource"], a.get("metric")), []).append(a)
    w("## Metrics on the dashboard\n")
    for dash in design["dashboards"]:
        spec = mmap["kinds"].get(dash["kind"], {})
        w(f"### {dash['resource']} ({dash['kind'].replace('_', ' ')}, `{dash['namespace']}`)\n")
        w("| Metric | Statistic | Signal | What it tells you | Alerted |")
        w("|---|---|---|---|---|")
        for m in dash["metrics"]:
            al = alerts_by.get((dash.get("resource_id") or dash["resource"], m["metric"])) or []
            flag = ", ".join(f"{a['severity']}: {_fmt(a)}" for a in al) or "no (dashboard only)"
            w(
                f"| `{m['metric']}` | {m['stat']} | {m.get('signal', '')} | {about.get(dash['namespace'] + ' ' + m['metric'], '')} | {flag} |"
            )
        if spec.get("source"):
            w(f"\nSource: {spec['source']}\n")
        else:
            w("")
    w("## Alerts\n")
    for a in design["alerts"]:
        w(f"### {a['title']}\n")
        w(f"- **Severity:** {a['severity']}  ")
        if a.get("metric"):
            w(f"- **Metric:** `{a['namespace']}` `{a['metric']}` ({a['stat']}), {about.get(a['namespace'] + ' ' + a['metric'], '')}  ")
        else:
            w("- **Signal:** SLO error-budget burn rate (composite of a long and a short window)  ")
        w(
            f"- **Fires when:** {_fmt(a)} ({a['threshold_why']})"
            + (f" - {a['threshold_source']}" if a.get("threshold_source") else "")
            + "  "
        )
        w(f"- **Why it exists:** {a['reason']}  ")
        w(f"- **First action:** {a['action']}  ")
        if a.get("source"):
            w(f"- **Source:** {a['source']}")
        w("")
    if design["tier2"]:
        w("## Suggested custom metrics (not created)\n")
        for t in design["tier2"]:
            w(f"- **{t['name']}** for {t['resource']}: {t['reason']} How to emit: {t['emit']}. Cost: {t.get('cost', '?')}.")
        w("")
    return "\n".join(L) + "\n"


def _fmt(a: dict) -> str:
    return generate._fmt_threshold(a)
