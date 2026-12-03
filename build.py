#!/usr/bin/env python3
"""Build appland.com.ua from apps/*.json. Standard library only.

Usage:  python3 build.py
Reads:  apps/<slug>.json (one file per app), img/<slug>-icon.png, img/<slug>-<shot>.jpg,
        img/badge-app-store.svg and img/badge-google-play.png (official store badges, optional)
Writes: index.html, <slug>.html, <slug>-privacy.html, 404.html, sitemap.xml, robots.txt

The build stops (exit 1) when a check fails:
  - two apps share a sentence or an 8-word run in their site texts (audience, tagline, summary, features);
  - a button colour gives text contrast below 4.5:1;
  - a referenced image is missing;
  - a store id or package is malformed, or an app has fewer than 3 or more than 4 screenshots.
"""
import glob, html, json, os, re, sys

SITE = "https://appland.com.ua"
STUDIO_MAIL = "oleksandr@appland.com.ua"
APPLE_PT = "129557527"
APPLE_EULA = "https://www.apple.com/legal/internet-services/itunes/dev/stdeula/"
ROOT = os.path.dirname(os.path.abspath(__file__))
CSS_FILE = "style.css"
# Official store badges, used only when the files are in img/: Apple's black badge unmodified and first;
# Google's badge at least as large as Apple's. Without them the store buttons are text buttons.
BADGE_IOS = "badge-app-store.svg" if os.path.exists(os.path.join(ROOT, "img", "badge-app-store.svg")) else None
BADGE_PLAY = "badge-google-play.png" if os.path.exists(os.path.join(ROOT, "img", "badge-google-play.png")) else None
errors = []


def esc(s):
    return html.escape(s, quote=True)


def q(s):
    """Percent-encode text for a mailto subject or body."""
    from urllib.parse import quote
    return quote(s, safe="")


# ---------- colour ----------
def lum(hexc):
    h = hexc.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def on_color(bg):
    w, k = contrast(bg, "#ffffff"), contrast(bg, "#111111")
    fg, c = ("#ffffff", w) if w >= k else ("#111111", k)
    if c < 4.5:
        errors.append(f"contrast {c:.2f}:1 for button {bg}")
    return fg, c


def tint(hexc, a=0.10):
    """The app colour mixed into white at share a, for the hero panel."""
    h = hexc.lstrip("#")
    rgb = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(255 - (255 - v) * a):02x}" for v in rgb)


# ---------- tiny markdown (headings, lists, paragraphs, **bold**) ----------
def md(text, base_level=3, suffix=""):
    out, para, items = [], [], []

    def inline(s):
        return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc(s))

    def flush():
        nonlocal para, items
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para = []
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items = []

    for line in text.splitlines():
        s = line.strip()
        if not s:
            flush(); continue
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            flush()
            if len(m.group(1)) == 1:
                continue
            lvl = min(6, base_level + len(m.group(1)) - 2)
            out.append(f"<h{lvl}>{inline(m.group(2))}{esc(suffix)}</h{lvl}>")
            continue
        if s.startswith("- ") or s.startswith("• "):
            if para:
                flush()
            items.append(s[2:]); continue
        if items:
            flush()
        para.append(s)
    flush()
    return "\n".join(out)


def sections(text):
    """Split a support page into (title, body) by its '## ' headings; the part before the first is ('', ...)."""
    parts, title, buf = [], "", []
    for line in text.splitlines():
        if line.startswith("## "):
            parts.append((title, "\n".join(buf))); title, buf = line[3:].strip(), []
        elif not line.startswith("# "):
            buf.append(line)
    parts.append((title, "\n".join(buf)))
    return parts


# ---------- store links ----------
def ios_link(app, token):
    return f"https://apps.apple.com/app/apple-store/id{app['ios']['id']}?pt={APPLE_PT}&ct={token}&mt=8"


def play_link(app, token, source="site"):
    return (f"https://play.google.com/store/apps/details?id={app['android']['package']}"
            f"&referrer=utm_source%3D{source}%26utm_campaign%3D{token}")


# A letter links to an app page as https://appland.com.ua/<slug>?c=<token>; this script copies the token
# into the store buttons. It stores nothing and sends nothing.
TOKEN_JS = """<script>
(function(){var m=/[?&]c=([a-z0-9-]{1,40})(?:&|$)/.exec(location.search);if(!m)return;
var t=m[1],s={em:'email',yt:'youtube',pr:'press',post:'community'}[t.split('-')[0]]||'site';
document.querySelectorAll('a[data-store]').forEach(function(a){
if(a.getAttribute('data-store')==='ios'){a.href=a.href.replace(/ct=[^&]*/,'ct='+t);}
else{a.href=a.href.replace(/referrer=[^&]*/,'referrer='+encodeURIComponent('utm_source='+s+'&utm_campaign='+t));}});})();
</script>"""

FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
           "%3Crect width='64' height='64' rx='14' fill='%23222'/%3E%3Ctext x='32' y='45' font-size='38' "
           "text-anchor='middle' fill='white' font-family='Arial'%3EA%3C/text%3E%3C/svg%3E")

LEGAL = ("Apple and the Apple logo are trademarks of Apple Inc., registered in the U.S. and other countries; "
         "App Store is a service mark of Apple Inc. Google Play and the Google Play logo are trademarks of Google LLC.")


def page(title, desc, body, path, image=None, extra_head="", tail=""):
    og_img = f'<meta property="og:image" content="{SITE}/{image}">' if image else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}/{path}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{SITE}/{path}">
{og_img}
<link rel="icon" href="{FAVICON}">
<link rel="stylesheet" href="{CSS_FILE}">
{extra_head}
</head>
<body>
<header class="top"><div class="wrap"><a class="brand" href="./">AppLand</a><a class="navlink" href="./#trainers">For trainers</a></div></header>
<main class="wrap">
{body}
</main>
<footer class="foot"><div class="wrap">
<p>AppLand · Oleksandr Antipov, independent app developer · Kyiv, Ukraine · {STUDIO_MAIL}</p>
<p>This site sets no cookies and runs no analytics. Store links carry a campaign tag, so the stores can tell which page or letter led to a download; nothing else is collected.</p>
<p class="small">© 2026 Oleksandr Antipov. {LEGAL}</p>
</div></footer>
{tail}
</body>
</html>
"""


def store_row(app):
    """Live stores as buttons, App Store first when live; a store that is not live yet is one line of text."""
    code, fg = app["code"], on_color(app["color"])[0]
    st = f'style="background:{app["color"]};color:{fg};border-color:{app["color"]}"'
    live, soon = [], []
    if app["ios"].get("live"):
        if BADGE_IOS:
            live.append(f'<a class="badge" data-store="ios" href="{esc(ios_link(app, "site-" + code))}">'
                        f'<img src="img/{BADGE_IOS}" alt="Download {esc(app["name"])} on the App Store" width="144" height="48"></a>')
        else:
            live.append(f'<a class="btn store" data-store="ios" {st} href="{esc(ios_link(app, "site-" + code))}">'
                        f'Download on the App Store<span>iPhone</span></a>')
    else:
        soon.append("iPhone version coming soon to the App Store.")
    if app["android"].get("live"):
        if BADGE_PLAY:
            live.append(f'<a class="badge play" data-store="play" href="{esc(play_link(app, "site-" + code))}">'
                        f'<img src="img/{BADGE_PLAY}" alt="Get {esc(app["name"])} on Google Play" width="186" height="72"></a>')
        else:
            live.append(f'<a class="btn store" data-store="play" {st} href="{esc(play_link(app, "site-" + code))}">'
                        f'Get it on Google Play<span>Android</span></a>')
    else:
        soon.append("Android version coming soon to Google Play.")
    out = '<div class="stores">' + "".join(live) + "</div>"
    out += "".join(f'<p class="soon">{esc(s)}</p>' for s in soon)
    return out


def platforms(app):
    return " · ".join(["iPhone" if app["ios"].get("live") else "iPhone soon",
                       "Android" if app["android"].get("live") else "Android soon"])


def primary_platform(app):
    return "ios" if app["ios"].get("live") else "android"


def app_page(app):
    s, name = app["slug"], app["name"]
    prim = primary_platform(app)
    sup_prim = sections(app[f"support_{prim}"])
    data_title, data_body = next(((t, b) for t, b in sup_prim if t.lower().startswith("your ")), ("", ""))
    shots = "".join(
        f'<figure><a href="img/{s}-{sh["file"]}.jpg"><img src="img/{s}-{sh["file"]}.jpg" alt="{esc(sh["alt"])}" '
        f'width="480" height="1043"></a><figcaption>{esc(sh["alt"])}</figcaption></figure>'
        for sh in app["screenshots"])
    feats = "".join(f"<li>{esc(f)}</li>" for f in app["features"])
    discl = []
    for plat, label in (("ios", "iPhone"), ("android", "Android")):
        if not app[plat].get("live"):
            continue
        keep = [(t, b) for t, b in sections(app[f"support_{plat}"])
                if t and t.lower() != "privacy" and not (plat == prim and t.lower().startswith("your "))]
        body = "\n".join(f"## {t}\n{b}" for t, b in keep)
        discl.append(f'<details><summary>More help on {label}</summary><div class="doc">'
                     f'{md(body, suffix=" (" + label + ")")}</div></details>')
    terms = (f'<li><a href="{APPLE_EULA}">Terms of use on iPhone (Apple standard licence)</a></li>'
             if app["ios"].get("live") else "")
    subj = q(f"{name} for a class or crew")
    body_txt = q("School or company:\nHow many people:\niPhone or Android:\n")
    fg = on_color(app["color"])[0]
    body = f"""
