"""Generate ldo_schematic.drawio (editable) and ldo_schematic.svg (preview) from one layout.

Edit the SIZES dict and rerun to update W/L labels:
    python3 make_schematic.py
"""
import base64
from xml.sax.saxutils import escape

# ---------------------------------------------------------------- sizes (W/L in um)
SIZES = {
    "MB0": "8.47/1", "MB1": "2.25/2", "MB2": "3.90/3", "MB3": "2.12/5",
    "MB4": "2.06/50", "MB5": "2.06/5", "MB6": "2.12/50",
    "M0": "21.13/1", "M1": "30.31/3", "M2": "30.31/3",
    "M3": "57.52/3", "M4": "57.52/3", "M5": "35.90/2.4", "M6": "35.90/2.4",
    "M7": "21.27/3", "M8": "21.27/3", "M9": "18.03/3", "M10": "18.03/3",
    "MP": "269/1",
}
VALUES = {"IREF": "10 µA", "Ccn": "8.75 pF", "Ccp": "2.15 pF",
          "Cbn": "5 pF", "Cbp": "12.25 pF", "Cff": "0.45 pF", "Cf1": "0.55 pF", "Ctl": "0.85 pF",
          "R1": "100 kΩ", "R2": "100 kΩ", "CL": "10 pF", "IL": "1–10 mA"}

VDD_Y, GND_Y = 40, 820
STROKE = 2

# ---------------------------------------------------------------- symbol SVGs
# Transistor box 60 x 80. Normal orientation: gate pin (0,40), top pin (40,0), bottom pin (40,80).
def mos_svg(kind):
    lines = [
        "M40 0 L40 20 L30 20", "M40 80 L40 60 L30 60",   # top / bottom leads
        "M30 14 L30 66",                                   # channel
        "M22 20 L22 60",                                   # gate plate
        "M0 40 L22 40",                                    # gate lead
    ]
    if kind == "n":   # arrow on source (bottom), pointing out of channel
        arrow = '<path d="M40 60 L32 55 L32 65 Z" fill="black"/>'
    else:             # pmos: source on top, arrow pointing into channel
        arrow = '<path d="M30 20 L38 15 L38 25 Z" fill="black"/>'
    body = "".join(f'<path d="{d}" stroke="black" stroke-width="{STROKE}" fill="none"/>' for d in lines)
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="60" height="80" viewBox="0 0 60 80">{body}{arrow}</svg>'

RES_V = ('<svg xmlns="http://www.w3.org/2000/svg" width="20" height="60" viewBox="0 0 20 60">'
         f'<path d="M10 0 L10 10 L18 15 L2 22 L18 29 L2 36 L18 43 L2 48 L10 50 L10 60" '
         f'stroke="black" stroke-width="{STROKE}" fill="none"/></svg>')
CAP_V = ('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40" viewBox="0 0 40 40">'
         f'<path d="M20 0 L20 16 M4 16 L36 16 M4 24 L36 24 M20 24 L20 40" '
         f'stroke="black" stroke-width="{STROKE}" fill="none"/></svg>')
CAP_H = ('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40" viewBox="0 0 40 40">'
         f'<path d="M0 20 L16 20 M16 4 L16 36 M24 4 L24 36 M24 20 L40 20" '
         f'stroke="black" stroke-width="{STROKE}" fill="none"/></svg>')
ISRC = ('<svg xmlns="http://www.w3.org/2000/svg" width="40" height="60" viewBox="0 0 40 60">'
        f'<path d="M20 0 L20 12 M20 48 L20 60 M20 20 L20 38" stroke="black" stroke-width="{STROKE}" fill="none"/>'
        f'<circle cx="20" cy="30" r="18" stroke="black" stroke-width="{STROKE}" fill="none"/>'
        '<path d="M20 42 L15 34 L25 34 Z" fill="black"/></svg>')

