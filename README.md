# appland.com.ua

Static site of the AppLand studio, served by GitHub Pages from the root of `main`.

## Add or change an app

1. Put one data file in `apps/<slug>.json` (copy an existing one; `order` sets its place on the home page).
2. Put its images in `img/`: `<slug>-icon.png` (256 px) and 3–4 screenshots `<slug>-<shot>.jpg` (480 px wide).
3. Run `python3 build.py` (standard library only). It writes `index.html`, `<slug>.html`, `<slug>-privacy.html`, `404.html`, `sitemap.xml`, `robots.txt`.
4. Commit everything, generated pages included.

When an app goes live in a store, set `ios.live` or `android.live` to `true` and rebuild: the "coming soon" box becomes a store button.

## What the build refuses

- two apps sharing a sentence or an 8-word run in their site texts (tagline, summary, features);
- a missing image, a malformed App Store id or Play package, fewer than 3 or more than 4 screenshots.

Button text colour is chosen per app colour (white or near-black), so its contrast is at least 4.5:1.

## Look

Inspection tags: each app is a tag in its own colour. Barlow and Barlow Semi Condensed are self-hosted in `fonts/` under the SIL Open Font License (`fonts/OFL.txt`), so the site loads nothing from other hosts. Design canvas: AppLand — дизайн сайту (claude.ai artifact).

## Store links and letters

Store buttons carry `ct=site-<code>` (App Store, provider token 129557527) and `utm_campaign=site-<code>` (Google Play).
A letter can link to `https://appland.com.ua/<slug>?c=<token>`: a small inline script copies the token into both store buttons
(`em-` → `utm_source=email`, `yt-` → youtube, `pr-` → press, `post-` → community). The site sets no cookies and loads nothing from other hosts.

## 404 and short addresses

`404.html` (no index) sends known addresses to the real page at once and keeps `?c=` and `#part`:
`/forklift`, `/fc`, `/crane/`, `/<app>/privacy`, `/privacy/<app>`, `/<app>-support`, `/support/<app>`, `/trainers`, `/contact`.
The map is built from `apps/*.json` (slug, code, first word, name, short name), so a new app gets its short addresses
with no extra work. Any other address shows every app and a link home; nothing is redirected blindly.
Store fields: Privacy Policy URL `https://appland.com.ua/<app>-privacy`, Support URL `https://appland.com.ua/<app>#support`.