<p class="back"><a href="./">‹ All apps</a></p>
<section class="hero" style="background:{tint(app['color'])};border-color:{app['color']}">
<img class="icon" src="img/{s}-icon.png" alt="" width="112" height="112">
<div class="htext"><h1>{esc(name)}</h1><p class="tag">{esc(app['tagline'])}</p><p class="aud">{esc(app['audience'])}.</p></div>
</section>
{store_row(app)}
<p class="pshort">{esc(app['price_short'])}</p>
<section class="about"><p class="lead">{esc(app['summary'])}</p><ul class="feats">{feats}</ul></section>
<section><h2>Screens</h2><div class="shots">{shots}</div></section>
<section class="data"><h2>{esc(data_title or "Your data")}</h2>{md(data_body)}</section>
<section class="price"><h2>Price</h2>{"".join(f"<p>{esc(x)}</p>" for x in app['price'])}
<p>Each person buys Pro in their own App Store or Google Play account; there is no company billing.</p>
<p class="small">{esc(app['disclaimer'])}</p></section>
<section class="trainers"><h2>Training a class or a crew?</h2>
<p>Write with your school or company, how many people, and whether they use iPhone or Android. I answer in English from Kyiv (UTC+2).</p>
<p><a class="btn" style="background:{app['color']};border-color:{app['color']};color:{fg}" href="mailto:{STUDIO_MAIL}?subject={subj}&amp;body={body_txt}">Write about {esc(name)} for your class</a></p></section>
<section id="support"><h2>Support</h2>
<p>Questions, problems and ideas about {esc(name)} go to {esc(app['support_email'])}.</p>
<p><a class="btn ghost" href="mailto:{esc(app['support_email'])}?subject={q(name + ' support')}">Email support</a></p>
<ul class="doclinks"><li><a href="{s}-privacy.html">Privacy policy</a></li>{terms}</ul>
{"".join(discl)}
</section>
"""
    return page(f"{name} — {app['tagline']}", f"{app['audience']}. {app['summary']}", body, s,
                image=f"img/{s}-icon.png", tail=TOKEN_JS)


def privacy_page(app):
    s = app["slug"]
    parts = ""
    for plat, label in (("ios", "On iPhone (App Store)"), ("android", "On Android (Google Play)")):
        parts += f'<section class="doc"><h2>{label}</h2>{md(app["privacy_" + plat])}</section>'
    body = f"""
<p class="back"><a href="{s}.html">‹ {esc(app['name'])}</a></p>
<h1>{esc(app['name'])} — Privacy Policy</h1>
{parts}
"""
    return page(f"{app['name']} — Privacy Policy", f"How {app['name']} treats your information.", body, f"{s}-privacy")


def index_page(apps):
    cards = ""
    for a in apps:
        cards += (f'<li><a class="card" href="{a["slug"]}.html" style="border-top-color:{a["color"]}">'
                  f'<img src="img/{a["slug"]}-icon.png" alt="" width="72" height="72">'
                  f'<h3 class="cname">{esc(a["name"])}</h3>'
                  f'<span class="caud">{esc(a["audience"])}</span>'
                  f'<span class="cplat">{platforms(a)} <span aria-hidden="true">›</span></span></a></li>')
    cards += ('<li><a class="card contact" href="#trainers"><h3 class="cname">Training a class or a crew?</h3>'
              '<span class="caud">Tell me who your people are and which app fits them.</span>'
              '<span class="cplat">Write to me <span aria-hidden="true">›</span></span></a></li>')
    icons = "".join(f'<img src="img/{a["slug"]}-icon.png" alt="" width="56" height="56">' for a in apps)
    subj = q("AppLand for a class or crew")
    body_txt = q("School or company:\nWhich app:\nHow many people:\niPhone or Android:\n")
    body = f"""