def b64(svg):
    return base64.b64encode(svg.encode()).decode()

# ---------------------------------------------------------------- layout primitives
symbols, wires, dots, labels = [], [], [], []

def mos(name, kind, x, y, flip=False, label_side=None):
    symbols.append(dict(svg=mos_svg(kind), x=x, y=y, w=60, h=80, flip=flip))
    side = label_side or ("left" if flip else "right")
    text = f"{name}<br>{SIZES[name]}"
    if side == "right":
        labels.append((x + 62, y + 22, 80, 36, text, "left"))
    else:
        labels.append((x - 82, y + 22, 80, 36, text, "right"))
    px = x + 20 if flip else x + 40
    gx = x + 60 if flip else x
    return dict(top=(px, y), bot=(px, y + 80), gate=(gx, y + 40))

def part(svg, x, y, w, h, name, lx, ly, align="left"):
    symbols.append(dict(svg=svg, x=x, y=y, w=w, h=h, flip=False))
    labels.append((lx, ly, 90, 36, name, align))

def wire(*pts):
    wires.append(list(pts))

def dot(x, y):
    dots.append((x, y))

def net(x, y, text, align="center", w=50):
    if align == "left":
        labels.append((x, y - 10, w, 20, f"<b>{text}</b>", "left"))
    elif align == "right":
        labels.append((x - w, y - 10, w, 20, f"<b>{text}</b>", "right"))
    else:
        labels.append((x - w / 2, y - 22, w, 20, f"<b>{text}</b>", "center"))

def to_gnd(p):
    wire(p, (p[0], GND_Y)); dot(p[0], GND_Y)

def to_vdd(p):
    wire(p, (p[0], VDD_Y)); dot(p[0], VDD_Y)

# ---------------------------------------------------------------- bias network
# IREF + MB0 (diode, gate on right)
part(ISRC, 80, 120, 40, 60, f"IREF<br>{VALUES['IREF']}", -14, 132, "right")
to_vdd((100, 120))
mb0 = mos("MB0", "n", 80, 560, flip=True)
wire((100, 180), mb0["top"]); dot(100, 540)
wire((100, 540), (160, 540), (160, 600), mb0["gate"]); to_gnd(mb0["bot"])

# MB2 (PMOS diode -> VB2) over MB1 (sink)
mb2 = mos("MB2", "p", 240, 100, flip=True, label_side="left")
mb1 = mos("MB1", "n", 220, 560, label_side="right")
to_vdd(mb2["top"]); wire(mb2["bot"], mb1["top"])
dot(260, 200); wire((260, 200), (320, 200), (320, 140), mb2["gate"]); net(324, 140, "VB2", "left")
wire(mb0["gate"], mb1["gate"]); dot(160, 600); net(192, 600, "VBN"); to_gnd(mb1["bot"])

# MB4 (PMOS diode -> VCP) over MB3 (sink)
mb4 = mos("MB4", "p", 460, 100, flip=True, label_side="left")
mb3 = mos("MB3", "n", 440, 560, label_side="right")
to_vdd(mb4["top"]); wire(mb4["bot"], mb3["top"])
dot(480, 200); wire((480, 200), (540, 200), (540, 140), mb4["gate"]); net(544, 140, "VCP", "left")
dot(540, 200); wire((540, 200), (600, 200), (600, 240))
part(CAP_V, 580, 240, 40, 40, f"Cbp<br>{VALUES['Cbp']}", 624, 242)
to_gnd((600, 280))
wire(mb3["gate"], (420, 600)); net(418, 600, "VBN", "right"); to_gnd(mb3["bot"])

