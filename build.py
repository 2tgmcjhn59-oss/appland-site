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


MARK = ('<svg viewBox="0 0 30 38" aria-hidden="true"><path d="M4 8 L15 1 L26 8 L26 35 Q26 37 24 37 L6 37 Q4 37 4 35 Z" fill="#17191c"/>'
        '<circle cx="15" cy="9" r="3.2" fill="#f6f5f1"/><rect x="4" y="16" width="22" height="5" fill="#e8a100"/></svg>')
ICON_OFFLINE = ('<svg viewBox="0 0 24 24" fill="none" stroke="#17191c" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">'
                '<path d="M2 8.5a15 15 0 0 1 20 0M5.5 12a10 10 0 0 1 13 0M9 15.5a5 5 0 0 1 6 0"/><path d="M3 3l18 18"/></svg>')
ICON_NOACCOUNT = ('<svg viewBox="0 0 24 24" fill="none" stroke="#17191c" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">'
                  '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/><path d="M3 3l18 18"/></svg>')
ICON_PHONE = ('<svg viewBox="0 0 24 24" fill="none" stroke="#17191c" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
              '<rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M10 6h4"/><path d="M9.5 14l2 2 3.5-4"/></svg>')
TAG_POSE = [("-3deg", "2.1rem"), ("2deg", "3.6rem"), ("-1.5deg", "1.5rem"), ("3deg", "3rem"), ("-2deg", "1.9rem"),
            ("1.5deg", "2.6rem"), ("-2.5deg", "3.3rem"), ("2.5deg", "1.7rem")]


