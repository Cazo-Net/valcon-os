#!/usr/bin/env python3
"""Turn each palette in this folder into a complete Plasma theme.

usage: generate.py OUTPUT_DIR

For every NAME.toml this writes a color scheme, a Konsole profile, colors for code and a global
theme that ties them together. To add a theme, add a .toml file. Its wallpaper is the picture of that
name from wallpapers/generate.py, which has to run before this.
"""
import base64
import io
import json
import pathlib
import re
import sys
import tomllib

from PIL import Image

from drawing import HEIGHT, WIDTH, falcon_color, mix, rgb, svg

HERE = pathlib.Path(__file__).resolve().parent
# The image build copies this folder next to art.
LOGO = next(folder / "art/logo.svg" for folder in HERE.parents if (folder / "art/logo.svg").is_file())
FALCON = "".join(f"<path{path}/>" for path in re.findall(r' d="[^"]*"', LOGO.read_text()))
OUT = pathlib.Path(sys.argv[1]) / "usr/share"


def kde(color):
    return ",".join(map(str, rgb(color)))


def write(path, text):
    path = OUT / path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def toward_text(t, share):
    """The window color with a share of the text color: lines, headers and other quiet parts."""
    return mix(t["ui"]["window"], t["ui"]["text"], share)


def preview(t):
    """The theme's wallpaper with a simple drawing of the bar and a terminal."""
    u, mark = t["ui"], falcon_color(t)
    line = f'stroke="{toward_text(t, .2)}" stroke-width="6"'

    def words(x, y, wide, color, high=26):
        return f'<rect x="{x}" y="{y}" width="{wide}" height="{high}" rx="{high / 2}" fill="{color}"/>'

    def falcon(x, y, wide):
        return f'<g transform="translate({x} {y}) scale({wide / 800:.3f}) translate(-54 -60)" fill="{mark}">{FALCON}</g>'

    def prompt(y, *command):
        x, drawn = 1000, words(870, y, 100, u["text"])
        drawn += f'<path d="M{x} {y - 5} l18 18 l-18 18" fill="none" stroke="{mark}" stroke-width="11"/>'
        for wide in command:
            drawn += words(x + 60, y, wide, mix(u["view"], u["text"], .7))
            x += wide + 30
        return drawn + ("" if command else f'<rect x="{x + 60}" y="{y - 13}" width="30" height="52" fill="{mark}"/>')

    picture = io.BytesIO()
    Image.open(OUT / f"wallpapers/Valcon{t['wallpaper']['name']}/contents/images/1920x1080.jpg").resize((960, 540), Image.Resampling.LANCZOS).save(picture, "PNG")
    body = f'<image width="{WIDTH}" height="{HEIGHT}" href="data:image/png;base64,{base64.b64encode(picture.getvalue()).decode()}"/>'
    # The bar in its three pieces: the falcon and the applications, the clock, the status icons
    for x, wide in ((30, 860), (1720, 400), (3310, 500)):
        body += f'<rect x="{x}" y="1960" width="{wide}" height="170" rx="46" fill="{u["window"]}" {line}/>'
    body += falcon(68, 2005, 100)
    body += "".join(f'<rect x="{212 + i * 135}" y="1995" width="100" height="100" rx="24" fill="{toward_text(t, .2)}"/>' for i in range(5))
    body += words(1800, 2018, 240, u["text"]) + words(1830, 2062, 180, u["muted"], 18)
    body += "".join(f'<circle cx="{3385 + i * 88}" cy="2045" r="19" fill="{u["muted"]}"/>' for i in range(5))
    # The terminal is one sheet, with its title in the middle
    body += f'<rect x="800" y="380" width="2240" height="1300" rx="40" fill="{u["view"]}" {line}/>'
    body += words(1820, 440, 200, u["muted"], 22) + "".join(f'<circle cx="{x}" cy="451" r="13" fill="{u["muted"]}"/>' for x in (2800, 2880, 2960))
    body += falcon(870, 580, 270)
    for i, wide in enumerate((420, 340, 380)):
        body += words(1220, 600 + i * 75, wide, u["muted"] if i else u["text"])
    body += prompt(890, 200, 160, 300)
    for i, wide in enumerate((560, 420, 640)):
        body += words(870, 975 + i * 85, wide, u["muted"])
    return svg(body + prompt(1230), 960, 540)