# MB5 (PMOS source) over MB6 (NMOS diode -> VCN)
mb5 = mos("MB5", "p", 700, 100, label_side="right")
mb6 = mos("MB6", "n", 720, 560, flip=True, label_side="left")
to_vdd(mb5["top"]); wire(mb5["gate"], (670, 140)); net(668, 140, "VB2", "right")
wire(mb5["bot"], mb6["top"]); dot(740, 540)
wire((740, 540), (800, 540), (800, 600), mb6["gate"]); net(804, 586, "VCN", "left"); to_gnd(mb6["bot"])
dot(800, 600); wire((800, 600), (800, 680))
part(CAP_V, 780, 680, 40, 40, f"Cbn<br>{VALUES['Cbn']}", 686, 682, "right")
to_gnd((800, 720))

labels.append((116, 690, 140, 20, "<i>Bias network</i>", "left"))

OX = 220  # shift of the core / output sections relative to the original layout
# ---------------------------------------------------------------- input pair + tail
m1 = mos("M1", "n", OX + 680, 600, label_side="left")
labels[-1] = (OX + 598, 662, 80, 36, f"M1<br>{SIZES['M1']}", "right")  # below the VFB label
m2 = mos("M2", "n", OX + 820, 600, label_side="right")
wire(m1["gate"], (OX + 660, 640)); net(OX + 658, 640, "VFB", "right")
wire(m2["gate"], (OX + 800, 640)); net(OX + 798, 640, "VREF", "right", w=46)
wire(m1["bot"], (OX + 720, 700), (OX + 860, 700), m2["bot"]); dot(OX + 790, 700)
net(OX + 812, 690, "tail", "left", w=34)
m0 = mos("M0", "n", OX + 750, 700, label_side="right")
labels[-1] = (OX + 812, 728, 80, 36, f"M0<br>{SIZES['M0']}", "left")
wire(m0["gate"], (OX + 730, 740)); net(OX + 728, 740, "VBN", "right"); to_gnd(m0["bot"])

# ---------------------------------------------------------------- output stacks
XL, XR = OX + 960, OX + 1080   # left column flipped (pins at XL+20), right column normal (pins at XR+40)
pl, pr = XL + 20, XR + 40
m3 = mos("M3", "p", XL, 100, flip=True); m4 = mos("M4", "p", XR, 100)
m5 = mos("M5", "p", XL, 240, flip=True); m6 = mos("M6", "p", XR, 240)
m7 = mos("M7", "n", XL, 400, flip=True); m8 = mos("M8", "n", XR, 400)
m9 = mos("M9", "n", XL, 540, flip=True); m10 = mos("M10", "n", XR, 540)
for a, b, name in [(m3, m4, "VB2"), (m5, m6, "VCP"), (m7, m8, "VCN"), (m9, m10, "a")]:
    wire(a["gate"], b["gate"]); net((a["gate"][0] + b["gate"][0]) / 2, a["gate"][1], name)
for top in (m3, m4):
    to_vdd(top["top"])
for bot in (m9, m10):
    to_gnd(bot["bot"])
wire(m3["bot"], m5["top"]); wire(m4["bot"], m6["top"])
wire(m5["bot"], m7["top"]); wire(m6["bot"], m8["top"])
wire(m7["bot"], m9["top"]); wire(m8["bot"], m10["top"])

# fold nodes: input drains -> f1, f2
wire(m1["top"], (OX + 720, 205), (pl, 205)); dot(pl, 205); net(pl - 6, 196, "f1", "right", w=24)
wire(m2["top"], (OX + 860, 225), (pr, 225)); dot(pr, 225); net(pr + 4, 236, "f2", "left", w=24)
# node a (mirror diode side) and x1 / x2
dot(pl, 360); net(pl - 6, 360, "a", "right", w=20)
net(pl - 6, 510, "x1", "right", w=24)
dot(pr, 505); net(pr + 4, 494, "x2", "left", w=24)