def page(title, desc, body, path, image=None, extra_head="", tail="", base=""):
    og_img = f'<meta property="og:image" content="{SITE}/{image}">' if image else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
{base}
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
<link rel="preload" href="fonts/barlow-latin-400-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="fonts/barlow-semi-condensed-latin-700-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{CSS_FILE}">
{extra_head}
</head>
<body>
<aside class="ua" aria-label="Support Ukraine"><div class="wrap"><span class="ua-t"><span class="ua-flag" aria-hidden="true"></span>Stand with Ukraine</span> <a class="ua-l" href="https://u24.gov.ua/">Donate via UNITED24<span class="ua-arr" aria-hidden="true">›</span></a></div></aside>
<header class="top"><div class="wrap"><a class="brand" href="./">{MARK}AppLand</a>
<nav aria-label="Main"><a href="./#apps">Apps</a><a href="./#trainers">For trainers</a></nav></div></header>
<main>
{body}
</main>
<footer class="foot"><div class="wrap">
<p>AppLand · Oleksandr Antipov, independent app developer · Kyiv, Ukraine · {STUDIO_MAIL}</p>
<p>This site sets no cookies and runs no analytics. Store links carry a campaign tag, so the stores can tell which page or letter led to a download; nothing else is collected.</p>
<p class="legal">© 2026 Oleksandr Antipov. {LEGAL} Barlow typeface under the SIL Open Font License.</p>
</div></footer>
{tail}
</body>
</html>
"""


def store_row(app):
    code, fg = app["code"], on_color(app["color"])[0]
    st = f'style="background:{app["color"]};color:{fg};border-color:{app["color"]}"'
    live, soon = [], []
    if app["ios"].get("live"):
        if BADGE_IOS:
            live.append(f'<a class="badge" data-store="ios" href="{esc(ios_link(app, "site-" + code))}">'
                        f'<img src="img/{BADGE_IOS}" alt="Download {esc(app["name"])} on the App Store" width="150" height="50"></a>')
        else:
            live.append(f'<a class="btn store" data-store="ios" {st} href="{esc(ios_link(app, "site-" + code))}">'
                        f'Download on the App Store<span>iPhone</span></a>')
    else:
        soon.append("iPhone version coming soon to the App Store.")
    if app["android"].get("live"):
        if BADGE_PLAY:
            live.append(f'<a class="badge play" data-store="play" href="{esc(play_link(app, "site-" + code))}">'
                        f'<img src="img/{BADGE_PLAY}" alt="Get {esc(app["name"])} on Google Play" width="194" height="75"></a>')
        else:
            live.append(f'<a class="btn store" data-store="play" {st} href="{esc(play_link(app, "site-" + code))}">'
                        f'Get it on Google Play<span>Android</span></a>')
    else:
        soon.append("Android version coming soon to Google Play.")
    return ('<div class="stores">' + "".join(live) + "</div>" + "".join(f'<p class="soon">{esc(s)}</p>' for s in soon))


def chips(app):
    i, d = app["ios"].get("live"), app["android"].get("live")
    return (f'<span class="chip {"on" if i else "off"}">{"iPhone" if i else "iPhone soon"}</span>'
            f'<span class="chip {"on" if d else "off"}">{"Android" if d else "Android soon"}</span>')


def platforms(app):
    return " · ".join(["iPhone" if app["ios"].get("live") else "iPhone soon",
                       "Android" if app["android"].get("live") else "Android soon"])


def primary_platform(app):
    return "ios" if app["ios"].get("live") else "android"


def check_icon(color):
    fg = on_color(color)[0]
    return (f'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="11" fill="{color}"/>'
            f'<path d="M7 12.5l3.2 3.2L17 9" fill="none" stroke="{fg}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>')


def app_page(app):
    s, name, col = app["slug"], app["name"], app["color"]
    fg = on_color(col)[0]
    prim = primary_platform(app)
    data_title, data_body = next(((t, b) for t, b in sections(app[f"support_{prim}"]) if t.lower().startswith("your ")), ("", ""))
    first = app["screenshots"][0]
    shots = "".join(
        f'<figure><a href="img/{s}-{sh["file"]}.jpg"><img src="img/{s}-{sh["file"]}.jpg" alt="{esc(sh["alt"])}" '
        f'width="480" height="1043" loading="lazy"></a><figcaption>{esc(sh["alt"])}</figcaption></figure>'
        for sh in app["screenshots"])
    feats = "".join(f"<li>{check_icon(col)}<span>{esc(f)}</span></li>" for f in app["features"])
    helps = []
    for plat, label in (("ios", "iPhone"), ("android", "Android")):
        if not app[plat].get("live"):
            continue
        keep = [(t, b) for t, b in sections(app[f"support_{plat}"])
                if t and t.lower() != "privacy" and not (plat == prim and t.lower().startswith("your "))]
        body = "\n".join(f"## {t}\n{b}" for t, b in keep)
        helps.append(f'<details><summary>More help on {label}</summary><div class="doc">'
                     f'{md(body, suffix=" (" + label + ")")}</div></details>')
    terms = (f'<a class="doc" href="{APPLE_EULA}">Terms of use on iPhone (Apple standard licence)</a>'
             if app["ios"].get("live") else "")
    subj = q(f"{name} for a class or crew")
    body_txt = q("School or company:\nHow many people:\niPhone or Android:\n")
    price = "".join(f"<p>{esc(x)}</p>" for x in app["price"] if not x.startswith("Prices are"))
    body = f"""
