"""Génère le cadran, son aperçu et l'APK signé. Usage : python build.py"""
import base64, math, os, random, re, struct, subprocess, sys, zlib
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RES, OUT = ROOT / "res", ROOT / "build"
SDK = Path(os.environ.get("ANDROID_HOME", Path.home() / "Android/Sdk"))
BT, JAR = SDK / "build-tools/34.0.0", SDK / "platforms/android-34/android.jar"
EDGE = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"

# (nom, principale, accent, éteinte, pouls)
THEMES = [("yellow", "#FCEE0A", "#00F0FF", "#3D3A08", "#FF003C"), ("red", "#FF003C", "#FFFFFF", "#450A18", "#FFFFFF"),
          ("cyan", "#00F0FF", "#FF3D6E", "#063F44", "#FF3D6E"), ("green", "#39FF88", "#FCEE0A", "#0E4424", "#FF3D6E")]
MAIN, ACCENT, DIM, PULSE = (f"[CONFIGURATION.theme.{i}]" for i in range(4))


# ---------- XML du cadran ----------
def text(x, y, w, size, expr, align="START"):
    return f'''<PartText x="{x}" y="{y}" width="{w}" height="{size + 8}"><Text align="{align}" ellipsis="TRUE" maxLines="1">
      <Font family="rajdhani_bold" size="{size}" color="{MAIN}"><Template><![CDATA[%s]]><Parameter expression="{expr}"/></Template></Font></Text></PartText>'''


def image(x, y, size, source="MONOCHROMATIC_IMAGE", tint=ACCENT):
    if source != "MONOCHROMATIC_IMAGE":
        return f'<PartImage x="{x}" y="{y}" width="{size}" height="{size}"><Image resource="[COMPLICATION.{source}]"/></PartImage>'
    # Icône en masque : tintColor garderait les couleurs d'origine des icônes Samsung.
    return f'''<Group name="icon" x="{x}" y="{y}" width="{size}" height="{size}">
      <PartDraw x="0" y="0" width="{size}" height="{size}"><Rectangle x="0" y="0" width="{size}" height="{size}"><Fill color="{tint}"/></Rectangle></PartDraw>
      <PartImage x="0" y="0" width="{size}" height="{size}" renderMode="MASK"><Image resource="[COMPLICATION.{source}]"/></PartImage></Group>'''


def when(name, expr, body, default):
    return (f'<Condition><Expressions><Expression name="{name}"><![CDATA[{expr}]]></Expression></Expressions>'
            f'<Compare expression="{name}">{body}</Compare><Default>{default}</Default></Condition>')


def draw(w, h, *shapes):
    return f'<PartDraw x="0" y="0" width="{w}" height="{h}">{"".join(shapes)}</PartDraw>'


def line(x1, y1, x2, y2, color, thick, extra="", cap="BUTT"):
    return f'<Line startX="{x1}" startY="{y1}" endX="{x2}" endY="{y2}"><Stroke color="{color}" thickness="{thick}" cap="{cap}"/>{extra}</Line>'


def arc(cx, cy, size, start, end, color, thick, dash="", ratio=None):
    dash = f' dashIntervals="{dash}"' if dash else ""
    grow = f'<Transform target="endAngle" value="{start} + {end - start} * {ratio}"/>' if ratio else ""
    return (f'<Arc centerX="{cx}" centerY="{cy}" width="{size}" height="{size}" startAngle="{start}" endAngle="{end}">'
            f'<Stroke color="{color}" thickness="{thick}"{dash}/>{grow}</Arc>')


def with_icon(icon, beside, alone):
    return when("icon", "[COMPLICATION.MONOCHROMATIC_IMAGE] != null", icon + beside, alone)


# Chaque forme reçoit la valeur à écrire et la progression (None si le widget n'en fournit pas).
def gauge(left):
    """Arc le long du bord haut, icône et valeur dessous."""
    x, (start, end), dash = (80, (-66, -6), "9 3") if left else (3, (6, 66), "")
    cx = 205 if left else -10

    def body(value, ratio):
        arcs = [arc(cx, 220, 420, start, end, DIM, 16, dash)]
        if ratio:
            arcs.append(arc(cx, 220, 420, start, end, ACCENT if left else MAIN, 16, dash, ratio))
        return draw(195, 141, *arcs) + with_icon(image(x, 67, 30), text(x + 30, 59, 84 if left else 112, 38, value), text(x, 59, 114, 38, value))
    return body