# ---------------------------------------------------------------- compensation caps
wire((pr, 205), (OX + 1150, 205)); dot(pr, 205)
part(CAP_H, OX + 1150, 185, 40, 40, f"Ccp {VALUES['Ccp']}", OX + 1125, 155, "center")
wire((OX + 1190, 205), (OX + 1205, 205)); net(OX + 1208, 205, "VOUT", "left")
wire((pr, 505), (OX + 1150, 505))
part(CAP_H, OX + 1150, 485, 40, 40, f"Ccn {VALUES['Ccn']}", OX + 1125, 455, "center")
wire((OX + 1190, 505), (OX + 1205, 505)); net(OX + 1208, 505, "VOUT", "left")

# PSRR trim and overshoot caps (connected by net label)
for i, (name, left, right) in enumerate([("Ctl", "VOUT", "tail"), ("Cff", "VIN", "x2"), ("Cf1", "f1", "GND")]):
    y = 630 + 60 * i
    net(OX + 1146, y, left, "right", w=40)
    wire((OX + 1150, y), (OX + 1170, y))
    part(CAP_H, OX + 1170, y - 20, 40, 40, f"{name} {VALUES[name]}", OX + 1145, y + 8, "center")
    wire((OX + 1210, y), (OX + 1230, y)); net(OX + 1234, y, right, "left", w=40)

# ---------------------------------------------------------------- pass device + output network
dot(pr, 360); wire((pr, 360), (OX + 1280, 360), (OX + 1280, 140), (OX + 1320, 140))
net(OX + 1240, 360, "gate")
mp = mos("MP", "p", OX + 1320, 100, label_side="right")
to_vdd(mp["top"])
VO_Y = 300
wire(mp["bot"], (OX + 1360, VO_Y), (OX + 1640, VO_Y)); dot(OX + 1360, VO_Y)
net(OX + 1645, VO_Y, "VOUT", "left")
# R1 / R2 divider
dot(OX + 1450, VO_Y); wire((OX + 1450, VO_Y), (OX + 1450, 330))
part(RES_V, OX + 1440, 330, 20, 60, f"R1<br>{VALUES['R1']}", OX + 1465, 342)
wire((OX + 1450, 390), (OX + 1450, 430)); dot(OX + 1450, 410); net(OX + 1440, 410, "VFB", "right")
part(RES_V, OX + 1440, 430, 20, 60, f"R2<br>{VALUES['R2']}", OX + 1465, 442)
to_gnd((OX + 1450, 490))
# CL
dot(OX + 1540, VO_Y); wire((OX + 1540, VO_Y), (OX + 1540, 400))
part(CAP_V, OX + 1520, 400, 40, 40, f"CL<br>{VALUES['CL']}", OX + 1565, 402)
to_gnd((OX + 1540, 440))
# IL
wire((OX + 1630, VO_Y), (OX + 1630, 380))
part(ISRC, OX + 1610, 380, 40, 60, f"IL<br>{VALUES['IL']}", OX + 1655, 392)
to_gnd((OX + 1630, 440))

# ---------------------------------------------------------------- rails + title
wire((60, VDD_Y), (OX + 1380, VDD_Y)); net(OX + 1385, VDD_Y, "VIN = 5 V", "left", w=80)
wire((60, GND_Y), (OX + 1660, GND_Y)); net(OX + 1665, GND_Y, "GND", "left")
labels.append((60, 860, 900, 20,
               "Folded-cascode LDO. W/L in µm. I<sub>T</sub> = 25 µA, I<sub>B</sub> = 22 µA; "
               "bias branches: VB2 1.5 µA, VCP 0.5 µA, VCN 0.5 µA. Added capacitance 30 pF.", "left"))