<section class="intro">
<div><h1>Offline phone apps, each built for one job</h1>
<p class="lead">Forklift checks, crane wind logs, conduit bending practice, bar exam pacing and flight instructor dual time.
Each app works without a signal, asks for no account and keeps what you enter on your phone.</p></div>
<div class="iconrow" aria-hidden="true">{icons}</div>
</section>
<section><h2>Apps</h2><ul class="cards">{cards}</ul></section>
<section class="who"><h2>Who makes these</h2>
<p>AppLand is Oleksandr Antipov, an independent app developer in Kyiv, Ukraine. The App Store lists the developer as Oleksandr Antipov, Google Play as Olexandr.Ant.</p>
<p>Every app here does one job, runs offline and shows no ads. Its privacy policy and support notes are on its page.</p></section>
<section id="trainers" class="trainers"><h2>For trainers, schools and companies</h2>
<p>If one of these apps could help the people you train or manage, write with your school or company, how many people, and whether they use iPhone or Android. I answer in English from Kyiv (UTC+2).</p>
<p><a class="btn" href="mailto:{STUDIO_MAIL}?subject={subj}&amp;body={body_txt}">Email {STUDIO_MAIL}</a></p>
</section>
"""
    return page("AppLand — offline phone apps for one job each",
                "Offline phone apps for forklift inspections, crane wind checks, conduit bending practice, "
                "bar exam pacing and flight instructor dual time.", body, "")


def not_found():
    body = '<h1>Page not found</h1><p>The page you asked for is not here.</p><p><a class="btn" href="./">Go to all apps</a></p>'
    return page("Page not found — AppLand", "Page not found.", body, "404.html", extra_head='<base href="/">')


# ---------- checks ----------
def norm(s):
    return re.sub(r"\W+", " ", s).strip().lower()


def items(app):
    return [app["audience"], app["tagline"], app["summary"]] + app["features"]


def sentences(app):
    out = set()
    for item in items(app):
        for x in re.split(r"(?<=[.!?;:])\s+", item):
            if len(x.split()) >= 4:
                out.add(norm(x))
    return out


def runs8(app):
    out = set()
    for item in items(app):
        w = norm(item).split()
        out |= {" ".join(w[i:i + 8]) for i in range(len(w) - 7)}
    return out


def check(apps):
    seen, seen8 = {}, {}
    for a in apps:
        for snt in sentences(a):
            if snt in seen and seen[snt] != a["slug"]:
                errors.append(f"shared sentence: {a['slug']} and {seen[snt]}: «{snt}»")
            seen.setdefault(snt, a["slug"])
        for r in runs8(a):
            if r in seen8 and seen8[r] != a["slug"]:
                errors.append(f"shared 8-word run: {a['slug']} and {seen8[r]}: «{r}»")
            seen8.setdefault(r, a["slug"])
        for f in [f"img/{a['slug']}-icon.png"] + [f"img/{a['slug']}-{s['file']}.jpg" for s in a["screenshots"]]:
            if not os.path.exists(os.path.join(ROOT, f)):
                errors.append(f"missing {f}")
        if not re.fullmatch(r"\d{6,12}", str(a["ios"]["id"])):
            errors.append(f"bad App Store id for {a['slug']}")
        if not re.fullmatch(r"[a-z][a-z0-9_]*(\.[a-z0-9_]+)+", a["android"]["package"]):
            errors.append(f"bad package for {a['slug']}")
        if not 3 <= len(a["screenshots"]) <= 4:
            errors.append(f"{a['slug']}: {len(a['screenshots'])} screenshots, want 3–4")
        if not any(t.lower().startswith("your ") for t, _ in sections(a[f"support_{primary_platform(a)}"])):
            errors.append(f"{a['slug']}: support text has no 'Your …' section for the data block")


def main():
    apps = [json.load(open(p, encoding="utf-8")) for p in glob.glob(os.path.join(ROOT, "apps", "*.json"))]
    apps.sort(key=lambda a: a["order"])
    check(apps)
    files = {"index.html": index_page(apps), "404.html": not_found()}
    for a in apps:
        files[f"{a['slug']}.html"] = app_page(a)
        files[f"{a['slug']}-privacy.html"] = privacy_page(a)
    on_color("#222222")
    if errors:
        print("BUILD FAILED"); [print(" -", e) for e in errors]; sys.exit(1)
    for name, content in files.items():
        with open(os.path.join(ROOT, name), "w", encoding="utf-8") as f:
            f.write(content)
    urls = [""] + [a["slug"] for a in apps] + [f"{a['slug']}-privacy" for a in apps]
    with open(os.path.join(ROOT, "sitemap.xml"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                + "".join(f"<url><loc>{SITE}/{u}</loc></url>\n" for u in urls) + "</urlset>\n")
    with open(os.path.join(ROOT, "robots.txt"), "w") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    for a in apps:
        fg, c = on_color(a["color"])
        print(f"{a['slug']:28} button {a['color']} text {fg} contrast {c:.1f}:1")
    print("badges:", BADGE_IOS or "none", "|", BADGE_PLAY or "none")
    print("BUILD OK:", len(files) + 2, "files")


if __name__ == "__main__":
    main()