def dial(value, ratio):
    """Cadran gradué rond ; les graduations deviennent un anneau si le widget a une progression."""
    ring = [arc(54, 54, 97, 0, 359.9, DIM if ratio else ACCENT, 7, "3 9.7")]
    if ratio:
        ring.append(arc(54, 54, 97, 0, 359.9, ACCENT, 7, "", ratio))
    return draw(108, 108, *ring) + with_icon(image(38, 14, 32), text(12, 48, 84, 30, value, "CENTER"), text(10, 35, 88, 30, value, "CENTER"))


def pulse(value, ratio):
    """Cardio : cœur animé, chiffre et tracé décoratif ; icône et barre si le widget a une progression."""
    if ratio:
        grow = f'<Transform target="endX" value="6 + 130 * {ratio}"/>'
        return (draw(150, 106, line(6, 76, 136, 76, DIM, 8), line(6, 76, 136, 76, PULSE, 8, grow))
                + with_icon(image(16, 8, 36, tint=PULSE), text(60, -4, 90, 52, value), text(6, -4, 140, 52, value)))
    ecg = [(2, 83), (30, 83), (42, 75), (53, 88), (67, 60), (83, 102), (94, 83), (142, 83)]
    trace = [line(*a, *b, PULSE, 4.5, cap="ROUND") for a, b in zip(ecg, ecg[1:])]
    heart = f'''<PartAnimatedImage x="12" y="4" width="44" height="44" tintColor="{PULSE}">
        <AnimationController play="ON_NEXT_SECOND" afterPlaying="FIRST_FRAME"/>
        <SequenceImages frameRate="10">{frames(["heart_0", "heart_1", "heart_1", "heart_0"])}</SequenceImages></PartAnimatedImage>'''
    return draw(150, 106, *trace) + heart + text(60, -6, 90, 58, value)


# (id, nom, x, y, largeur, hauteur, forme, x/y/taille d'une image seule, source par défaut, type par défaut)
# shortcut: le format n'a pas de source météo système ; WEATHER vise celle de Samsung, sinon lever/coucher du soleil.
WEATHER = "com.samsung.android.watch.weather/com.samsung.android.watch.weather.complication.WeatherComplicationService"
SLOTS = [(1, "slot_gauge_left", 20, 5, 195, 141, gauge(True), (100, 60, 44), "WATCH_BATTERY", "RANGED_VALUE"),
         (2, "slot_gauge_right", 235, 5, 195, 141, gauge(False), (40, 60, 44), "STEP_COUNT", "GOAL_PROGRESS"),
         (3, "slot_dial", 92, 304, 108, 108, dial, (28, 28, 52), "SUNRISE_SUNSET", "SHORT_TEXT"),
         (4, "slot_pulse", 222, 308, 150, 106, pulse, (45, 10, 60), "HEART_RATE", "SHORT_TEXT")]


def slot(id_, name, x, y, w, h, shape, icon_box, source, type_):
    c = "[COMPLICATION.%s]"
    ranged = f"(clamp({c % 'RANGED_VALUE_VALUE'}, {c % 'RANGED_VALUE_MIN'}, {c % 'RANGED_VALUE_MAX'}) - {c % 'RANGED_VALUE_MIN'}) / ({c % 'RANGED_VALUE_MAX'} - {c % 'RANGED_VALUE_MIN'})"
    goal = f"clamp({c % 'GOAL_PROGRESS_VALUE'} / {c % 'GOAL_PROGRESS_TARGET_VALUE'}, 0, 1)"
    # Le texte est facultatif pour ces deux types : on affiche alors la valeur brute.
    or_value = lambda v, ratio: when("text", "[COMPLICATION.TEXT] != null", shape(c % "TEXT", ratio), shape(f"round({c % v})", ratio))
    types = {
        "SHORT_TEXT": shape(c % "TEXT", None),
        "RANGED_VALUE": or_value("RANGED_VALUE_VALUE", ranged),
        "GOAL_PROGRESS": or_value("GOAL_PROGRESS_VALUE", goal),
        "MONOCHROMATIC_IMAGE": image(*icon_box, tint=MAIN),
        "SMALL_IMAGE": image(*icon_box, "SMALL_IMAGE"),
    }
    primary = f' primaryProvider="{WEATHER}" primaryProviderType="SHORT_TEXT"' if name == "slot_dial" else ""
    body = "".join(f'<Complication type="{t}">{b}</Complication>' for t, b in types.items())
    return f'''<ComplicationSlot slotId="{id_}" name="{name}" displayName="{name}" x="{x}" y="{y}" width="{w}" height="{h}" supportedTypes="{" ".join(types)} EMPTY">
      <DefaultProviderPolicy{primary} defaultSystemProvider="{source}" defaultSystemProviderType="{type_}"/>
      <BoundingBox x="0" y="0" width="{w}" height="{h}"/>{body}<Variant mode="AMBIENT" target="alpha" value="0"/></ComplicationSlot>'''