<div class="wrap back"><a href="./">‹ All apps</a></div>
<section class="wrap apphero">
<div class="panel"><div class="panelband" style="background:{col}"><div class="hole"></div></div>
<div class="panelbody">
<div class="ident"><img src="img/{s}-icon.png" alt="" width="96" height="96"><div><h1>{esc(name)}</h1><p class="tagline">{esc(app['tagline'])}</p></div></div>
<p class="audience">{esc(app['audience'])}.</p>
{store_row(app)}
<p class="pshort">{esc(app['price_short'])}</p>
</div></div>
<div class="phone"><img src="img/{s}-{first['file']}.jpg" alt="{esc(first['alt'])}" width="480" height="1043"></div>
</section>
<section class="wrap does"><div><h2>What it does</h2><p class="lead">{esc(app['summary'])}</p></div><ul class="feats">{feats}</ul></section>
<section class="wrap screens"><h2>Screens</h2><div class="shots">{shots}</div></section>
<section class="wrap trio">
<div class="box"><h2>{esc(data_title or "Your data")}</h2>{md(data_body)}</div>
<div class="box"><h2>Price</h2>{price}
<p>Each person buys Pro in their own App Store or Google Play account; there is no company billing.</p>
<p class="small">Prices are US list prices; your store shows them in your own currency. {esc(app['disclaimer'])}</p></div>
<div class="box dark" id="trainers"><h2>Training a class or a crew?</h2>
<p>Write with your school or company, how many people, and whether they use iPhone or Android. I answer in English from Kyiv (UTC+2).</p>
<a class="btn" style="background:{col};border-color:{col};color:{fg}" href="mailto:{STUDIO_MAIL}?subject={subj}&amp;body={body_txt}">Write about {esc(name)} for your class</a></div>
</section>
<section class="wrap support" id="support"><h2>Support</h2>
<p>Questions, problems and ideas about {esc(name)} go to {esc(app['support_email'])}.</p>
<div class="links"><a class="btn line" href="mailto:{esc(app['support_email'])}?subject={q(name + ' support')}">Email support</a>
<a class="doc" href="{s}-privacy.html">Privacy policy</a>{terms}</div>
<div class="helps">{"".join(helps)}</div>
</section>
"""
    return page(f"{name} — {app['tagline']}", f"{app['audience']}. {app['summary']}", body, s,
                image=f"img/{s}-icon.png", tail=TOKEN_JS)


def privacy_page(app):
    s = app["slug"]
    parts = ""
    for plat, label in (("ios", "On iPhone (App Store)"), ("android", "On Android (Google Play)")):
        parts += f'<section><h2>{label}</h2>{md(app["privacy_" + plat])}</section>'
    body = f"""
<div class="wrap back"><a href="{s}.html">‹ {esc(app['name'])}</a></div>
<div class="wrap policy"><h1>{esc(app['name'])} — Privacy Policy</h1>
{parts}</div>
"""
    return page(f"{app['name']} — Privacy Policy", f"How {app['name']} treats your information.", body, f"{s}-privacy")


def index_page(apps):
    tags, cards = "", ""
    for n, a in enumerate(apps):
        rot, cord = TAG_POSE[n % len(TAG_POSE)]
        short = a.get("short") or a["name"]
        tags += (f'<a class="tag" href="{a["slug"]}.html" style="transform:rotate({rot})" tabindex="-1" aria-hidden="true">'
                 f'<div class="cord" style="height:{cord}"></div><div class="tagcard"><div class="tagband" style="background:{a["color"]}"><div class="hole"></div></div>'
                 f'<div class="tagbody"><img src="img/{a["slug"]}-icon.png" alt="" width="52" height="52"><span>{esc(short)}</span></div></div></a>')
        cards += (f'<li><a class="card" href="{a["slug"]}.html"><div class="cardband" style="background:{a["color"]}"><div class="hole"></div></div>'
                  f'<div class="cardbody"><div class="cardhead"><img src="img/{a["slug"]}-icon.png" alt="" width="60" height="60"><h3>{esc(a["name"])}</h3></div>'
                  f'<p class="aud">{esc(a["audience"])}</p><div class="chips">{chips(a)}<span class="more">View <span aria-hidden="true">›</span></span></div></div></a></li>')
    cards += ('<li><a class="card dark" href="#trainers"><h3>Training a class or a crew?</h3>'
              '<p>Tell me who your people are and which app fits them.</p><span class="more">Write to me <span aria-hidden="true">›</span></span></a></li>')
    subj = q("AppLand for a class or crew")
    body_txt = q("School or company:\nWhich app:\nHow many people:\niPhone or Android:\n")
    body = f"""