def color_scheme(t, scheme):
    u, ansi = t["ui"], t["ansi"]
    alternate = toward_text(t, .035)
    header = toward_text(t, .016 if t["dark"] else .02)
    quiet = mix(u["muted"], u["text"], .55)

    def group(name, background, alt, text=u["text"], muted=u["muted"], accent=falcon_color(t), link=ansi["blue"]):
        values = {"BackgroundNormal": background, "BackgroundAlternate": alt,
                  "DecorationFocus": u["accent"], "DecorationHover": u["accent"],
                  "ForegroundNormal": text, "ForegroundInactive": muted, "ForegroundActive": accent,
                  "ForegroundLink": link, "ForegroundVisited": muted, "ForegroundNegative": ansi["red"],
                  "ForegroundNeutral": ansi["yellow"], "ForegroundPositive": ansi["green"]}
        return f"[Colors:{name}]\n" + "".join(f"{k}={kde(v)}\n" for k, v in values.items()) + "\n"

    on = u["on_accent"]
    darker = 2 if t["dark"] else 0      # what is disabled gets darker, but on ivory that would look yellow
    return (
        "[ColorEffects:Disabled]\nColor=56,56,56\nColorAmount=0\nColorEffect=0\nContrastAmount=0.65\n"
        f"ContrastEffect=1\nIntensityAmount=0.1\nIntensityEffect={darker}\n\n"
        "[ColorEffects:Inactive]\nEnable=false\n\n"
        + group("Button", u["button"], alternate) + group("Complementary", u["window"], alternate)
        + group("Header", header, u["window"]) + group("Header][Inactive", u["window"], header)
        + group("Selection", u["accent"], u["accent"], on, mix(on, u["accent"], .3), on, on)
        + group("Tooltip", u["window"], alternate) + group("View", u["view"], mix(u["view"], u["text"], .03))
        + group("Window", u["window"], alternate)
        + f"[General]\nColorScheme={scheme}\nName=Valcon {t['name']}\n\n[KDE]\ncontrast=4\n\n"
        f"[WM]\nactiveBackground={kde(header)}\nactiveBlend={kde(u['text'])}\nactiveForeground={kde(u['text'])}\n"
        f"inactiveBackground={kde(header)}\ninactiveBlend={kde(quiet)}\ninactiveForeground={kde(quiet)}\n")


def konsole(t, scheme):
    u, ansi = t["ui"], t["ansi"]
    black, white = (u["button"], mix(u["text"], u["muted"], .4)) if t["dark"] else (u["text"], u["muted"])
    colors = {"Background": u["view"], "Foreground": u["text"], "Color0": black,
              **{f"Color{i}": c for i, c in enumerate(ansi.values(), 1)}, "Color7": white}
    toward = "#FFFFFF" if t["dark"] else "#000000"
    text = ""
    for name, c in colors.items():
        # The arrow of the prompt and the falcon are bright yellow, so that has the color of the theme's falcon.
        bright = {"Background": c, "Color0": mix(c, u["muted"], .8), "Color3": falcon_color(t)}.get(name) or mix(c, toward, .3)
        text += f"[{name}]\nColor={kde(c)}\n\n[{name}Intense]\nColor={kde(bright)}\n\n"
        faint = u["muted"] if name == "Foreground" else c if name == "Background" else mix(c, u["view"], .25 if t["dark"] else .1)
        text += f"[{name}Faint]\nColor={kde(faint)}\n\n"
    write(f"konsole/{scheme}.colorscheme",
          text + f"[General]\nDescription=Valcon {t['name']}\nOpacity=1\nBlur=false\n")
    write(f"konsole/{scheme}.profile",
          f"[Appearance]\nColorScheme={scheme}\nFont=JetBrains Mono,11.25,-1,5,400,0,0,0,0,0,0,0,0,0,0,1\nLineSpacing=5\n\n"
          f"[General]\nName={scheme}\nParent=FALLBACK/\nLocalTabTitleFormat=%d\nTerminalColumns=110\nTerminalRows=20\nTerminalMargin=18\n\n[Scrolling]\nScrollBarPosition=2\nHighlightScrolledLines=false\n\n"
          f"[Cursor Options]\nCursorShape=0\nUseCustomCursorColor=true\nCustomCursorColor={kde(falcon_color(t))}\n\n"
          "[Interaction Options]\nAutoCopySelectedText=true\n")


