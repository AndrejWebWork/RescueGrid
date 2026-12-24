from pathlib import Path
import re

p = Path(__file__).resolve().parents[1] / "src" / "styles" / "command.css"
s = p.read_text(encoding="utf-8")
s = s.replace(
    ":root{color-scheme:dark;--bg:#0b111a;--surface:#131e2b;--surface-2:#172433;--border:#2a3949;--text:#f2f5fa;--muted:#9eafc2;--blue:#559cff;--green:#4ae378;--red:#ff6b72;--amber:#ffd451;--sidebar:226px;--header:72px;font-family:Inter,'Segoe UI',Arial,sans-serif;font-size:14px}",
    ":root{--sidebar:226px;--header:72px;font-family:Inter,'Segoe UI',Arial,sans-serif;font-size:14px}",
)
repls = [
    ("background:linear-gradient(110deg,#0e1723,#101925)", "background:var(--header-bg)"),
    ("background:linear-gradient(160deg,#121d2a,#0f1824)", "background:var(--sidebar-bg)"),
    ("background:linear-gradient(145deg,#182536,#111b27)", "background:var(--kpi-bg)"),
    ("background:linear-gradient(145deg,#2e212b,#131e2b 70%)", "background:var(--kpi-danger-bg)"),
    ("background:linear-gradient(145deg,#16352e,#131e2b 70%)", "background:var(--kpi-ok-bg)"),
    ("background:linear-gradient(150deg,#162230,#121b27)", "background:var(--panel-bg)"),
    ("background:linear-gradient(#1b2836,#141e2b)", "background:var(--tool)"),
    ("background:linear-gradient(90deg,#301d26,#1c1b25)", "background:var(--chip)"),
    ("background:linear-gradient(95deg,#20518f,#193454)", "background:var(--nav-active)"),
    ("background: linear-gradient(95deg, #20518f, #193454)", "background: var(--nav-active)"),
    ("background:linear-gradient(145deg,#338bff,#1359d0)", "background:var(--btn-primary)"),
    ("background:linear-gradient(120deg,#2679ed,#1456d2)", "background:var(--btn-primary)"),
    ("background: linear-gradient(120deg, #2679ed, #1456d2)", "background: var(--btn-primary)"),
    ("background:linear-gradient(#1e2c3a,#162230)", "background:var(--field-bg)"),
    ("background: linear-gradient(#1e2c3a, #162230)", "background: var(--field-bg)"),
    ("background:linear-gradient(#20518f,#193454)", "background:var(--nav-active)"),
    ("background: linear-gradient(#20518f, #193454)", "background: var(--nav-active)"),
    ("outline:2px solid #76afff", "outline:2px solid var(--focus)"),
    ("border-bottom:1px solid #243142", "border-bottom:1px solid var(--line)"),
    ("color:#d2deed", "color:var(--muted)"),
    ("border:1px solid #344354", "border:1px solid var(--tool-line)"),
    ("box-shadow:inset 0 1px 1px #ffffff08", "box-shadow:inset 0 1px 1px var(--inset)"),
    ("background:#26384c", "background:var(--hover)"),
    ("color:#b6cbe4", "color:var(--muted)"),
    ("border:1px solid #55313a", "border:1px solid var(--chip-line)"),
    ("color:#e4d9df", "color:var(--chip-sub)"),
    ("color:#77e5a1", "color:var(--sim-text)"),
    ("background:#122e28", "background:var(--sim)"),
    ("border:1px solid #285c46", "border:1px solid var(--sim-line)"),
    ("background:#46dc86", "background:var(--ok)"),
    ("box-shadow:0 0 10px #46dc8645", "box-shadow:0 0 10px color-mix(in srgb, var(--ok) 45%, transparent)"),
    ("color:#dbe6f4", "color:var(--text)"),
    ("color:#c8dbf2", "color:var(--muted)"),
    ("color:#c4d5eb", "color:var(--muted)"),
    ("background:#ff515e", "background:var(--danger)"),
    ("border:2px solid #0e1723", "border:2px solid var(--bg)"),
    ("border-right:1px solid #1c2939", "border-right:1px solid var(--line)"),
    ("color:#e2eaf5", "color:var(--nav-item)"),
    ("color: #e2eaf5", "color: var(--nav-item)"),
    ("color:#bcd0e8", "color:var(--nav-icon)"),
    ("color: #bcd0e8", "color: var(--nav-icon)"),
    ("background:#1a2b40", "background:var(--hover)"),
    ("box-shadow:inset 0 0 0 1px #3564a23b", "box-shadow:inset 0 0 0 1px var(--nav-active-line)"),
    ("box-shadow: inset 0 0 0 1px #3564a23b", "box-shadow: inset 0 0 0 1px var(--nav-active-line)"),
    ("color:#81c2ff", "color:var(--info)"),
    ("color: #81c2ff", "color: var(--info)"),
    ("border-top:1px solid #334253", "border-top:1px solid var(--line)"),
    ("color:#c5d6eb", "color:var(--muted)"),
    ("color:#e1e8f2", "color:var(--text)"),
    ("accent-color:#287af0", "accent-color:var(--info)"),
    ("accent-color: #287af0", "accent-color: var(--info)"),
    ("border-top:3px dashed #45ed67", "border-top:3px dashed var(--ok)"),
    ("color:#ff5961", "color:var(--danger)"),
    ("background:#2778e9", "background:var(--info)"),
    ("color:#46e67d", "color:var(--ok)"),
    ("background:#17472f", "background:var(--card-ok)"),
    ("border:1px solid #35b963", "border:1px solid var(--ok)"),
    ("border:1px solid #ff6066", "border:1px solid var(--danger)"),
    ("border:1px solid #e9b643", "border:1px solid var(--amber)"),
    ("color:#a8c8ec", "color:var(--info)"),
    ("color:#b5c3d4", "color:var(--muted)"),
    ("color:#8496aa", "color:var(--muted)"),
    ("box-shadow:inset 0 1px 1px #ffffff06", "box-shadow:inset 0 1px 1px var(--inset)"),
    ("box-shadow:inset 0 1px 1px #ffffff09", "box-shadow:inset 0 1px 1px var(--inset)"),
    ("background:#10202a", "background:var(--map-bg)"),
    ("border:1px solid #3a4a5c", "border:1px solid var(--line)"),
    ("background:#0c1724e8", "background:var(--panel)"),
    ("color:#dbe8f8", "color:var(--text)"),
    ("border-top:1px solid #3a4a5c", "border-top:1px solid var(--line)"),
    ("background:#28415a", "background:var(--hover)"),
    ("background:#0c1624d9", "background:var(--panel)"),
    ("border:1px solid #405063", "border:1px solid var(--line)"),
    ("color:#b5c1d1", "color:var(--muted)"),
    ("background:#0d1721c9", "background:var(--panel)"),
    ("color:#bfcddb", "color:var(--muted)"),
    ("color:#c2cedd", "color:var(--muted)"),
    ("box-shadow:inset 0 1px 3px #ffffff33", "box-shadow:inset 0 1px 3px var(--inset)"),
    (
        "background:conic-gradient(var(--ring-color,var(--red)) calc(var(--load)*1%),#3a495b 0)",
        "background:conic-gradient(var(--ring-color,var(--red)) calc(var(--load)*1%),var(--line) 0)",
    ),
    ("background:#131e2a", "background:var(--panel)"),
    ("color:#c3d0df", "color:var(--muted)"),
    ("color:#ff777d", "color:var(--danger)"),
    ("background:#512b34", "background:var(--card-warn)"),
    ("border:1px solid #78383f", "border:1px solid var(--chip-line)"),
    ("color:#ffd75a", "color:var(--amber)"),
    ("background:#493b23", "background:color-mix(in srgb, var(--amber) 18%, var(--panel))"),
    ("border:1px solid #62502b", "border:1px solid var(--amber)"),
    ("color:#5ce68b", "color:var(--ok)"),
    ("background:#173c30", "background:var(--card-ok)"),
    ("border:1px solid #26583f", "border:1px solid var(--sim-line)"),
    ("border-bottom:1px solid #263443", "border-bottom:1px solid var(--line)"),
    ("color:#b7c9df", "color:var(--muted)"),
    ("border:1px solid #378bff", "border:1px solid var(--btn-primary-line)"),
    ("border: 1px solid #378bff", "border: 1px solid var(--btn-primary-line)"),
    ("box-shadow:inset 0 1px 1px #ffffff29,0 2px 5px #0002", "box-shadow:inset 0 1px 1px var(--inset),0 2px 5px #0002"),
    ("border:1px solid #33514e", "border:1px solid var(--sim-line)"),
    ("background:#1a383632", "background:color-mix(in srgb, var(--ok) 16%, transparent)"),
    ("background:#284b45", "background:var(--sim)"),
    ("background:#4a262c66", "background:color-mix(in srgb, var(--danger) 22%, transparent)"),
    ("border-color:#68373f", "border-color:var(--chip-line)"),
    ("background:#453a2566", "background:color-mix(in srgb, var(--amber) 22%, transparent)"),
    ("border-color:#63522f", "border-color:var(--amber)"),
    ("background:#43dc70", "background:var(--ok)"),
    ("color:#0c3020", "color:var(--on-amber)"),
    ("background:#fc6872", "background:var(--danger)"),
    ("color:#63202a", "color:var(--on-accent)"),
    ("background:#ffd05a", "background:var(--amber)"),
    ("color:#624811", "color:var(--amber-ink)"),
    ("color:#c3d2e4", "color:var(--muted)"),
    ("border-bottom:1px solid #2a3949", "border-bottom:1px solid var(--line)"),
    ("background:#24364b", "background:var(--hover)"),
    ("color:#b8cce4", "color:var(--muted)"),
    ("color:#f5f7fa", "color:var(--text)"),
    ("border:1px solid #3a4a5d", "border:1px solid var(--line)"),
    ("border: 1px solid #3a4a5d", "border: 1px solid var(--line)"),
    ("border:1px solid #40536b", "border:1px solid var(--line)"),
    ("background:#182739", "background:var(--tool)"),
    ("color:#9baec3", "color:var(--muted)"),
    ("color:#8294a9", "color:var(--muted)"),
    ("background:#1d3040", "background:var(--panel)"),
    ("border:1px solid #41617c", "border:1px solid var(--line)"),
    ("background:#162330", "background:var(--panel)"),
    ("border:1px solid #3a4d63", "border:1px solid var(--line)"),
    ("background:#050a12ba", "background:color-mix(in srgb, var(--bg) 73%, transparent)"),
    ("color:#b7c7d9", "color:var(--muted)"),
    ("color: #b7c7d9", "color: var(--muted)"),
    ("accent-color:#398cff", "accent-color:var(--info)"),
    ("color:#c0cede", "color:var(--muted)"),
    ("background: #f7f8fa", "background: var(--map-bg)"),
    ("background: #ffffffd4", "background: color-mix(in srgb, var(--panel) 83%, transparent)"),
    ("border-color: #c5ccd3", "border-color: var(--line)"),
    ("color: #1b2430", "color: var(--map-ink)"),
    ("color: #4a5563", "color: var(--map-muted)"),
    ("scrollbar-color: #3a4a5c #0e1723", "scrollbar-color: var(--scroll-thumb) var(--scroll-track)"),
    ("scrollbar-color: #9aa3ae #eef1f4", "scrollbar-color: var(--scroll-thumb) var(--scroll-track)"),
    ("background: #0e1723", "background: var(--scroll-track)"),
    ("border: 0 solid #243142", "border: 0 solid var(--line)"),
    ("background: linear-gradient(180deg, #3a4a5c, #2a3949)", "background: var(--scroll-thumb)"),
    ("border: 1px solid #243142", "border: 1px solid var(--line)"),
    ("background: #4a5d72", "background: var(--scroll-thumb)"),
    ("background: #eef1f4", "background: var(--scroll-track)"),
    ("background: #9aa3ae", "background: var(--scroll-thumb)"),
    ("background: #7a8492", "background: var(--muted)"),
    ("color: #fff", "color: var(--on-accent)"),
    ("border-color: #3564a2", "border-color: var(--btn-primary-line)"),
]
for a, b in repls:
    s = s.replace(a, b)