# ---------------------------------------------------------------- writers
def write_drawio(path):
    cells, n = [], 2
    def nid():
        nonlocal n; n += 1; return f"c{n}"
    for s in symbols:
        style = f"shape=image;image=data:image/svg+xml,{b64(s['svg'])};imageAspect=0;imageBackground=#FFFFFF;"
        if s["flip"]:
            style += "flipH=1;"
        cells.append(f'<mxCell id="{nid()}" value="" style="{style}" vertex="1" parent="1">'
                     f'<mxGeometry x="{s["x"]}" y="{s["y"]}" width="{s["w"]}" height="{s["h"]}" as="geometry"/></mxCell>')
    for pts in wires:
        src, tgt, mid = pts[0], pts[-1], pts[1:-1]
        mid_xml = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in mid)
        arr = f'<Array as="points">{mid_xml}</Array>' if mid else ""
        cells.append(f'<mxCell id="{nid()}" style="endArrow=none;html=1;rounded=0;strokeWidth={STROKE};strokeColor=#000000;" edge="1" parent="1">'
                     f'<mxGeometry relative="1" as="geometry"><mxPoint x="{src[0]}" y="{src[1]}" as="sourcePoint"/>'
                     f'<mxPoint x="{tgt[0]}" y="{tgt[1]}" as="targetPoint"/>{arr}</mxGeometry></mxCell>')
    for x, y in dots:
        cells.append(f'<mxCell id="{nid()}" value="" style="ellipse;fillColor=#000000;strokeColor=#000000;" vertex="1" parent="1">'
                     f'<mxGeometry x="{x-4}" y="{y-4}" width="8" height="8" as="geometry"/></mxCell>')
    for x, y, w, h, text, align in labels:
        cells.append(f'<mxCell id="{nid()}" value="{escape(text, {chr(34): "&quot;"})}" '
                     f'style="text;html=1;align={align};verticalAlign=middle;fontSize=12;fontFamily=Helvetica;fontColor=#000000;" vertex="1" parent="1">'
                     f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
    xml = ('<mxfile host="app.diagrams.net"><diagram name="LDO" id="ldo">'
           '<mxGraphModel background="#FFFFFF" grid="1" gridSize="10" page="1" pageWidth="2000" pageHeight="920" arrows="0">'
           '<root><mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) +
           '</root></mxGraphModel></diagram></mxfile>')
    open(path, "w").write(xml)

def write_svg(path):
    import re
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="2000" height="900" viewBox="-20 0 2000 900" '
           'font-family="Helvetica, Arial, sans-serif" font-size="12"><rect width="100%" height="100%" fill="white"/>']
    for s in symbols:
        inner = re.sub(r"^<svg[^>]*>|</svg>$", "", s["svg"])
        tf = f'translate({s["x"] + s["w"]},{s["y"]}) scale(-1,1)' if s["flip"] else f'translate({s["x"]},{s["y"]})'
        out.append(f'<g transform="{tf}">{inner}</g>')
    for pts in wires:
        out.append('<polyline points="' + " ".join(f"{x},{y}" for x, y in pts) +
                   f'" stroke="black" stroke-width="{STROKE}" fill="none"/>')
    for x, y in dots:
        out.append(f'<circle cx="{x}" cy="{y}" r="4" fill="black"/>')
    for x, y, w, h, text, align in labels:
        parts = text.split("<br>")
        anchor = {"left": "start", "right": "end", "center": "middle"}[align]
        tx = {"left": x, "right": x + w, "center": x + w / 2}[align]
        n = len(parts)
        for i, ptxt in enumerate(parts):
            ty = y + h / 2 + (i - (n - 1) / 2) * 14 + 4
            clean = re.sub(r"<sub>(.*?)</sub>", r"\1", ptxt)
            bold = "<b>" in clean
            clean = re.sub(r"</?[bi]>", "", clean)
            weight = ' font-weight="bold"' if bold else ""
            out.append(f'<text x="{tx}" y="{ty}" text-anchor="{anchor}"{weight}>{escape(clean)}</text>')
    out.append("</svg>")
    open(path, "w").write("\n".join(out))

if __name__ == "__main__":
    write_drawio("ldo_schematic.drawio")
    write_svg("ldo_schematic.svg")
    print("wrote ldo_schematic.drawio and ldo_schematic.svg")