def code(t):
    """Colors for the editor. It takes the ones whose background is that of the desktop's color scheme."""
    u, a = t["ui"], t["ansi"]
    view, text = u["view"], u["text"]

    def on(color, amount):
        return mix(view, color, amount)

    def style(color, **more):
        return {"text-color": color, "selected-text-color": text, **more}

    bold, slanted = {"bold": True}, {"italic": True}
    quiet = mix(u["muted"], text, .1)
    styles = {
        "Normal": style(text), "Operator": style(mix(text, u["muted"], .45)), "Variable": style(mix(text, a["cyan"], .45)),
        "Keyword": style(a["magenta"]), "ControlFlow": style(a["magenta"], **bold), "Import": style(a["magenta"]),
        "Function": style(a["blue"]), "Extension": style(a["blue"]), "BuiltIn": style(a["cyan"]), "DataType": style(a["cyan"]),
        "String": style(a["green"]), "VerbatimString": style(a["green"]), "Char": style(a["green"]),
        "SpecialString": style(mix(a["green"], a["yellow"], .5)), "SpecialChar": style(a["cyan"]), "Others": style(a["green"]),
        "DecVal": style(a["yellow"]), "BaseN": style(a["yellow"]), "Float": style(a["yellow"]), "Constant": style(a["yellow"]),
        "Attribute": style(a["yellow"]), "Preprocessor": style(mix(a["red"], a["yellow"], .3)),
        "Comment": style(quiet, **slanted), "Documentation": style(quiet, **slanted), "Annotation": style(quiet, **bold),
        "CommentVar": style(mix(quiet, text, .4), **slanted), "RegionMarker": style(a["blue"], **{"background-color": on(a["blue"], .12)}),
        "Information": style(a["yellow"], **bold), "Warning": style(a["red"]), "Alert": style(a["red"], **bold, **{"background-color": on(a["red"], .15)}),
        "Error": style(a["red"], underline=True)}
    colors = {
        "BackgroundColor": view, "TextSelection": on(u["accent"], .35), "CurrentLine": on(text, .05), "CurrentLineNumber": text,
        "LineNumbers": mix(u["muted"], view, .2 if t["dark"] else .1), "IconBorder": view, "Separator": on(text, .1), "IndentationLine": on(text, .12),
        "WordWrapMarker": on(text, .1), "TabMarker": on(text, .22), "BracketMatching": on(u["accent"], .3), "CodeFolding": on(u["accent"], .14),
        "SearchHighlight": on(a["yellow"], .38), "ReplaceHighlight": on(a["green"], .38), "SpellChecking": a["red"],
        "ModifiedLines": a["yellow"], "SavedLines": a["green"], "MarkBookmark": on(a["blue"], .5), "MarkExecution": on(text, .3),
        "MarkBreakpointActive": on(a["red"], .5), "MarkBreakpointReached": on(a["yellow"], .5), "MarkBreakpointDisabled": on(a["magenta"], .5),
        "MarkWarning": a["yellow"], "MarkError": a["red"], "TemplateBackground": on(text, .06), "TemplatePlaceholder": on(a["green"], .2),
        "TemplateFocusedPlaceholder": on(a["green"], .32), "TemplateReadOnlyPlaceholder": on(a["red"], .2)}
    return json.dumps({"metadata": {"name": f"Valcon {t['name']}", "revision": 1, "copyright": ["CAZO NET"], "license": "GPL-3.0-only"},
                       "text-styles": styles, "editor-colors": colors}, indent=1) + "\n"


def main():
    layout = (HERE / "layout.js").read_text()
    for path in sorted(HERE.glob("*.toml")):
        slug, t = path.stem, tomllib.loads(path.read_text())
        scheme, ident = "Valcon" + t["name"], f"com.cazonet.valcon.{slug}"
        write(f"color-schemes/{scheme}.colors", color_scheme(t, scheme))
        konsole(t, scheme)
        write(f"org.kde.syntax-highlighting/themes/{scheme}.theme", code(t))
        picture = f"Valcon{t['wallpaper']['name']}"
        package = f"plasma/look-and-feel/{ident}"
        write(f"{package}/metadata.json", json.dumps({
            "KPackageStructure": "Plasma/LookAndFeel",
            "KPlugin": {"Authors": [{"Name": "CAZO NET"}], "License": "GPL-3.0-only", "Category": "", "Id": ident, "Version": "0.1.0",
                        "Name": f"Valcon {t['name']}", "Description": t["description"]},
            "X-Plasma-APIVersion": "2"}, indent=4) + "\n")
        icons = "ValconDark" if t["dark"] else "ValconLight"
        write(f"{package}/contents/defaults", f"""[kdeglobals][KDE]
widgetStyle=Valcon

[kdeglobals][General]
ColorScheme={scheme}

[kdeglobals][Icons]
Theme={icons}

[plasmarc][Theme]
name=valcon-{slug}

[Wallpaper]
Image={picture}

[kcminputrc][Mouse]
cursorTheme=breeze_cursors

[kwinrc][org.kde.kdecoration2]
library=com.cazonet.valcon
theme=Valcon

[KSplash]
Theme={ident}
""")
        write(f"{package}/contents/layouts/org.kde.plasma.desktop-layout.js", layout.replace("@WALLPAPER@", picture))
        write(f"{package}/contents/previews/preview.svg", preview(t))


main()