def clock(x, y, w, h, fmt, size, color, extra=""):
    return f'''<DigitalClock x="{x}" y="{y}" width="{w}" height="{h}"{' alpha="0"' if extra else ""}>{extra}<TimeText x="0" y="0" width="{w}" height="{h}" format="{fmt}" hourFormat="24" align="CENTER">
      <Font family="chakra_petch_bold" size="{size}" color="{color}"/></TimeText></DigitalClock>'''


def frames(names):
    return "".join(f'<Image resource="{n}"/>' for n in names)


def watchface():
    options = "".join(f'<ColorOption id="{i}" displayName="theme_{n}" colors="{" ".join(colors)}"/>'
                      for i, (n, *colors) in enumerate(THEMES))
    seconds = lambda color, extra="": (f'<Line startX="34" startY="285" endX="406" endY="285">'
                                       f'<Stroke color="{color}" thickness="8" dashIntervals="4.2 2"/>{extra}</Line>')
    return f'''<?xml version="1.0" encoding="utf-8"?>
<!-- Généré par build.py : ne pas modifier à la main. -->
<WatchFace width="450" height="450" clipShape="CIRCLE">
  <Metadata key="CLOCK_TYPE" value="DIGITAL"/>
  <Metadata key="PREVIEW_TIME" value="21:47:38"/>
  <UserConfigurations><ColorConfiguration id="theme" displayName="theme_label" defaultValue="0">{options}</ColorConfiguration></UserConfigurations>
  <Scene backgroundColor="#000000">
    <Group name="interactive" x="0" y="0" width="450" height="450">
      <Variant mode="AMBIENT" target="alpha" value="0"/>
      <PartDraw x="0" y="0" width="450" height="450">
        <Rectangle x="0" y="150" width="372" height="118"><Fill color="{MAIN}"/></Rectangle>
        <Line startX="396" startY="244" endX="348" endY="292"><Stroke color="#000000" thickness="40"/></Line>
        {seconds(DIM)}{seconds(ACCENT, '<Transform target="endX" value="34 + 6.2 * ([SECOND] + 1)"/>')}
      </PartDraw>
      <PartText x="30" y="111" width="320" height="38"><Text align="CENTER" maxLines="1"><Font family="rajdhani_bold" size="30" color="{MAIN}"><Upper><Template><![CDATA[%s %s %s]]><Parameter expression="[DAY_OF_WEEK_S]"/><Parameter expression="[DAY]"/><Parameter expression="[MONTH_S]"/></Template></Upper></Font></Text></PartText>
      {clock(18, 150, 336, 118, "hh:mm", 118, "#00C8D7")}
      {clock(26, 150, 336, 118, "hh:mm", 118, "#FF003C")}
      {clock(22, 150, 336, 118, "hh:mm", 118, "#000000")}
      {clock(378, 180, 66, 60, "ss", 46, MAIN)}
      <PartAnimatedImage x="0" y="140" width="450" height="138">
        <AnimationController play="ON_VISIBLE" beforePlaying="HIDE" afterPlaying="HIDE"/>
        <SequenceImages frameRate="20">{frames(f"glitch_{i}" for i in range(8))}</SequenceImages>
      </PartAnimatedImage>
    </Group>
    {"".join(slot(*s) for s in SLOTS)}
    {clock(57, 166, 336, 118, "hh:mm", 110, MAIN, '<Variant mode="AMBIENT" target="alpha" value="255"/>')}
  </Scene>
</WatchFace>
'''