<section class="wrap hero">
<div class="hero-text"><h1>Offline phone apps, each built for one job.</h1>
<p class="lead">Forklift checks, crane wind logs, conduit bending practice, bar exam pacing and flight instructor dual time. Each one works without a signal, asks for no account and keeps what you enter on your phone.</p>
<div class="actions"><a class="btn" href="#apps">See the apps</a><a class="btn line" href="#trainers">Training a class or a crew?</a></div></div>
<div class="rail"><div class="bar"></div><div class="tags">{tags}</div></div>
</section>
<section class="wrap apps" id="apps"><h2>Apps</h2><ul class="cards">{cards}</ul></section>
<section class="wrap"><div class="principles">
<div>{ICON_OFFLINE}<h3>Works with no signal</h3><p>Warehouses, basements, ramps and job sites: every check and every timer runs on the phone itself.</p></div>
<div>{ICON_NOACCOUNT}<h3>No account to make</h3><p>Install and start. There is no sign-in, no email to hand over and no ads.</p></div>
<div>{ICON_PHONE}<h3>Your records stay with you</h3><p>What you enter is kept on your phone; export a PDF when someone else needs a copy.</p></div>
</div></section>
<section class="wrap who"><h2>Who makes these</h2>
<p>AppLand is Oleksandr Antipov, an independent app developer in Kyiv, Ukraine. The App Store lists the developer as Oleksandr Antipov, Google Play as Olexandr.Ant.</p>
<p>Every app here does one job and shows no ads. Its privacy policy and support notes are on its page.</p></section>
<section class="band" id="trainers"><div class="wrap"><div class="txt"><h2>For trainers, schools and companies</h2>
<p>If one of these apps could help the people you train or manage, write with your school or company, how many people, and whether they use iPhone or Android. I answer in English from Kyiv (UTC+2).</p></div>
<a class="btn light" href="mailto:{STUDIO_MAIL}?subject={subj}&amp;body={body_txt}">Email {STUDIO_MAIL}</a></div></section>
"""
    return page("AppLand — offline phone apps for one job each",
                "Offline phone apps for forklift inspections, crane wind checks, conduit bending practice, "
                "bar exam pacing and flight instructor dual time.", body, "")


def aliases(apps):
    """Paths people (or old links) are likely to type, mapped to the real page. Keys: lower case, no '.html', no trailing '/'."""
    m = {"/apps": "/#apps", "/trainers": "/#trainers", "/contact": "/#trainers", "/home": "/", "/index": "/"}
    for a in apps:
        s, page_ = a["slug"], "/" + a["slug"]
        words = {s, a["code"], s.split("-")[0], norm(a["name"]).replace(" ", "-"), norm(a.get("short", a["name"])).replace(" ", "-")}
        for w in words:
            m["/" + w] = page_
            for doc, target in (("privacy", f"/{s}-privacy"), ("privacy-policy", f"/{s}-privacy"),
                                ("support", f"{page_}#support"), ("help", f"{page_}#support")):
                m[f"/{w}/{doc}"] = target
                m[f"/{doc}/{w}"] = target
                m[f"/{w}-{doc}"] = target
    m.pop("/" + "", None)
    # no identity entries: a page that exists never reaches 404, and a self-redirect would loop
    return {k: v for k, v in m.items() if k.strip("/") and k != v.split("#")[0]}


def not_found(apps):
    links = "".join(f'<li><a class="card" href="{a["slug"]}.html"><div class="cardband" style="background:{a["color"]}"><div class="hole"></div></div>'
                    f'<div class="cardbody"><div class="cardhead"><img src="img/{a["slug"]}-icon.png" alt="" width="60" height="60"><h3>{esc(a["name"])}</h3></div>'
                    f'<p class="aud">{esc(a["audience"])}</p></div></a></li>' for a in apps)
    amap = json.dumps(aliases(apps), separators=(",", ":"))
    # A known address goes to its page at once, keeping ?c= (letter token) and #part; anything else stays here.
    script = ("<script>(function(){var m=" + amap + ";var p=location.pathname.toLowerCase().replace(/\\.html?$/,'').replace(/\\/+$/,'');"
              "var t=m[p];if(!t)return;var h=t.indexOf('#'),base=h<0?t:t.slice(0,h),frag=h<0?location.hash:t.slice(h);"
              "location.replace(base+location.search+frag);})();</script>")
    body = f"""
<section class="wrap" style="padding-top:3rem"><h1>This page is not here</h1>
<p style="margin:1rem 0 1.75rem;max-width:40rem;font-size:1.2rem">The address may be mistyped or out of date. Every app is below; the studio page is one tap away.</p>
<p style="margin-bottom:2rem"><a class="btn" href="./">Go to the AppLand home page</a></p>
<ul class="cards">{links}</ul></section>
"""
    return page("Page not found — AppLand", "Page not found.", body, "404.html",
                extra_head='<meta name="robots" content="noindex">\n' + script, base='<base href="/">')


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
    files = {"index.html": index_page(apps), "404.html": not_found(apps)}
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