s = s.replace("html, [data-theme=\"day\"] {\n  color-scheme: dark;\n}\n", "")
s = s.replace("[data-theme=\"day\"] * {\n  scrollbar-color: var(--scroll-thumb) var(--scroll-track);\n}\n", "")
s = s.replace(
    "[data-theme=\"day\"] *::-webkit-scrollbar-track,\n[data-theme=\"day\"] *::-webkit-scrollbar-corner {\n  background: var(--scroll-track);\n  border-color: var(--line);\n}\n",
    "",
)
s = s.replace(
    "[data-theme=\"day\"] *::-webkit-scrollbar-thumb {\n  background: var(--scroll-thumb);\n  border-color: var(--line);\n}\n",
    "",
)
s = s.replace("[data-theme=\"day\"] *::-webkit-scrollbar-thumb:hover {\n  background: var(--muted);\n}\n", "")

# leftover replacements
s = s.replace("color:white", "color:var(--on-accent)")
s = s.replace("color: white", "color: var(--on-accent)")
s = s.replace("fill:white", "fill:var(--on-accent)")
s = s.replace("filter:drop-shadow(0 0 6px #ffffffb0)", "filter:drop-shadow(0 0 6px color-mix(in srgb, var(--text) 70%, transparent))")
s = s.replace("repeating-linear-gradient(135deg,#9c303a66 0 3px,#d34a5055 3px 5px)", "repeating-linear-gradient(135deg,color-mix(in srgb, var(--danger) 40%, transparent) 0 3px,color-mix(in srgb, var(--danger) 34%, transparent) 3px 5px)")
s = s.replace("background:#a6752244", "background:color-mix(in srgb, var(--amber) 26%, transparent)")
s = s.replace("box-shadow:0 12px 40px #0006", "box-shadow:var(--shadow)")
s = s.replace("box-shadow:0 12px 30px #0007", "box-shadow:var(--shadow)")
s = s.replace("box-shadow:0 20px 80px #0009", "box-shadow:var(--shadow)")