# ---------- Images (PNG écrits à la main, sans dépendance) ----------
def png(path, w, h, pixels):
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    rows = b"".join(b"\0" + bytes(pixels[y * w * 4:(y + 1) * w * 4]) for y in range(h))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def draw_images():
    # Cœur : deux disques et un losange, dans un repère de 28 unités, lissé par 4 x 4 échantillons.
    def inside(x, y):
        return (min((x - 9) ** 2, (x - 19) ** 2) + (y - 10.5) ** 2 <= 37.2
                or 4 <= x <= 24 and 14 - .7 * (10 - abs(x - 14)) <= y <= 24 - abs(x - 14))
    for i, scale in enumerate((36 / 28, 44 / 28)):
        px = bytearray()
        for y in range(44):
            for x in range(44):
                hits = sum(inside((x + (a + .5) / 4 - 22) / scale + 14, (y + (b + .5) / 4 - 22) / scale + 14) for a in range(4) for b in range(4))
                px += bytes((255, 255, 255, hits * 255 // 16))
        png(RES / f"drawable-nodpi/heart_{i}.png", 44, 44, px)
    rnd = random.Random(2077)
    colors = [b"\x00\xf0\xff\xff", b"\xff\x00\x3c\xff", b"\x00\x00\x00\xff", b"\xff\xff\xff\xff"]
    for i in range(8):
        px = bytearray(450 * 138 * 4)
        for _ in range((14, 11, 3, 12, 8, 2, 6, 2)[i]):
            x, y = rnd.randrange(-40, 380), rnd.randrange(0, 126)
            w, h, c = rnd.randrange(30, 260), rnd.choice((2, 3, 5, 9, 12)), rnd.choice(colors)
            x0, x1 = max(x, 0), min(x + w, 450)
            for row in range(y, y + h):
                px[(row * 450 + x0) * 4:(row * 450 + x1) * 4] = c * (x1 - x0)
        png(RES / f"drawable-nodpi/glitch_{i}.png", 450, 138, px)


# ---------- Aperçu : rend le XML ci-dessus en SVG avec des données d'exemple ----------
HEART = "M14 24 4 14a6 6 0 0 1 10-7 6 6 0 0 1 10 7z"
ICONS = {"1": "M9 5h3V2h4v3h3v20H9z", "2": "M7 3h6v11l8 4v5H7z",
         "3": "M8 20a5 5 0 0 1 0-10 7 7 0 0 1 13-1 5.500 5.500 0 0 1 0 11z", "4": HEART}
SAMPLE = {"1": {"TEXT": "84", "RANGED_VALUE_VALUE": 84, "RANGED_VALUE_MIN": 0, "RANGED_VALUE_MAX": 100},
          "2": {"TEXT": "6420", "GOAL_PROGRESS_VALUE": 6420, "GOAL_PROGRESS_TARGET_VALUE": 10000},
          "3": {"TEXT": "12°"}, "4": {"TEXT": "72"}}
SAMPLE_TYPE = {str(s[0]): s[-1] for s in SLOTS}


def render(theme, ambient=False):
    base = {"SECOND": 38, "DAY": 26, "DAY_OF_WEEK_S": "sam.", "MONTH_S": "déc.",
            **{f"CONFIGURATION.theme.{i}": c for i, c in enumerate(THEMES[theme][1:])}}

    def ev(expr, data):
        code = re.sub(r"\[([\w.]+)\]", lambda m: repr(data.get(m[1])), expr).replace("null", "None").replace("&&", " and ")
        return eval(code, {"clamp": lambda v, a, b: max(a, min(v, b)), "round": round})

    color = lambda v, d: d[v[1:-1]] if v.startswith("[") else v
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;")

    def glyphs(s, font, w, h, align):
        x, anchor = (w / 2, "middle") if align == "CENTER" else (0, "start")
        size = float(font.get("size"))
        return (f'<text x="{x}" y="{h / 2 + size * .34}" text-anchor="{anchor}" font-family="{font.get("family")}" '
                f'font-size="{size}" fill="%s">{esc(s)}</text>')

    def walk(el, d):
        kids = lambda: "".join(walk(k, d) for k in el)
        attr = {k: v for k, v in el.attrib.items()}
        for t in el.findall("Transform"):
            attr[t.get("target")] = ev(t.get("value"), d)
        for v in el.findall("Variant"):
            if ambient:
                attr[v.get("target")] = v.get("value")
        if attr.get("alpha") == "0":
            return ""
        w, h = float(attr.get("width", 0)), float(attr.get("height", 0))
        box = lambda s: f'<svg x="{attr["x"]}" y="{attr["y"]}" width="{w}" height="{h}">{s}</svg>'
        if el.tag == "Condition":
            exprs = {e.get("name"): e.text for e in el.find("Expressions")}
            for c in el.findall("Compare"):
                if ev(exprs[c.get("expression")], d):
                    return "".join(walk(k, d) for k in c)
            return "".join(walk(k, d) for k in el.find("Default"))
        if el.tag == "ComplicationSlot":
            id_ = el.get("slotId")
            d = {**d, "id": id_, "COMPLICATION.MONOCHROMATIC_IMAGE": "icon",
                 **{f"COMPLICATION.{k}": v for k, v in SAMPLE[id_].items()}}
            c = next(c for c in el.findall("Complication") if c.get("type") == SAMPLE_TYPE[id_])
            return box("".join(walk(k, d) for k in c))
        if el.tag == "Group" and el.get("name") == "icon":
            fill = color(el.find(".//Fill").get("color"), d)
            return box(f'<path transform="scale({w / 28})" d="{ICONS[d["id"]]}" fill="{fill}"/>')
        if el.tag in ("Group", "PartDraw"):
            return box(kids())
        if el.tag == "Rectangle":
            return f'<rect x="{attr["x"]}" y="{attr["y"]}" width="{w}" height="{h}" fill="{color(el.find("Fill").get("color"), d)}"/>'
        if el.tag == "Line":
            s = el.find("Stroke")
            return (f'<line x1="{attr["startX"]}" y1="{attr["startY"]}" x2="{attr["endX"]}" y2="{attr["endY"]}" stroke="{color(s.get("color"), d)}" '
                    f'stroke-width="{s.get("thickness")}" stroke-dasharray="{s.get("dashIntervals", "none")}" stroke-linecap="{s.get("cap", "BUTT").lower()}"/>')
        if el.tag == "Arc":
            s, r = el.find("Stroke"), w / 2
            a, b = (math.radians(float(attr[k])) for k in ("startAngle", "endAngle"))
            x, y = float(attr["centerX"]), float(attr["centerY"])
            return (f'<path d="M{x + r * math.sin(a)} {y - r * math.cos(a)}A{r} {r} 0 {int(b - a > math.pi)} 1 {x + r * math.sin(b)} {y - r * math.cos(b)}" '
                    f'fill="none" stroke="{color(s.get("color"), d)}" stroke-width="{s.get("thickness")}" stroke-dasharray="{s.get("dashIntervals", "none")}"/>')
        if el.tag == "DigitalClock":
            t = el.find("TimeText")
            f = t.find("Font")
            return box(glyphs({"hh:mm": "21:47", "ss": "38"}[t.get("format")], f, w, h, "CENTER") % color(f.get("color"), d))
        if el.tag == "PartText":
            f = el.find(".//Font")
            tpl = f.find(".//Template")
            s = tpl.text.strip() % tuple(ev(p.get("expression"), d) for p in tpl)
            return box(glyphs(s.upper() if f.find("Upper") is not None else s, f, w, h, el.find("Text").get("align")) % color(f.get("color"), d))
        if el.tag == "PartAnimatedImage" and "tintColor" in attr:
            return box(f'<path transform="translate(4 4) scale({36 / 28})" d="{HEART}" fill="{color(attr["tintColor"], d)}"/>')
        return ""

    scene = ET.parse(RES / "raw/watchface.xml").getroot().find("Scene")
    return "".join(walk(e, base) for e in scene)


def shot(name, w, h, body):
    fonts = "".join(f"@font-face{{font-family:{f.stem};src:url(data:font/ttf;base64,{base64.b64encode(f.read_bytes()).decode()})}}"
                    for f in (RES / "font").glob("*.ttf"))
    html = OUT / f"{name}.html"
    html.write_text(f"<!doctype html><meta charset=utf-8><style>{fonts}body{{margin:0;background:#17181c}}</style>"
                    f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}">{body}</svg>', "utf-8")
    png_path = OUT / f"{name}.png"
    png_path.unlink(missing_ok=True)
    run(EDGE, "--headless=new", "--disable-gpu", f"--user-data-dir={OUT / 'edge'}", "--hide-scrollbars",
        f"--window-size={w},{h}", f"--screenshot={png_path}", html.as_uri(), quiet=True)
    assert png_path.exists(), f"aperçu non généré : {png_path}"
    return png_path


def previews():
    face = lambda i, x, y, s, amb=False: (f'<g transform="translate({x} {y}) scale({s})"><clipPath id="c{i}{amb}"><circle cx="225" cy="225" r="225"/></clipPath>'
                                          f'<circle cx="225" cy="225" r="233" fill="#3a3c43"/><g clip-path="url(#c{i}{amb})"><rect width="450" height="450"/>{render(i, amb)}</g></g>')
    png_path = shot("preview", 450, 450, f'<rect width="450" height="450"/>{render(0)}')
    (RES / "drawable-nodpi/preview.png").write_bytes(png_path.read_bytes())
    note = lambda x, y, anchor, title, sub, x1, y1, x2, y2: (
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#8b8e99" stroke-width="2"/>'
        f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="rajdhani_bold" font-size="28" fill="#fff">{title}</text>'
        f'<text x="{x}" y="{y + 26}" text-anchor="{anchor}" font-family="rajdhani_bold" font-size="21" fill="#b4b7c2">{sub}</text>')
    small = "".join(face(i, 1010, 30 + (i - 1) * 222, .44) for i in (1, 2, 3))
    png_path = shot("apercu-emplacements", 1240, 700, face(0, 275, 125, 1) + small
         + note(250, 110, "end", "1. Batterie", "arc segmenté", 262, 110, 335, 185)
         + note(735, 95, "start", "2. Pas", "arc d'objectif", 725, 95, 660, 180)
         + note(250, 520, "end", "3. Météo", "cadran gradué", 262, 510, 362, 485)
         + note(750, 590, "start", "4. Cardio", "chiffre et tracé", 742, 580, 645, 515))
    (ROOT / "maquettes/apercu.png").write_bytes(png_path.read_bytes())
    names = {e.get("name"): e.text for e in ET.parse(RES / "values/strings.xml").getroot()}
    grid = "".join(face(i, 40 + i % 2 * 530, 30 + i // 2 * 560, 1)
                   + f'<text x="{265 + i % 2 * 530}" y="{535 + i // 2 * 560}" text-anchor="middle" font-family="rajdhani_bold" '
                     f'font-size="36" fill="#fff">{names["theme_" + t[0]]}</text>' for i, t in enumerate(THEMES))
    png_path = shot("couleurs", 1060, 560 * ((len(THEMES) + 1) // 2), grid)
    (ROOT / "maquettes/couleurs.png").write_bytes(png_path.read_bytes())


# ---------- Compilation ----------
def run(*cmd, quiet=False):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, errors="replace")
    if r.returncode:
        sys.exit(f"ÉCHEC : {cmd[0]}\n{r.stdout}{r.stderr}")
    if not quiet and r.stdout.strip():
        print(r.stdout.strip())


def apk():
    key, final = ROOT / "debug.keystore", OUT / "cadran-cyberpunk.apk"
    if not key.exists():
        run("keytool", "-genkeypair", "-keystore", key, "-storepass", "android", "-keypass", "android", "-alias", "debug",
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000", "-dname", "CN=Debug", quiet=True)
    run(BT / "aapt2.exe", "compile", "--dir", RES, "-o", OUT / "res.zip")
    run(BT / "aapt2.exe", "link", "-I", JAR, "--manifest", ROOT / "AndroidManifest.xml", "-o", OUT / "raw.apk", OUT / "res.zip")
    run(BT / "zipalign.exe", "-f", "4", OUT / "raw.apk", final)
    lib = BT / "lib/apksigner.jar"
    run("java", "-jar", lib, "sign", "--ks", key, "--ks-pass", "pass:android", final)
    run("java", "-jar", lib, "verify", final)
    print("OK", final)


if __name__ == "__main__":
    for d in (RES / "raw", RES / "drawable-nodpi", OUT):
        d.mkdir(parents=True, exist_ok=True)
    xml = watchface()
    ET.fromstring(xml.encode())
    (RES / "raw/watchface.xml").write_text(xml, "utf-8", newline="\n")
    draw_images()
    previews()
    apk()