extra = """
html[data-theme="day"] .nav-item.active,
html[data-theme="day"] .app-shell .sidebar button.nav-item[aria-current="page"],
html[data-theme="day"] .choice button[aria-pressed="true"] {
  color: var(--text);
}
html[data-theme="day"] .recommendation .number { color: var(--panel); }
.maplibregl-ctrl-group {
  background: var(--panel) !important;
  border: 1px solid var(--line) !important;
  box-shadow: none !important;
  border-radius: 0 !important;
}
.maplibregl-ctrl-group button {
  background: var(--panel) !important;
  border-color: var(--line) !important;
}
.maplibregl-ctrl-group button:hover {
  background: var(--hover) !important;
}
html[data-theme="night"] .maplibregl-ctrl button .maplibregl-ctrl-icon {
  filter: invert(1) brightness(1.35);
}
.maplibregl-ctrl-attrib {
  background: color-mix(in srgb, var(--panel) 86%, transparent) !important;
  color: var(--muted) !important;
}
.app-shell input, .app-shell select, .app-shell textarea,
main.workspace input, main.workspace select, main.workspace textarea,
.choice button {
  background: var(--field-bg) !important;
  color: var(--text) !important;
  border: 1px solid var(--line) !important;
}
.choice button[aria-pressed="true"] {
  background: var(--nav-active) !important;
  border-color: var(--nav-active-line) !important;
  color: var(--on-accent) !important;
}
main.workspace .primary, main.workspace button.primary {
  background: var(--btn-primary) !important;
  border: 1px solid var(--btn-primary-line) !important;
  color: var(--on-accent) !important;
}
"""
s += extra
p.write_text(s, encoding="utf-8")
hexes = sorted(set(re.findall(r"#[0-9a-fA-F]{3,8}", s)))
print("remaining", len(hexes), hexes)
