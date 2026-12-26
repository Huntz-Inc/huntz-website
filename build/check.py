#!/usr/bin/env python3
"""SEO/route validation for the built site.

    python3 build/check.py

Run after build/assemble.py. Exits non-zero on the first category of failure,
so CI or a pre-commit run cannot ship a page with missing or duplicated
metadata, a broken sitemap, or re-embedded legal copy.
"""
import json
import pathlib
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://www.huntz.ai"
APP_STORE_URL = "https://apps.apple.com/app/id6802558635"
PLAY_STORE_URL = "https://play.google.com/store/apps/details?id=ai.huntz.app"

PAGES = {
    "/": "index.html",
    "/terms": "terms.html",
    "/privacy": "privacy.html",
    "/about": "about.html",
    "/account-deletion": "account-deletion.html",
    "/contact": "contact.html",
    "/faq": "faq.html",
    "/how-it-works": "how-it-works.html",
    "/accountability-challenges": "accountability-challenges.html",
    "/blog": "blog.html",
    "/press": "press.html",
}
# Use-case pages (build/pages/<slug>.json): derived from the page list so a new
# one cannot ship without the per-page rules further down covering it.
USE_CASES = {
    "/wake-up-challenge": ("Wake-Up Challenge With Real Money Stakes | Huntz",
        "A wake-up challenge where oversleeping costs you money.", "/blog/huntz-vs-forfeit"),
    "/step-challenge": ("Step Challenge With Money on the Line | Huntz",
        "A daily step challenge with money on the line.", "/blog/huntz-vs-stepbet"),
    "/workout-challenge": ("Workout Challenge Where Quitting Costs You | Huntz",
        "A daily workout challenge where quitting costs you money.", "/blog/huntz-vs-forfeit"),
    "/reading-challenge": ("Reading Challenge With a Deposit | Huntz",
        "A daily reading challenge with a deposit you earn back.", "/blog/huntz-vs-stickk"),
    "/group-accountability": ("Group Accountability With a Money Pot | Huntz",
        "Group accountability where the pot goes to the people who finish.",
        "/blog/apps-that-make-you-pay-when-you-skip-a-habit"),
}
for _p in USE_CASES:
    PAGES[_p] = f"{_p[1:]}.html"
# Every build/blog/<slug>.json is an article at /blog/<slug>; deriving the list
# means a new article cannot ship without these checks covering it.
ARTICLES = [f"/blog/{p.stem}" for p in sorted((ROOT / "build/blog").glob("*.json"))]
for _route in ARTICLES:
    PAGES[_route] = f"{_route[1:]}.html"
# Articles keep the author's voice, em dashes and all, so they are excluded from
# the marketing-copy rules that apply to the hand-written pages.

failures = []


def fail(msg: str):
    failures.append(msg)


def one(pattern: str, text: str, page: str, what: str) -> str:
    found = re.findall(pattern, text, re.S)
    if len(found) != 1:
        fail(f"{page}: expected exactly 1 {what}, found {len(found)}")
        return ""
    return found[0]


titles, descriptions, canonicals = {}, {}, {}

for path, fname in PAGES.items():
    f = ROOT / fname
    if not f.exists():
        fail(f"{path}: {fname} missing")
        continue
    t = f.read_text()

    if not re.search(r'<html\s[^>]*lang="en"', t):
        fail(f"{path}: <html> lacks lang=\"en\"")

    title = one(r"<title>([^<]+)</title>", t, path, "<title>")
    desc = one(r'<meta name="description" content="([^"]*)"', t, path, "meta description")
    canon = one(r'<link rel="canonical" href="([^"]*)"', t, path, "canonical")
    h1s = re.findall(r"<h1[\s>]", t)
    if len(h1s) != 1:
        fail(f"{path}: expected exactly 1 <h1>, found {len(h1s)}")

    if title:
        if title in titles:
            fail(f"{path}: duplicate title with {titles[title]}: {title!r}")
        titles[title] = path
        if len(title) > 75:
            fail(f"{path}: title {len(title)} chars (>75)")
    if desc:
        if desc in descriptions:
            fail(f"{path}: duplicate description with {descriptions[desc]}")
        descriptions[desc] = path
        if len(desc) > 165:
            fail(f"{path}: description {len(desc)} chars (>165)")
    if canon:
        expected = SITE + ("" if path == "/" else path) + ("/" if path == "/" else "")
        if canon != expected:
            fail(f"{path}: canonical {canon!r} != {expected!r}")
        canonicals[canon] = path

    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
        try:
            json.loads(m.group(1))
        except json.JSONDecodeError as e:
            fail(f"{path}: invalid JSON-LD ({e})")

    # Build placeholders are spaceless uppercase ({{TITLE}}). The design
    # runtime's own bindings ({{ busy1 }}) are legitimate and always spaced.
    if re.search(r"\{\{[A-Z_]+\}\}", t):
        fail(f"{path}: unfilled build placeholder present")
    if "localhost" in t or "127.0.0.1" in t:
        fail(f"{path}: staging/localhost URL leaked into output")

    for asset in re.findall(r'(?:href|src)="(/assets/[^"]+)"', t):
        if not (ROOT / asset.lstrip("/")).exists():
            fail(f"{path}: references missing asset {asset}")

    # Smart App Banner (2026-09-25): every public page, safe to ship ahead of
    # approval since Safari only shows the banner once the id resolves.
    if '<meta name="apple-itunes-app" content="app-id=6802558635">' not in t:
        fail(f"{path}: apple-itunes-app Smart App Banner meta tag missing")

# Home-specific: legal documents must NOT be embedded, labels must exist.
home = (ROOT / "index.html").read_text()

# Whether this build was generated with APP_STORE_URL set (2026-09-25):
# detected once from a content page's own static nav pill rather than from
# index.html, since index.html's Component is reactive and always carries
# both states' copy as JS literals (see test/app-store-launch.test.js's own
# header comment for why), while a content page carries only whichever
# branch build/assemble.py's apply_content_app_store_switch() baked in.
# Checks below that differ between the two states branch on this.
APP_STORE_LIVE = f'data-hz-desknav href="{APP_STORE_URL}"' in (ROOT / "about.html").read_text()
for marker in ("Governing law", "BINDING", "Arbitration Association", "hz-terms-doc"):
    if marker in home:
        fail(f"/: legal-document marker {marker!r} still embedded in home")
# The home page carries no email form at all since Huntz reached Google Play
# (2026-12-26): the Android notify form, its honeypot and its handler are gone.
if 'aria-label="Email address"' in home or 'type="email"' in home:
    fail("/: the home page must carry no email form")
if "Example outcome. Each Hunt's rules and verification method are shown before you join." not in home:
    fail("/: example-outcome caption missing")
# The dark HUNT No.0412 example card carries the founder-approved "PAID IN 48H"
# chip (restored 2026-08-13) and is captioned as an example. Exactly one, and no
# other wording of the promise anywhere on the page.
if home.count("PAID IN 48H") != 1:
    fail(f"/: expected exactly 1 'PAID IN 48H' chip, found {home.count('PAID IN 48H')}")
rest = home.replace("PAID IN 48H", "")
for phrase in ("48H", "48h", "48 hours", "48-hour", "48 hour"):
    if phrase in rest:
        fail(f"/: unsupported 48-hour settlement promise {phrase!r} outside the example card")
if "IN PRE-LAUNCH" in home:
    fail("/: removed hero pre-launch disclaimer has reappeared")
# Launch copy mix (2026-10-09, founder-approved; build/assemble.py 2h): the
# home page's visible copy keeps to the founder's rules (no em or en dash, no
# exclamation mark, the minimum stake is $25), and its four new pieces are on
# the page. test/launch-copy.test.js pins the wording; this keeps a Python-only
# build run honest too.
home_text = re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[^>]*>.*?</\1>", "", home, flags=re.S))
for ch, what in (("—", "em dash"), ("–", "en dash"), ("!", "exclamation mark")):
    if ch in home_text:
        fail(f"/: {what} in the home page's visible copy")
for stale in ("FROM $50", "Stake $50", "Put your money</span>", "Hunt&nbsp;", "READY WHEN YOU ARE", "WHAT HAPPENS NEXT",
              ">Put your money where your goals are.</div>", ">motivation.</span>", "nothing-to-lose", "Quitting just got expensive."):
    if stale in home:
        fail(f"/: pre-launch copy {stale!r} is back on the home page")
for needle in (">Make</span>", ">something<span", 'id="familiar"', "Sound familiar?",
               'data-hunt-link="" href="https://huntz.ai/hunt/',
               "finishes<span", "WHAT'S LIVE"):
    if needle not in home:
        fail(f"/: launch copy {needle!r} missing from the home page")
# One tagline on the page, the footer brand block's; the giant wordmark above it
# stands on its own. The share card's titles are the closing line.
if home_text.count("The marketplace for accountability.") != 1 or "Put your money where your goals are" in home_text:
    fail("/: the footer brand block should carry the page's one tagline, and the retired brand line should be gone")
for tag in ('<title>Huntz: Accountability Challenges With Real Money Stakes</title>',
            '<meta property="og:title" content="Huntz: Accountability Challenges With Real Money Stakes">',
            '<meta name="twitter:title" content="Huntz: Accountability Challenges With Real Money Stakes">'):
    if tag not in home:
        fail(f"/: share card title missing: {tag}")
# "Sound familiar?" is three cards on the mechanic steps' card system (founder
# revision, 2026-10-09): one chip and one line each.
for chip, line in (("THE GYM", "Third gym membership. Zero workouts."),
                   ("THE MONDAY", "You said Monday. That was six Mondays ago."),
                   ("THE CAMERA ROLL", "Your camera roll is full of day-one screenshots. There is no day two.")):
    if f">{chip}</div>" not in home or f">{line}</p>" not in home:
        fail(f"/: Sound familiar card {chip!r} is missing or changed")
n_cards = home.count('data-familiar-card=""')
if n_cards != 3:
    fail(f"/: expected 3 Sound familiar cards, found {n_cards}")
for link in ("/how-it-works", "/accountability-challenges", "/faq", "/about", "/contact", "/terms", "/privacy"):
    if f'href="{link}"' not in home:
        fail(f"/: footer link to {link} missing")

# Apple's "Download on the App Store" badge in the hero and the closing section
# (founder revision, 2026-10-09; build/assemble.py's badge block). Apple's
# guidelines want the artwork unaltered and at least 40px high on screen;
# test/app-store-badge.test.js pins the details, this keeps a Python-only
# build run honest.
badge_src = ROOT / "build" / "source" / "app-store-badge-black-en-us.svg"
badge_served = sorted((ROOT / "assets").glob("app-store-badge-black.????????.svg"))
if len(badge_served) != 1 or not badge_src.exists() or badge_served[0].read_bytes() != badge_src.read_bytes():
    fail("assets/: the served App Store badge is missing, duplicated or not exactly the artwork in build/source/")
else:
    badge_link = (f'<a href="{APP_STORE_URL}" data-appstore-badge="" aria-label="Download on the App Store">'
                  f'<img src="/assets/{badge_served[0].name}" alt="Download on the App Store" width="144" height="48"></a>')
    if home.count(badge_link) != 1:
        fail(f"/: expected Apple's App Store badge exactly once (the hero; the closing section has the two store buttons), found {home.count(badge_link)}")
badge_css = re.search(r"\[data-appstore-badge\] img\{display:block;height:(\d+)px;width:auto\}\n"
                      r"@media \(max-width:640px\)\{\[data-appstore-badge\] img\{height:(\d+)px\}\}", home)
if not badge_css or min(int(badge_css.group(1)), int(badge_css.group(2))) < 40:
    fail("/: the App Store badge is under Apple's 40px minimum height (or its sizing rules are missing)")
# Google's "Get it on Google Play" badge beside Apple's in the hero (2026-12-26;
# build/assemble.py's Google badge block, test/play-badge.test.js pins the
# details). Google wants the artwork unaltered, at least 28px high, and at least
# as large as any other store badge beside it.
play_src = ROOT / "build" / "source" / "google-play-badge-en.png"
play_served = sorted((ROOT / "assets").glob("google-play-badge.????????.png"))
if len(play_served) != 1 or not play_src.exists() or play_served[0].read_bytes() != play_src.read_bytes():
    fail("assets/: the served Google Play badge is missing, duplicated or not exactly the artwork in build/source/")
else:
    play_link = ('<a href="' + PLAY_STORE_URL + '" data-playstore-badge="" aria-label="Get it on Google Play">'
                 f'<img src="/assets/{play_served[0].name}" alt="Get it on Google Play" width="186" height="72"></a>')
    hero = home[home.index('<section id="hz-hero"'):home.index('id="hz-phone"')]
    if home.count(play_link) != 1 or hero.count(play_link) != 1:
        fail(f"/: expected Google's Play badge exactly once, inside the hero, found {home.count(play_link)} on the page")
    apple_link = (f'<a href="{APP_STORE_URL}" data-appstore-badge="" aria-label="Download on the App Store">'
                  f'<img src="/assets/{badge_served[0].name}" alt="Download on the App Store" width="144" height="48"></a>')
    row = re.search(r'<div data-store-badges="" [^>]*>\s*(.*?)\s*</div>', hero, re.S) if badge_served else None
    if not row or [x.strip() for x in re.findall(r'<a .*?</a>', row.group(1), re.S)] != [apple_link, play_link]:
        fail("/: the hero must carry one data-store-badges row holding Apple's badge, then Google's")
play_css = re.search(r"\[data-playstore-badge\]\{display:inline-block;line-height:0;margin-left:-12px;outline-offset:-9px\}\n"
                     r"\[data-playstore-badge\] img\{display:block;height:(\d+)px;width:auto\}\n"
                     r"@media \(max-width:640px\)\{\[data-playstore-badge\]\{margin-left:-11px\}"
                     r"\[data-playstore-badge\] img\{height:(\d+)px\}\}", home)
if not play_css or not badge_css:
    fail("/: the Google Play badge sizing rules are missing")
else:
    # The file is 646 x 250 with the badge itself 168 high: the visible height is img_height * 168 / 250.
    for label, play_px, apple_px in (("desktop", int(play_css.group(1)), int(badge_css.group(1))),
                                     ("phone", int(play_css.group(2)), int(badge_css.group(2)))):
        visible = play_px * 168 / 250
        if visible < 28:
            fail(f"/: the Google Play badge is {visible:.1f}px high on {label}, under Google's 28px minimum")
        if visible < apple_px:
            fail(f"/: the Google Play badge ({visible:.1f}px) is smaller than Apple's ({apple_px}px) on {label}")
if home.count("Apple, the Apple logo and App Store are trademarks of Apple Inc.") != 1 or \
   home.count("Google Play and the Google Play logo are trademarks of Google LLC.") != 1:
    fail("/: the footer must carry both store trademark credit lines once")
# The Play listing URL on the home page, by where each one is: the hero badge,
# the closing section's pill, the JSON-LD sameAs and the Android routine's string.
if home.count(PLAY_STORE_URL) != 4:
    fail(f"/: expected the Play listing URL 4 times (hero badge, closing pill, JSON-LD sameAs, Android routine), found {home.count(PLAY_STORE_URL)}")
# Huntz is on Google Play (2026-12-26): the Android notify form and the hero's link to it
# are gone, and the closing section carries one line of copy over two store buttons.
if "data-android-link" in home or "Android Waitlist" in home or 'id="waitlist"' in home or '<section id="waitlist"' in home:
    fail("/: the Android notify form (or the link to it) is still on the home page")
closing = home[home.index('<section id="cta"'):home.index("<footer")]
if "Huntz is on iPhone and Android." not in closing:
    fail("/: the closing section's one line of copy is missing")
if closing.count(f'href="{APP_STORE_URL}"') != 1 or closing.count(f'href="{PLAY_STORE_URL}"') != 1:
    fail("/: the closing section must link the App Store and Google Play exactly once each")
if not re.search(r'<div data-store-buttons="" [^>]*>\s*<a [^>]*href="' + re.escape(APP_STORE_URL) + r'"[^>]*>.*?<span>App Store</span></a>\s*'
                 r'<a [^>]*href="' + re.escape(PLAY_STORE_URL) + r'"[^>]*>.*?<span>Google Play</span></a>\s*</div>', closing, re.S):
    fail("/: the closing store buttons are not the App Store button then the Google Play button, side by side")
if "list-manage" in home or "mailchimp" in home.lower() or "app.loops.so" in home or "android-notify" in home:
    fail("/: a signup-form integration remains on the home page")
# The Android link routine: one small script, the only user-agent test on the site,
# pointing the marked "Download app" buttons at Google Play.
if home.count("querySelectorAll('a[data-store-link]')") != 1 or home.count("navigator.userAgent") < 1 or "/Android/.test(navigator.userAgent)" not in home:
    fail("/: the Android link routine is missing, or appears more than once")
routine = home[home.index("/Android/.test(navigator.userAgent)"):]
routine = routine[:routine.index("</script>")]
if f"'{PLAY_STORE_URL}'" not in routine:
    fail("/: the Android link routine does not carry PLAY_STORE_URL")
if home.count('data-store-link=""') != 2:
    fail(f"/: expected the nav and drawer 'Download app' buttons to carry data-store-link, found {home.count('data-store-link=' + chr(34)*2)}")

# Content pages: no em dashes in marketing copy (legal keeps counsel's own).
# The contact form's success line is the founder's exact wording and is the
# single sanctioned exception; it is asserted verbatim further down.
CONTACT_SUCCESS = "Thanks\u2014your message reached the Huntz team."
for path in ("/about", "/contact", "/faq", "/how-it-works", "/accountability-challenges"):
    t = (ROOT / PAGES[path]).read_text()
    body = t[t.index("<main"):].replace(CONTACT_SUCCESS, "")
    if "—" in body:
        fail(f"{path}: em dash in marketing copy")

# Use-case pages (AEO): query-shaped title and H1, 450-700 words, a direct answer
# under the H1, question H2s, one table, a comparison link, an App Store link,
# a visible last-updated date, breadcrumbs, and links in from the hub and home.
import html as _html
_BANNED = ("could not", "we read", "pages we", "blocked", "not stated", "cannot tell", "unverified",
           "do not say", "does not say", "not confirmed", "join fee")
_hub = (ROOT / "accountability-challenges.html").read_text()
for path, (title, h1, compare) in USE_CASES.items():
    t = (ROOT / PAGES[path]).read_text()
    if f"<title>{title}</title>" not in t or len(title) >= 60 or not title.endswith(" | Huntz"):
        fail(f"{path}: title tag is not {title!r} (under 60 chars, ending '| Huntz')")
    if f">{h1}</h1>" not in t:
        fail(f"{path}: H1 is not {h1!r}")
    main = t[t.index("<main"):t.index("</main>")]
    words = len(re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", main))).split())
    if not 450 <= words <= 700:
        fail(f"{path}: {words} words, expected 450 to 700")
    if "—" in main or "–" in main:
        fail(f"{path}: em or en dash in copy")
    low = main.lower()
    for bad in _BANNED:
        if bad in low:
            fail(f"{path}: banned phrase {bad!r}")
    qs = re.findall(r"<h2[^>]*>([^<]*\?)</h2>", main)
    if len(qs) < 5:
        fail(f"{path}: only {len(qs)} question H2s")
    if main.count("<table") != 1:
        fail(f"{path}: expected exactly one table")
    if not re.search(r"</h1>\s*<p[^>]*>Last updated <time datetime=\"\d{4}-\d\d-\d\d\">", main):
        fail(f"{path}: no visible Last updated date under the H1")
    if f'href="{compare}"' not in main:
        fail(f"{path}: does not link to its comparison page {compare}")
    if f'href="{APP_STORE_URL}"' not in main:
        fail(f"{path}: no App Store link in the copy")
    if '"@type":"BreadcrumbList"' not in t.replace(" ", "") or h1 not in t:
        fail(f"{path}: BreadcrumbList structured data missing")
    if f'href="{path}"' not in _hub:
        fail(f"/accountability-challenges: does not link to {path}")
    if f'href="{path}"' not in home:
        fail(f"/: footer does not link to {path}")

if "<title>Huntz: Accountability Challenges With Real Money Stakes</title>" not in home:
    fail("/: title tag is not the AEO title")

# robots + sitemap
robots = ROOT / "robots.txt"
if not robots.exists() or "Sitemap: https://www.huntz.ai/sitemap.xml" not in robots.read_text():
    fail("robots.txt missing or lacks sitemap line")
if "Disallow: /" in (robots.read_text() if robots.exists() else ""):
    fail("robots.txt contains a broad Disallow")

sm = ROOT / "sitemap.xml"
if not sm.exists():
    fail("sitemap.xml missing")
else:
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [e.text for e in ET.parse(sm).getroot().findall("s:url/s:loc", ns)]
    expected_locs = {SITE + p for p in PAGES}
    expected_locs.remove(SITE + "/")
    expected_locs.add(SITE + "/")
    if set(locs) != expected_locs:
        fail(f"sitemap URLs mismatch: {sorted(set(locs) ^ expected_locs)}")
    for loc in locs:
        path = loc.replace(SITE, "") or "/"
        if path not in PAGES:
            fail(f"sitemap contains unknown path {path}")

# 2026-08-13 correction-pass regressions
outputs = [ROOT / f for f in PAGES.values()] + [ROOT / "build/huntz-landing.artifact.html"]
for f in outputs:
    txt = f.read_text()
    if 'href="#challenges"' in txt or 'href="/#challenges"' in txt:
        fail(f"{f.name}: legacy #challenges link present")
    if '"#join"' in txt or '"/#join"' in txt:
        fail(f"{f.name}: stale #join anchor present")
if 'location.replace("/accountability-challenges")' not in home:
    fail("/: legacy #challenges hash redirect missing")
if "focusWaitlist" in home:
    fail("/: the waitlist focus script is back, with no form to focus")
faq_html = (ROOT / "faq.html").read_text()
if "Who creates Hunts at launch?" not in faq_html or "works directly with selected creators" not in faq_html:
    fail("/faq: launch-model Q&A missing")
if "Huntz publishes the Hunts" in faq_html:
    fail("/faq: contradictory launch-model claim present")
for path in ("/about", "/contact", "/faq", "/how-it-works", "/accountability-challenges"):
    body = (ROOT / PAGES[path]).read_text()
    body = body[body.index("<main"):]
    for marker in ("Status as of", "August 2026", "pre-launch", "Pre-launch", "iOS app is in development"):
        if marker in body:
            fail(f"{path}: status-strip language {marker!r} still in body")
    full = (ROOT / PAGES[path]).read_text()
    # 2026-09-25: the closing CTA reads differently once APP_STORE_URL is
    # live (build/assemble.py's CLOSING_BLOCK_LIVE), so this checks whichever
    # sentence the current build actually shipped, not always the pre-launch one.
    if APP_STORE_LIVE:
        # The trailing period is styled in its own <span> (the site's usual
        # heading treatment), so the marker stops short of it.
        if "Huntz is on iPhone and Android<span" not in full:
            fail(f"{path}: launch-state closing CTA missing")
    elif "Join the waitlist and we'll email you when the first Hunts open." not in full:
        fail(f"{path}: corrected CTA sentence missing")

# ---- icons and share images ----
# Dimensions are read from the file headers rather than with Pillow, so this
# checker stays runnable with nothing but the standard library.

def png_size(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        return None
    return (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"))


def ico_sizes(data: bytes):
    if data[:4] != b"\x00\x00\x01\x00":
        return None
    n = int.from_bytes(data[4:6], "little")
    out = []
    for i in range(n):
        e = 6 + i * 16
        w, h = data[e], data[e + 1]
        out.append((w or 256, h or 256))
    return sorted(out)


# path -> expected square size. The ICO is checked separately: it is one file
# holding several sizes.
ICON_PNGS = {
    "favicon-48x48.png": 48,
    "apple-touch-icon.png": 180,
    "icon-192.png": 192,
    "icon-512.png": 512,
}
ICO_EXPECTED = [(16, 16), (32, 32), (48, 48)]

for f in ("og-image.jpg",):
    if not (ROOT / f).exists():
        fail(f"{f} missing")

for name, expected in ICON_PNGS.items():
    path = ROOT / name
    if not path.exists():
        fail(f"{name} missing")
        continue
    size = png_size(path.read_bytes())
    if size is None:
        fail(f"{name} is not a PNG")
    elif size != (expected, expected):
        fail(f"{name} is {size[0]}x{size[1]}, expected {expected}x{expected}")

ico = ROOT / "favicon.ico"
if not ico.exists():
    fail("favicon.ico missing")
else:
    sizes = ico_sizes(ico.read_bytes())
    if sizes is None:
        fail("favicon.ico is not an ICO")
    else:
        if sizes != ICO_EXPECTED:
            fail(f"favicon.ico holds {sizes}, expected {ICO_EXPECTED}")
        for w, h in sizes:
            if w != h:
                fail(f"favicon.ico contains a non-square {w}x{h} image")

# Every route, including the legal pages, carries the same icon set.
ICON_REFS = [
    '<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">',
    '<link rel="icon" href="/favicon-48x48.png" type="image/png" sizes="48x48">',
    '<link rel="icon" href="/icon-192.png" type="image/png" sizes="192x192">',
    '<link rel="icon" href="/icon-512.png" type="image/png" sizes="512x512">',
    '<link rel="apple-touch-icon" href="/apple-touch-icon.png" sizes="180x180">',
]
for path, fname in PAGES.items():
    t = (ROOT / fname).read_text()
    for ref in ICON_REFS:
        if ref not in t:
            fail(f"{path}: missing icon reference {ref}")
    # No stale references: the old inline lettermark, and nothing pointing at an
    # icon file that is not on disk.
    for href in re.findall(r'<link rel="(?:icon|apple-touch-icon)"[^>]*href="([^"]+)"', t):
        if href.startswith("data:"):
            fail(f"{path}: icon reference is a data URI, not a stable root URL")
        elif not href.startswith("/"):
            fail(f"{path}: icon reference {href!r} is not a root-relative URL")
        elif not (ROOT / href.lstrip("/")).exists():
            fail(f"{path}: icon reference {href} has no file on disk")

# The Organization logo search engines read must be the 512px absolute URL.
home_ld = [json.loads(m) for m in
           re.findall(r'<script type="application/ld\+json">(.*?)</script>', home, re.S)]
org = [b for b in home_ld if b.get("@type") == "Organization"]
if not org:
    fail("/: Organization structured data missing")
elif org[0].get("logo") != SITE + "/icon-512.png":
    fail(f"/: Organization logo is {org[0].get('logo')!r}, expected {SITE + '/icon-512.png'!r}")
elif not (ROOT / "icon-512.png").exists():
    fail("/: Organization logo points at a file that does not exist")


# ---- navigation, active route, footer (2026-08-13) ----
ROUTES = ["/", "/how-it-works", "/accountability-challenges", "/faq", "/about",
          "/contact", "/press", "/terms", "/privacy"]
NAV_PAGES = {p: f for p, f in PAGES.items() if p not in ("/terms", "/privacy")}

for path, fname in NAV_PAGES.items():
    t = (ROOT / fname).read_text()
    # A visitor arriving from search has no useful Back history, so every page
    # that carries the primary nav must carry the whole route map with it.
    if 'data-hz-menu-btn' not in t:
        fail(f"{path}: mobile menu button missing")
    for attr in ('aria-controls="hz-menu"', 'aria-expanded="false"', 'aria-label="Menu"'):
        if attr not in t:
            fail(f"{path}: menu button missing {attr}")
    if 'id="hz-menu"' not in t or 'role="dialog"' not in t or 'aria-modal="true"' not in t:
        fail(f"{path}: mobile menu dialog missing or not modal")
    if "data-hz-menu-close" not in t:
        fail(f"{path}: mobile menu has no close button")
    for r in ROUTES:
        if f'<a href="{r}" data-hz-drawerlink' not in t:
            fail(f"{path}: mobile menu missing {r}")
    # 2026-09-25: index.html's Component is reactive and always keeps both
    # states' copy as source (see APP_STORE_LIVE's own comment above), so
    # "JOIN THE WAITLIST" is always present there regardless of build state;
    # a content/blog page's static drawer carries only whichever one build
    # produced, so this still has to branch for those.
    action_text = "Download app" if APP_STORE_LIVE else "JOIN THE WAITLIST"
    if t.count(action_text) < 1:
        fail(f"{path}: mobile menu missing the {action_text!r} action")
    # Active route is baked in at build time: no JS, no flash, works with JS off.
    marked = re.findall(r'<a href="([^"]+)"[^>]*aria-current="page"', t)
    # An article has no navigation entry of its own, so the nav marks the
    # section it lives in; the breadcrumb is what marks the article itself.
    expected = ("/blog" if path in ARTICLES else "/accountability-challenges" if path in USE_CASES
                else ("/" if path == "/" else path))
    # The account-deletion page is linked from the app and the store listing
    # rather than the primary nav, so no nav entry is current on it.
    if path == "/account-deletion":
        if marked:
            fail(f"{path}: aria-current marks {sorted(set(marked))}, expected none")
        continue
    if not marked:
        fail(f"{path}: nothing marked aria-current=\"page\"")
    if set(marked) != {expected}:
        fail(f"{path}: aria-current marks {sorted(set(marked))}, expected only {expected!r}")
    if path in ARTICLES and 'aria-current="page"' not in t[t.index('aria-label="Breadcrumb"'):t.index("</ol>")]:
        fail(f"{path}: the breadcrumb does not mark the current article")

# The footer route row: Home added, two even columns on phones, real hub link.
for path in ("/about", "/contact", "/faq", "/how-it-works", "/accountability-challenges"):
    t = (ROOT / PAGES[path]).read_text()
    row = re.search(r"<nav data-hz-footernav.*?</nav>", t, re.S)
    if not row:
        fail(f"{path}: footer nav missing")
        continue
    row = row.group(0)
    for r in ROUTES:
        if f'href="{r}"' not in row:
            fail(f"{path}: footer nav missing {r}")
    # The legal pair is wrapped in a span so it can sit right on desktop. That
    # wrapper carries an inline display:flex, so without !important it stays a
    # single grid cell on phones and Terms/Privacy fall out of the two columns.
    t_ = (ROOT / PAGES[path]).read_text()
    if "[data-hz-footernav] > span{ display:contents !important }" not in t_:
        fail(f"{path}: footer legal pair will not join the phone grid")

# Legal pages keep their own minimal chrome and counsel's text, untouched.
for path in ("/terms", "/privacy"):
    t = (ROOT / PAGES[path]).read_text()
    if "hz-menu" in t or "data-hz-menu-btn" in t:
        fail(f"{path}: navigation drawer leaked into a legal page")
    if "BACK TO HUNTZ" not in t:
        fail(f"{path}: legal page chrome changed")

# ---- no signup form anywhere on the home page (see the closing-section check above) ----
MC_ENDPOINT = "app.loops.so/api/newsletter-form/"
if home.count(MC_ENDPOINT) != 0 or re.search(r'<input[^>]*type="email"', home):
    fail("/: the home page must carry no waitlist endpoint and no email input")
# The home page is served as final markup: no template markers for a crawler to read
# as text, and no design runtime bundle.
for marker in ("{{", "<sc-if", "<sc-for", "<x-dc", "/assets/app."):
    for rel in ("index.html", "api/_lib/home-fallback.html", "api/_lib/hunt-card.html"):
        if marker in (ROOT / rel).read_text():
            fail(f"{rel}: contains {marker!r}; the home template must be rendered at build time")
if "b_b7144d02c740628b3280ff55f_3ee28a30af" in home:
    fail("/: the signup honeypot is still on the home page")
if "list-manage" in home or "mailchimp" in home.lower():
    fail("/: a Mailchimp reference remains")
for f in [ROOT / v for v in PAGES.values()]:
    t = f.read_text()
    if f.name != "index.html" and MC_ENDPOINT in t:
        fail(f"{f.name}: a second waitlist form appeared off the home page")

# ---- contact form ----
contact = (ROOT / "contact.html").read_text()
for exact in (
    "Questions, partnerships, press, or interested in creating a Hunt? Send us a note.",
    CONTACT_SUCCESS,
    "Message sent.",
    "Send another message",
    "Something went wrong. Please email team@huntz.ai.",
    "We'll use your information only to respond to your message.",
    "Send message",
    "I want to create a Hunt", "Partnership", "Press", "General question", "Website issue",
):
    if exact not in contact:
        fail(f"/contact: exact copy missing: {exact!r}")
if ">team@huntz.ai</a>. We read everything.</p>" not in contact:
    fail("/contact: 'Email: team@huntz.ai. We read everything.' missing or address not linked")
if "We read everything;" in contact:
    fail("/contact: superseded delayed-reply sentence still present")
src = json.loads((ROOT / "build/pages/contact.json").read_text())
if not any(b.get("text") == "Email: team@huntz.ai. We read everything." for b in src["blocks"]):
    fail("/contact: source copy is not the founder's exact sentence")
if 'href="/privacy"' not in contact:
    fail("/contact: privacy line is not linked to /privacy")
if 'id="hzc-company"' not in contact:
    fail("/contact: honeypot field missing")
if "/api/contact" not in contact:
    fail("/contact: form does not post to the same-origin endpoint")
if re.search(r'<form[^>]*action="mailto:', contact):
    fail("/contact: form uses mailto: as its action")
if "tel" in re.findall(r'<input[^>]*type="([a-z]+)"', contact):
    fail("/contact: form asks for a phone number")
for fid in ("hzc-name", "hzc-email", "hzc-reason", "hzc-message"):
    if f'<label for="{fid}"' not in contact:
        fail(f"/contact: {fid} has no visible label")
    if f'aria-describedby="{fid}-err"' not in contact:
        fail(f"/contact: {fid} errors are not associated with the field")
if 'role="status"' not in contact or 'aria-live="polite"' not in contact:
    fail("/contact: submission result is not announced")
# Success replaces the form with its own panel rather than writing a wide
# notification under the button; failure keeps the form and the notification.
if 'id="hz-contact-done"' not in contact or "showSuccess()" not in contact:
    fail("/contact: success state panel missing")
if 'id="hz-contact-done-title" tabindex="-1"' not in contact:
    fail("/contact: success heading cannot receive focus")
if 'role="status"' not in contact:
    fail("/contact: success state is not announced")
if "doneTitle.focus()" not in contact:
    fail("/contact: focus does not move to the success heading")
if 'id="hzc-again"' not in contact:
    fail("/contact: no way back to a clean form")
# An inline display would outrank the [hidden] attribute and leave the card
# rendering under the form on every page load. Assert the invariant itself.
done_tag = re.search(r'<div id="hz-contact-done"[^>]*>', contact)
if not done_tag:
    fail("/contact: success card missing")
elif "display:" in done_tag.group(0):
    fail("/contact: success card carries an inline display that defeats [hidden]")
if "#hz-contact-done[hidden]{ display:none !important }" not in contact:
    fail("/contact: success card has no [hidden] guard")
if "min-height" in (done_tag.group(0) if done_tag else ""):
    fail("/contact: success card reserves height instead of staying compact")
# The card matches the page's own card language, and carries its own indicator.
for token in ("border-radius:18px", "border:1px solid rgba(22,19,14,.14)",
              "linear-gradient(180deg,rgba(255,255,255,.72),rgba(255,255,255,.34))"):
    if done_tag and token not in done_tag.group(0):
        fail(f"/contact: success card does not use the site card treatment ({token})")
if '<span aria-hidden="true"' not in contact or "<svg" not in contact:
    fail("/contact: success card has no checkmark indicator")
check_svg = re.search(r'<span aria-hidden="true"[^>]*>\s*<svg', contact)
if not check_svg:
    fail("/contact: the checkmark is not hidden from assistive technology")
if "say(SUCCESS)" in contact or "say('Thanks" in contact:
    fail("/contact: the wide success notification is back under the button")

# Both terminal UI states, and the guard that stops a second send while one is
# still in flight, must survive any future edit of the page script.
for behaviour in ("submit.disabled = on", "if (busy) return", "form.reset()", "setBusy(false)"):
    if behaviour not in contact:
        fail(f"/contact: submit-state behaviour missing: {behaviour!r}")
if "novalidate" not in contact:
    fail("/contact: form does not defer to its own accessible validation")

# ---- no credential or environment value may reach a generated page ----
API = ROOT / "api"
SECRET_NAMES = ("HUNTZ_SMTP_PASSWORD",)
for f in [ROOT / v for v in PAGES.values()] + [f for f in sorted(ROOT.glob("assets/*")) if f.is_file()]:
    t = f.read_bytes().decode("utf-8", errors="replace")  # assets/ now holds a PNG badge
    for n in SECRET_NAMES:
        if n in t:
            fail(f"{f.name}: environment variable {n} referenced in a client artifact")
    if "smtppro.zoho.com" in t or "AUTH LOGIN" in t:
        fail(f"{f.name}: SMTP details leaked into a client artifact")
if API.exists():
    js = sorted(API.rglob("*.js"))
    EXPECTED_API_JS = {"analytics.js", "contact.js", "hunt.js", "home.js", "sitemap.js", "public-hunts.js", "validate.js"}
    got_names = {f.name for f in js}
    if got_names != EXPECTED_API_JS:
        fail(f"api/: expected exactly {sorted(EXPECTED_API_JS)}, found {sorted(got_names)}")
    for f in js:
        t = f.read_text()
        for n in SECRET_NAMES:
            # Names are fine; a literal default value next to one is not.
            m = re.search(re.escape(n) + r"\s*(?:\|\||=)\s*['\"]([^'\"]+)['\"]", t)
            if m:
                fail(f"api/{f.name}: {n} has a hard-coded value")


# ---- blog (2026-08-14) ----
BLOG_SOURCES = sorted((ROOT / "build/blog").glob("*.json"))
if len(BLOG_SOURCES) != len(ARTICLES):
    fail(f"blog: {len(BLOG_SOURCES)} source files but {len(ARTICLES)} routes expected")

blog_index = (ROOT / "blog.html").read_text()

for route in ARTICLES:
    t = (ROOT / PAGES[route]).read_text()
    slug = route.rsplit("/", 1)[1]
    src = json.loads((ROOT / f"build/blog/{slug}.json").read_text())

    # Structured data: a real BlogPosting whose identity matches the route.
    blocks = {}
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
        try:
            b = json.loads(m.group(1))
        except json.JSONDecodeError as e:
            fail(f"{route}: invalid JSON-LD ({e})")
            continue
        blocks[b.get("@type")] = b
    post = blocks.get("BlogPosting")
    if not post:
        fail(f"{route}: BlogPosting structured data missing")
    else:
        if post.get("headline") != src["title"]:
            fail(f"{route}: BlogPosting headline does not match the source title")
        if post.get("url") != SITE + route:
            fail(f"{route}: BlogPosting url is {post.get('url')!r}")
        if post.get("datePublished") != src["published"]:
            fail(f"{route}: BlogPosting datePublished does not match the source")
        if (post.get("author") or {}).get("name") != src["author"]:
            fail(f"{route}: BlogPosting author does not match the source")
        if not str((post.get("publisher") or {}).get("logo", {}).get("url", "")).startswith(SITE):
            fail(f"{route}: BlogPosting publisher logo is not an absolute Huntz URL")
    crumb = blocks.get("BreadcrumbList")
    if not crumb or len(crumb.get("itemListElement", [])) != 3:
        fail(f"{route}: breadcrumb structured data should be Huntz > Blog > article")

    # Visible publication metadata, and the reading time the layout derives.
    if f'datetime="{src["published"]}"' not in t:
        fail(f"{route}: publication date missing from the page")
    if src["author"] not in t:
        fail(f"{route}: author missing from the page")
    if not re.search(r"\d+ min read", t):
        fail(f"{route}: reading time missing from the page")
    if 'aria-label="Breadcrumb"' not in t:
        fail(f"{route}: visible breadcrumbs missing")
    if "data-hz-toc" not in t:
        fail(f"{route}: table of contents missing")

    # Every h2 the source declares should be reachable from the contents list.
    for b in src["blocks"]:
        if b["type"] == "h2":
            head = re.sub(r"<[^>]+>", "", b["text"])
            if head.split(" ")[0] not in t:
                fail(f"{route}: section {head!r} did not render")

    # Article-to-article and article-to-product links, and the real CTA.
    others = [r for r in ARTICLES if r != route]
    if not any(f'href="{o}"' in t for o in others):
        fail(f"{route}: does not link to the other article")
    if 'href="/how-it-works"' not in t:
        fail(f"{route}: does not link to the how-it-works page")
    if not re.search(r'<a data-hz-desknav href="' + re.escape(APP_STORE_URL) + r'" data-store-link=""', t):
        fail(f"{route}: does not carry the store CTA marked for Android (data-store-link)")

    # External citations open safely and are absolute. Scoped to <article>,
    # not the whole page: shared chrome (header/drawer/footer) can itself
    # carry an absolute https link once the App Store launch switch is live
    # (the drawer's own "Download app" link, build/assemble.py's drawer()),
    # and that same-site, same-tab download link is not a citation.
    article_body = t[t.index("<article>"):t.index("</article>")]
    for href in re.findall(r'<a href="(https://[^"]+)"[^>]*>', article_body):
        if href in (APP_STORE_URL, PLAY_STORE_URL):
            continue  # Huntz's own listings are plain same-tab store buttons, never citations
        tag = re.search(r'<a href="' + re.escape(href) + r'"[^>]*>', article_body).group(0)
        if 'rel="noopener noreferrer"' not in tag or 'target="_blank"' not in tag:
            fail(f"{route}: external link {href} is not target=_blank + rel=noopener noreferrer")

    # No placeholder or dead internal link.
    for href in re.findall(r'<a [^>]*href="(/[^"#][^"]*)"', t):
        clean = href.split("#")[0].rstrip("/")
        if clean and clean not in PAGES and not (ROOT / clean.lstrip("/")).exists():
            fail(f"{route}: internal link {href} goes nowhere")

# The comparison table restacks rather than overflowing on a phone.
comp = (ROOT / PAGES["/blog/best-accountability-apps-2026"]).read_text()
if "data-hz-table" not in comp:
    fail("/blog/best-accountability-apps-2026: comparison table missing")
if comp.count("data-label=") < 21:
    fail("/blog/best-accountability-apps-2026: table cells are not labelled for the stacked layout")
if "[data-hz-table] thead{ display:none }" not in comp:
    fail("/blog/best-accountability-apps-2026: table does not restack on mobile")
if "Disclosure:" not in comp:
    fail("/blog/best-accountability-apps-2026: the Huntz disclosure is missing")

# The index lists every article, and the blog is reachable from the navigation.
for route in ARTICLES:
    if f'href="{route}"' not in blog_index:
        fail(f"/blog: index does not link to {route}")
if blog_index.count("data-hz-post") < len(ARTICLES):
    fail("/blog: an article card is missing")
for path, fname in PAGES.items():
    if path in ARTICLES or path in ("/terms", "/privacy"):
        continue
    if 'href="/blog"' not in (ROOT / fname).read_text():
        fail(f"{path}: /blog is not reachable from the navigation")

# Sitemap already checked above against PAGES; assert the blog routes explicitly.
sitemap_text = (ROOT / "sitemap.xml").read_text()
for route in ["/blog"] + ARTICLES:
    if f"<loc>{SITE}{route}</loc>" not in sitemap_text:
        fail(f"sitemap missing {route}")

# ---- universal links: AASA + the /hunt fallback (2026-08-22) ----
# A wrong appID, an accidentally indexed invitation page, or a referral token
# that survives into the HTML all fail silently in production, so each is
# asserted here rather than left to review.
AASA_FILES = [".well-known/apple-app-site-association", "apple-app-site-association"]
aasa_raw = {}
for rel in AASA_FILES:
    f = ROOT / rel
    if not f.exists():
        fail(f"AASA missing at /{rel}")
        continue
    aasa_raw[rel] = f.read_text()

if len(aasa_raw) == len(AASA_FILES) and len(set(aasa_raw.values())) != 1:
    fail("AASA copies differ between /.well-known and the root path")

if aasa_raw:
    rel, raw = sorted(aasa_raw.items())[0]
    try:
        aasa = json.loads(raw)
    except json.JSONDecodeError as e:
        aasa = None
        fail(f"AASA is not valid JSON: {e}")

    if aasa is not None:
        try:
            detail, = aasa["applinks"]["details"]
            app_ids = detail["appIDs"]
            components = detail["components"]
            webcredential_apps = aasa["webcredentials"]["apps"]
        except (KeyError, TypeError, ValueError) as e:
            detail = app_ids = components = webcredential_apps = None
            fail(f"AASA is not in the expected applinks/webcredentials shape: {e}")

        # A placeholder that reaches production breaks universal links with no
        # visible symptom, so the app id is pattern-checked, not eyeballed.
        PLACEHOLDERS = ("REALTEAMID", "TEAMID", "APPLE_TEAM_ID", "ABCDE12345",
                        "XXXXXXXXXX", "YOURTEAMID", "TODO", "CHANGEME")
        # Read from the signed Build 7 provisioning profile, whose entitlement is
        # applinks:huntz.ai. Pinned rather than merely pattern-checked because an
        # earlier, well-formed but WRONG candidate (GDRCC5G29F, taken from a
        # development certificate) very nearly shipped, and a wrong team id
        # breaks universal links with no visible symptom.
        EXPECTED_APP_ID = "JVTW9DH25L.ai.huntz.app"
        if webcredential_apps != [EXPECTED_APP_ID]:
            fail(f"AASA: webcredentials apps is {webcredential_apps!r}, expected "
                 f"[{EXPECTED_APP_ID!r}]")
        if app_ids is not None:
            if len(app_ids) != 1:
                fail(f"AASA: expected exactly one appID, found {len(app_ids)}")
            for app_id in app_ids:
                team, _, bundle = app_id.partition(".")
                if bundle != "ai.huntz.app":
                    fail(f"AASA: appID bundle is {bundle!r}, expected 'ai.huntz.app'")
                if not re.fullmatch(r"[A-Z0-9]{10}", team):
                    fail(f"AASA: {team!r} is not a 10-character Apple Team ID")
                if any(ph in app_id.upper() for ph in PLACEHOLDERS):
                    fail(f"AASA: appID {app_id!r} contains a placeholder identifier")
                if app_id != EXPECTED_APP_ID:
                    fail(f"AASA: appID is {app_id!r}, expected {EXPECTED_APP_ID!r} from "
                         "the signed Build 7 provisioning profile")

        # Evaluate the components the way Apple does, so the assertions below are
        # about real matching behaviour rather than the presence of a substring.
        # Every omitted key defaults to "*", which matches everything - including
        # an absent component. That is why a missing "/" has to match ANY path
        # rather than be skipped: an entry like {"?": {"utm_source": "*"}} would
        # associate the whole site, and skipping it would let that through.
        def _glob(pat):
            return "".join(".*" if ch == "*" else "." if ch == "?" else re.escape(ch)
                           for ch in str(pat))

        def _matches(components, path, query=""):
            parsed = dict(urllib.parse.parse_qsl(query, keep_blank_values=True))
            for c in components:
                if not re.fullmatch(_glob(c.get("/", "*")), path):
                    continue
                q = c.get("?")
                if isinstance(q, dict):
                    if not all(k in parsed and re.fullmatch(_glob(v), parsed[k])
                               for k, v in q.items()):
                        continue
                elif isinstance(q, str):
                    if not re.fullmatch(_glob(q), query):
                        continue
                if not re.fullmatch(_glob(c.get("#", "*")), ""):
                    continue
                return not c.get("exclude", False)
            return False

        if components is not None:
            # Invitations, with and without a referral token, must be associated.
            for path, query in [("/hunt/abc123", ""),
                                ("/hunt/abc123", "ref=SOMETOKEN"),
                                ("/hunt/01HZY9K3", "ref=a&utm_source=x"),
                                ("/hunt", ""),
                                ("/auth/callback", ""),
                                ("/auth/callback", "code=SOMEPKCECODE"),
                                ("/mailbox/gmail-action/pair", "pairingId=test&pairingCode=test&signature=test"),
                                ("/auth/callback", "error=access_denied")]:
                if not _matches(components, path, query):
                    fail(f"AASA does not associate /hunt path {path!r} (query {query!r})")
            # Nothing else may leave the browser for the app. Each is tried bare
            # AND with a query, because a component can match on the query alone -
            # {"?": {"utm_source": "*"}} with no "/" key would associate the whole
            # site, and a bare-path check would never notice.
            for path in ["/", "/about", "/contact", "/faq", "/how-it-works",
                         "/accountability-challenges", "/blog",
                         "/blog/best-accountability-apps-2026", "/terms", "/privacy",
                         "/hunts/abc", "/.well-known/apple-app-site-association",
                         "/auth", "/auth/other", "/auth/callbackx", "/auth/reset",
                         "/authx/callback", "/mailbox", "/mailbox/gmail-action/pairx"]:
                for query in ["", "utm_source=x", "ref=y", "code=z", "a=1&b=2"]:
                    if _matches(components, path, query):
                        fail(f"AASA associates unrelated route {path} (query {query!r})")

# The generic invitation content used to live at the repo root (hunt.html),
# reachable directly at the /hunt clean URL. It now lives under api/_lib
# (2026-09-23) so api/hunt.js - which owns /hunt and /hunt/:path+ via the
# rewrites checked below - can read it at runtime as the byte-identical
# fallback for every case it cannot serve a per-Hunt preview. A file at the
# repo root would resolve at /hunt through cleanUrls before any rewrite is
# even considered (Vercel gives the filesystem precedence over rewrites),
# silently shadowing the function for every invitation link, so its absence
# there is asserted explicitly further down.
hunt_file = ROOT / "api" / "_lib" / "hunt-fallback.html"
if not hunt_file.exists():
    fail("api/_lib/hunt-fallback.html was not generated")
else:
    hunt = hunt_file.read_text()

    # This is the fallback served for every invitation api/hunt.js cannot
    # resolve. Nothing in it may read the query string, and nothing may carry
    # an id or token into a request.
    for banned, why in [
        ("location.search", "reads the query string"),
        ("URLSearchParams", "parses the query string"),
        ("searchParams", "parses the query string"),
        ("location.href", "captures the full URL including ?ref="),
        ("document.referrer", "captures the referring URL"),
        ("fetch(", "makes a network request"),
        ("XMLHttpRequest", "makes a network request"),
        ("navigator.sendBeacon", "exfiltrates to an endpoint"),
        ("localStorage", "persists invitation data"),
        ("sessionStorage", "persists invitation data"),
        ("document.cookie", "persists invitation data"),
        ("location.replace", "redirects in JavaScript"),
        ("location.assign", "redirects in JavaScript"),
        ("huntz://", "uses a custom-scheme trick"),
        # The mirror image of the /auth/callback rule. An auth code must not
        # survive in the URL; an invitation must, because the recipient has to
        # reopen this exact link after installing the app. Stripping it here
        # would quietly make every invitation single-use.
        ("history.replaceState", "rewrites the URL, so the invitation could not be reopened"),
        ("history.pushState", "rewrites the URL, so the invitation could not be reopened"),
    ]:
        if banned in hunt:
            fail(f"hunt-fallback.html {why} ({banned!r}) - referral tokens must never be read")

    # No hunt id or referral token can be baked in: the file is constant.
    for leak in ["?ref=", "&ref=", "abc123"]:
        if leak in hunt:
            fail(f"hunt-fallback.html contains {leak!r} - the served bytes must be invitation-agnostic")

    if '<meta name="robots" content="noindex">' not in hunt:
        fail("hunt-fallback.html is not noindex")
    if "<link rel=\"canonical\"" in hunt:
        fail("hunt-fallback.html declares a canonical - it is one file for many URLs")
    if "apple-itunes-app" in hunt:
        fail("hunt-fallback.html is a noindex utility page - it must not carry the Smart App Banner")
    # Launch day, 2026-10-09: the app is on the App Store, so the page sends the
    # recipient to the listing with the home page's own store button. Until
    # then this rule forbade any App Store wording here and required the
    # waitlist CTA instead; it now requires the opposite, deliberately.
    store_links = re.findall(r'<a href="' + re.escape(APP_STORE_URL) + r'"[^>]*>(.*?)</a>', hunt, re.S)
    store_btn = [inner for inner in store_links if "Get Huntz on the App Store" in inner]
    if len(store_btn) != 1:
        fail("hunt-fallback.html does not carry exactly one 'Get Huntz on the App Store' button to the listing")
    elif 'viewBox="0 0 384 512"' not in store_btn[0]:
        fail("hunt-fallback.html's store button lacks the shared Apple mark")
    play_links = re.findall(r'<a href="' + re.escape(PLAY_STORE_URL) + r'"[^>]*>(.*?)</a>', hunt, re.S)
    play_btn = [inner for inner in play_links if "Get Huntz on Google Play" in inner]
    if len(play_btn) != 1:
        fail("hunt-fallback.html does not carry exactly one 'Get Huntz on Google Play' button to the listing")
    elif 'M5.2 2.6c' not in play_btn[0]:
        fail("hunt-fallback.html's Google Play button lacks the shared Play mark")
    if "on your phone" not in hunt:
        fail("hunt-fallback.html must say 'on your phone': the invitation is no longer iPhone-only")
    if "on your iPhone" in hunt:
        fail("hunt-fallback.html says 'on your iPhone', which is not true now that Huntz is on Android")
    if "reopen" not in hunt.lower() and "open the original invitation" not in hunt.lower():
        fail("hunt-fallback.html does not tell the recipient to reopen the invitation after installing")

    # Pre-launch copy that must not come back, and claims Huntz still cannot make.
    for phrase in ["limited beta", "waitlist", "publicly available", "TestFlight",
                   "testflight.apple.com", "automatically join", "automatically added"]:
        if phrase.lower() in hunt.lower():
            fail(f"hunt-fallback.html says {phrase!r}, which is not true of the launched app")

    if f"<loc>{SITE}/hunt" in (ROOT / "sitemap.xml").read_text():
        fail("sitemap lists a /hunt URL - invitation pages must stay unindexed")

# A static file at the repo root would shadow api/hunt.js for the bare /hunt
# path (see the comment above hunt_file): assert it genuinely does not exist,
# rather than trusting that nothing ever re-adds it.
if (ROOT / "hunt.html").exists():
    fail("hunt.html exists at the repo root - it would resolve at /hunt through "
         "cleanUrls before vercel.json's rewrite is ever considered, silently "
         "shadowing api/hunt.js for every invitation link. The fallback content "
         "belongs at api/_lib/hunt-fallback.html only")

# Hosting wiring.
vercel = json.loads((ROOT / "vercel.json").read_text())
rewrites = vercel.get("rewrites", [])
# api/hunt.js, not the static page: both /hunt and /hunt/:path+ must resolve
# a per-Hunt preview when they can, so both are rewritten to the function
# (ahead of the filesystem check that used to serve hunt.html directly).
# ":path+" rather than ":path*" keeps /hunt from matching its own rewrite.
if not any(r.get("source") == "/hunt" and r.get("destination") == "/api/hunt"
           for r in rewrites):
    fail("vercel.json does not rewrite the bare /hunt path to api/hunt.js")
if not any(r.get("source") == "/hunt/:path+" and r.get("destination") == "/api/hunt"
           for r in rewrites):
    fail("vercel.json does not rewrite /hunt/<id> to api/hunt.js")

if not (ROOT / "api" / "hunt.js").exists():
    fail("api/hunt.js was not found")

fn_config = vercel.get("functions", {}).get("api/hunt.js", {})
if "hunt-fallback.html" not in str(fn_config.get("includeFiles", "")):
    fail("vercel.json does not bundle api/_lib/hunt-fallback.html with api/hunt.js "
         "(functions[\"api/hunt.js\"].includeFiles)")
# Vercel reserves /.well-known from redirects and rewrites. Whether a rule would
# actually move the file is asserted behaviourally by the routing matrix further
# down; here we only bar a REWRITE from targeting it, which the matrix does not
# model.
def _rewrite_regex(src: str) -> str:
    """path-to-regexp params as a regex: ":n*" spans segments, ":n+" needs one, ":n" is one."""
    src = re.sub(r":[A-Za-z_][A-Za-z0-9_]*\*", ".*", src)
    src = re.sub(r":[A-Za-z_][A-Za-z0-9_]*\+", ".+", src)
    return re.sub(r":[A-Za-z_][A-Za-z0-9_]*", "[^/]+", src)


for rule in rewrites:
    if re.fullmatch(_rewrite_regex(rule.get("source", "")),
                    "/.well-known/apple-app-site-association"):
        fail("a rewrite would move /.well-known, which Vercel reserves")
# A page that receives single-use auth codes must not be stored anywhere, and the
# header form of the referrer policy beats the meta tag where both apply.
cb_hdrs = next((h for h in vercel.get("headers", []) if h.get("source") == "/auth/callback"), None)
if cb_hdrs is None:
    fail("vercel.json sets no headers for /auth/callback")
else:
    got = {k.get("key", "").lower(): k.get("value", "") for k in cb_hdrs.get("headers", [])}
    if got.get("cache-control") != "no-store":
        fail("/auth/callback is not sent with Cache-Control: no-store")
    if got.get("referrer-policy") != "no-referrer":
        fail("/auth/callback is not sent with Referrer-Policy: no-referrer")
    if got.get("x-content-type-options") != "nosniff":
        fail("/auth/callback is not sent with X-Content-Type-Options: nosniff")
    csp = got.get("content-security-policy", "")
    for directive in ["default-src 'none'", "frame-ancestors 'none'", "form-action 'none'"]:
        if directive not in csp:
            fail(f"/auth/callback CSP is missing {directive!r}")

for rel in AASA_FILES:
    entry = next((h for h in vercel.get("headers", []) if h.get("source") == "/" + rel), None)
    if entry is None:
        fail(f"vercel.json sets no headers for /{rel}")
    elif not any(k.get("key", "").lower() == "content-type"
                 and k.get("value") == "application/json" for k in entry.get("headers", [])):
        fail(f"vercel.json does not serve /{rel} as application/json")


# No served page links a waitlist anchor any more (2026-12-26): the home page has
# no form since the Play launch, and the last two holdouts (/auth/callback's nav
# pill and drawer) now follow the store switch. Scoped to the served files, not
# build/ templates (which keep the pre-launch variants), and to real <a> tags:
# the home page's media-query CSS still names a[href="#waitlist"] as a selector.
for f in sorted(list(ROOT.glob("*.html")) + list((ROOT / "blog").glob("*.html"))
                + list((ROOT / "auth").glob("*.html")) + list((ROOT / "api" / "_lib").glob("*.html"))):
    if re.search(r'<a [^>]*href="/?#waitlist"', f.read_text()):
        fail(f"{f.relative_to(ROOT)}: links /#waitlist, which no longer exists")

# ---- auth callback fallback + apex routing (2026-08-22, Option B) ----
cb_file = ROOT / "auth" / "callback.html"
if not cb_file.exists():
    fail("auth/callback.html was not generated")
else:
    cb = cb_file.read_text()

    # The page is loaded with a single-use auth code in its query string. It may
    # READ the URL - it has to, to tell success from an expired link - but it may
    # never render a value from it, never transmit one, and never persist one.
    for banned, why in [
        ("innerHTML", "writes markup, so a URL value could reach the DOM"),
        ("insertAdjacentHTML", "writes markup, so a URL value could reach the DOM"),
        ("textContent", "writes text, so a URL value could reach the DOM"),
        ("document.write", "writes markup, so a URL value could reach the DOM"),
        ("fetch(", "makes a network request"),
        ("XMLHttpRequest", "makes a network request"),
        ("navigator.sendBeacon", "exfiltrates to an endpoint"),
        ("localStorage", "persists an auth value"),
        ("sessionStorage", "persists an auth value"),
        ("document.cookie", "persists an auth value"),
        ("error_description", "would render Supabase's attacker-controllable text"),
        ("URLSearchParams", "extracts a value from the URL; only presence may be tested"),
        ("searchParams", "extracts a value from the URL; only presence may be tested"),
        (".exec(", "captures a value from the URL; only presence may be tested"),
    ]:
        if banned in cb:
            fail(f"auth/callback.html {why} ({banned!r})")

    # The single-use code must not survive in the address bar or in history.
    if "history.replaceState" not in cb:
        fail("auth/callback.html does not clear the query and fragment from history")
    if '<meta name="referrer" content="no-referrer">' not in cb:
        fail("auth/callback.html does not set a no-referrer policy, so the code would "
             "ride along in subresource Referer headers and into the access log")
    # The referrer policy is only useful if it is parsed before the stylesheet.
    ref_at, css_at = cb.find('name="referrer"'), cb.find('<link rel="stylesheet"')
    if ref_at >= 0 and css_at >= 0 and ref_at > css_at:
        fail("auth/callback.html declares its referrer policy after the stylesheet link")

    if '<meta name="robots" content="noindex">' not in cb:
        fail("auth/callback.html is not noindex")
    if '<link rel="canonical"' in cb:
        fail("auth/callback.html declares a canonical - it is one file for many URLs")
    if "apple-itunes-app" in cb:
        fail("auth/callback.html is a noindex utility page - it must not carry the Smart App Banner")

    # No specimen auth value may be baked into the served bytes.
    for leak in ["?code=", "&code=", "access_token", "refresh_token", "token_hash",
                 "@gmail.com", "@huntz.ai"]:
        if leak in cb:
            fail(f"auth/callback.html contains {leak!r} - the served bytes must be "
                 "account-agnostic")

    # Copy: truthful about what actually happens next.
    # A spent password-reset link must never be told its email was confirmed.
    if "flow=recovery" not in cb:
        fail("auth/callback.html cannot tell a password reset from a signup confirmation")
    if 'href="huntz://"' not in cb:
        fail("auth/callback.html does not offer the approved custom-scheme app fallback")
    if "sign in" not in cb.lower():
        fail("auth/callback.html does not tell the user they still need to sign in")
    # The nav pill and drawer link are the shared "Download app" buttons, plain
    # links to the listing (2026-12-26), so apps.apple.com is allowed as their
    # href; the words "App Store" still never appear: the visible text is
    # "Download app" and the copy stays account-agnostic.
    for phrase in ["App Store", "TestFlight", "testflight.apple.com",
                   "automatically signed in", "you are now signed in", "signed you in"]:
        if phrase.lower() in cb.lower():
            fail(f"auth/callback.html claims {phrase!r}, which it must not")
    if cb.count(f'<a data-hz-desknav href="{APP_STORE_URL}" data-store-link=""') != 1:
        fail("auth/callback.html must carry the live nav 'Download app' pill exactly once")
    if len(re.findall(r'<a href="' + re.escape(APP_STORE_URL) + r'" data-store-link="" [^>]*>.*?<span>Download app</span></a>', cb, re.S)) != 1:
        fail("auth/callback.html must carry the drawer's 'Download app' link exactly once")
    if 'href="/#waitlist"' in cb or 'href="#waitlist"' in cb:
        fail("auth/callback.html links a waitlist anchor that no longer exists")
    # Neutral is the no-JS default. "Confirmed" must never be what someone sees
    # without positive evidence in the URL: mail scanners prefetch these links
    # and burn the token, so a bare visit is not proof that anything worked.
    for block in ("neutral", "ok", "error", "recovery"):
        if f'data-when="{block}"' not in cb:
            fail(f"auth/callback.html has no {block} branch")
    if "[data-when]{ display:none }" not in cb or \
       '[data-when="neutral"]{ display:block }' not in cb:
        fail("auth/callback.html does not default to the neutral branch")
    for state in ("ok", "error", "recovery"):
        if f'html[data-auth="{state}"] [data-when="{state}"]{{ display:block }}' not in cb:
            fail(f"auth/callback.html never reveals its {state} branch")
    if 'data-auth="ok"' in cb[:cb.index("<style")]:
        fail("auth/callback.html hard-codes the confirmed state")

    if f"<loc>{SITE}/auth" in (ROOT / "sitemap.xml").read_text():
        fail("sitemap lists /auth/callback - it must stay unindexed")

# The entitlement signed into Build 7 is applinks:huntz.ai - the bare apex. That
# is only meaningful if the apex serves the file itself, which is what the
# routing matrix below proves. Recorded here so the connection is not lost.
SIGNED_ASSOCIATED_DOMAIN = "applinks:huntz.ai"

# Production routing, simulated. The apex redirect is the one change here that can
# take the live marketing site down: if the host condition matched www as well as
# the apex, every www request would redirect to itself in a loop. So rather than
# trusting one reading of Vercel's matching rules, the rule is evaluated under
# BOTH possible semantics - an unanchored regex search, and Vercel wrapping the
# value as ^(?:value)$ - and required to behave identically and correctly under
# each. Writing the value with explicit anchors is what makes that true.
vercel = json.loads((ROOT / "vercel.json").read_text())
redirects = vercel.get("redirects", [])
if len(redirects) != 1:
    fail(f"expected exactly one redirect rule, found {len(redirects)}")
else:
    rule = redirects[0]

    def host_matches(value, host, wrap):
        rx = f"^(?:{value})$" if wrap else value
        return re.search(rx, host) is not None

    def source_matches(source, path):
        # path-to-regexp compiles "/(<re>)" to "^/(<re>)" with an optional
        # trailing delimiter; Vercel matches the pathname only, never the query.
        return re.fullmatch(source.replace("(?!", "(?!") + r"[/#?]?", path) \
            or re.fullmatch(source, path)

    def outcome(host, path, wrap):
        if not host_matches(rule["has"][0]["value"], host, wrap):
            return "SERVE"
        m = source_matches(rule["source"], path)
        if not m:
            return "SERVE"
        return rule["destination"].replace("$1", m.group(1))

    APEX, WWW = "huntz.ai", "www.huntz.ai"
    MATRIX = [
        # The apex serves these directly. Everything Apple fetches, plus the two
        # universal-link paths: an auth callback in particular must never be
        # bounced to another origin carrying its code.
        (APEX, "/.well-known/apple-app-site-association", "SERVE"),
        (APEX, "/apple-app-site-association", "SERVE"),
        (APEX, "/hunt", "SERVE"),
        (APEX, "/hunt/test-hunt", "SERVE"),
        (APEX, "/hunt/test-hunt/", "SERVE"),
        (APEX, "/auth/callback", "SERVE"),
        # A trailing slash must not push a path back into the cross-host
        # redirect - least of all the auth callback, which would carry its
        # single-use code to another origin.
        (APEX, "/auth/callback/", "SERVE"),
        (APEX, "/apple-app-site-association/", "SERVE"),
        # The two apex-served pages load these, and /auth/callback ships a CSP
        # whose 'self' is the apex. Bounced to www they would be refused as
        # cross-origin and the page would render unstyled.
        (APEX, "/assets/fonts.601bc53b.css", "SERVE"),
        (APEX, "/favicon.ico", "SERVE"),
        (APEX, "/favicon-48x48.png", "SERVE"),
        (APEX, "/icon-192.png", "SERVE"),
        (APEX, "/icon-512.png", "SERVE"),
        (APEX, "/apple-touch-icon.png", "SERVE"),
        # Ordinary apex marketing traffic still goes to the canonical www host.
        (APEX, "/", "https://www.huntz.ai/"),
        (APEX, "/about", "https://www.huntz.ai/about"),
        (APEX, "/how-it-works", "https://www.huntz.ai/how-it-works"),
        (APEX, "/faq", "https://www.huntz.ai/faq"),
        (APEX, "/blog", "https://www.huntz.ai/blog"),
        (APEX, "/blog/best-accountability-apps-2026",
               "https://www.huntz.ai/blog/best-accountability-apps-2026"),
        (APEX, "/contact", "https://www.huntz.ai/contact"),
        (APEX, "/terms", "https://www.huntz.ai/terms"),
        (APEX, "/privacy", "https://www.huntz.ai/privacy"),
        (APEX, "/accountability-challenges",
               "https://www.huntz.ai/accountability-challenges"),
        (APEX, "/sitemap.xml", "https://www.huntz.ai/sitemap.xml"),
        # Near-misses must not be mistaken for the exempt paths.
        (APEX, "/hunts/foo", "https://www.huntz.ai/hunts/foo"),
        (APEX, "/apple-app-site-association-x",
               "https://www.huntz.ai/apple-app-site-association-x"),
        (APEX, "/auth/callbackx", "https://www.huntz.ai/auth/callbackx"),
        (APEX, "/auth/other", "https://www.huntz.ai/auth/other"),
        (APEX, "/assetsx/a.css", "https://www.huntz.ai/assetsx/a.css"),
        (APEX, "/iconography.png", "https://www.huntz.ai/iconography.png"),
        (APEX, "/api/contact", "https://www.huntz.ai/api/contact"),
        # THE LOOP TEST. www is the canonical host and must never be redirected,
        # whatever the path, under either matching semantics.
        (WWW, "/", "SERVE"),
        (WWW, "/about", "SERVE"),
        (WWW, "/blog", "SERVE"),
        (WWW, "/hunt/test-hunt", "SERVE"),
        (WWW, "/auth/callback", "SERVE"),
        (WWW, "/.well-known/apple-app-site-association", "SERVE"),
    ]
    for wrap in (False, True):
        how = "wrapped as ^(?:v)$" if wrap else "unanchored search"
        for host, path, expected in MATRIX:
            got = outcome(host, path, wrap)
            if got != expected:
                fail(f"routing ({how}): {host}{path} -> {got}, expected {expected}")

    # The AASA must be unreachable by any future redirect, not merely by this one.
    for r in redirects + vercel.get("rewrites", []):
        for aasa_path in ["/.well-known/apple-app-site-association",
                          "/apple-app-site-association"]:
            if r in redirects:
                if outcome(APEX, aasa_path, True) != "SERVE" or \
                   outcome(WWW, aasa_path, True) != "SERVE":
                    fail(f"a redirect rule would move {aasa_path}")
            elif re.fullmatch(r["source"].replace(":path*", ".*"), aasa_path):
                fail(f"a rewrite rule would move {aasa_path}")


# ---- in-app browser notice (2026-10-19) ----
# TikTok's and Instagram's in-app browsers will not hand a link to the App
# Store, so build/in-app-notice.js adds a "how to open this in your browser"
# card inside those two browsers only. Every generated page with an App Store
# button carries that script exactly once; no other page does; and the card is
# built by the script, so none of its markup or wording may be in served HTML.
# (test/in-app-notice.test.js runs the shipped script against a stand-in DOM.)
NOTICE_MARKERS = ("data-hz-inapp", "Having trouble downloading Huntz", "can block the App Store",
                  "Open in external browser", "Open in browser", "Copy link", "Link copied")
notice_files = ([ROOT / v for v in PAGES.values()]
                + [ROOT / "api/_lib/home-fallback.html", ROOT / "api/_lib/hunt-fallback.html",
                   ROOT / "auth/callback.html"])
for f in notice_files:
    t = f.read_text()
    rel = f.relative_to(ROOT)
    scripts = [m for m in re.findall(r"<script>(.*?)</script>", t, re.S) if "data-hz-inapp-notice" in m]
    # /auth/callback carries the shared nav and drawer "Download app" links since
    # 2026-12-26 but never the notice: it is reached from an email, never from a
    # creator's post inside TikTok or Instagram.
    has_button = APP_STORE_URL in t and rel != pathlib.Path("auth/callback.html")
    if has_button and len(scripts) != 1:
        fail(f"{rel}: has an App Store button but carries the in-app notice script {len(scripts)} times (expected 1)")
    if not has_button and scripts:
        fail(f"{rel}: has no App Store button, so it must not carry the in-app notice script")
    markup = re.sub(r"<!--.*?-->", "", re.sub(r"<(script|style)\b.*?</\1>", "", t, flags=re.S | re.I), flags=re.S)
    for marker in NOTICE_MARKERS:
        if marker in markup:
            fail(f"{rel}: in-app notice markup/wording {marker!r} is in the served HTML; only the script may build it")


# ---- PostHog website analytics (2026-11-01) ----
# build/analytics.js, inlined at the end of <head> on every public page and on
# the Hunt pages api/hunt.js resolves. It must never reach the pages that handle
# invitation tokens, auth codes, pairing signatures or payout returns, so those
# are checked here by absence. (test/analytics.test.js runs the shipped script.)
ANALYTICS_OPT_OUT = ["api/_lib/hunt-fallback.html", "auth/callback.html", "mailbox/gmail-action/pair.html",
                     "payouts/return.html", "payouts/refresh.html"]
analytics_tokens = set()
for f in [ROOT / v for v in PAGES.values()] + [ROOT / "api/_lib/home-fallback.html"]:
    t = f.read_text()
    rel = f.relative_to(ROOT)
    if t.count("posthog.init(") != 1:
        fail(f"{rel}: expected the analytics script exactly once, found {t.count('posthog.init(')}")
        continue
    analytics_tokens.update(re.findall(r"posthog\.init\('([^']+)'", t))
    for need in ("var HOSTS = ['huntz.ai', 'www.huntz.ai'];", "respect_dnt: true", "autocapture: false",
                 "person_profiles: 'always'", "persistence: 'localStorage+cookie'", "cross_subdomain_cookie: false",
                 "disable_session_recording: true"):
        if need not in t:
            fail(f"{rel}: analytics script lacks {need!r}")
    for banned in ("cookieless_mode", "persistence: 'memory'", "autocapture: true", ".identify(", ".alias("):
        if banned in t:
            fail(f"{rel}: analytics script must not contain {banned!r}")
for rel in ANALYTICS_OPT_OUT:
    if "posthog" in (ROOT / rel).read_text().lower():
        fail(f"{rel}: must not carry analytics (it handles tokens, codes or signatures)")
api_analytics = (ROOT / "api/_lib/analytics.js").read_text()
api_tokens = set(re.findall(r'POSTHOG_PROJECT_TOKEN: "([^"]+)"', api_analytics))
if len(analytics_tokens) != 1 or api_tokens != analytics_tokens:
    fail("analytics: the pages and api/_lib/analytics.js do not share exactly one project token")
# The only Content-Security-Policy headers belong to the pages that run no analytics.
for rule in vercel.get("headers", []):
    if any(h["key"] == "Content-Security-Policy" for h in rule["headers"]) and \
            rule["source"] not in ("/mailbox/gmail-action/pair", "/payouts/(return|refresh)", "/auth/callback"):
        fail(f"vercel.json: {rule['source']} sets a CSP; the analytics script needs the PostHog hosts allowed there")


# ---- internal links resolve (2026-11-28) ----
# Every root-relative href on every built public page must land on a page we
# serve (or an existing file), so a comparison article cannot link to a slug
# that was renamed or never written.
_served = set(PAGES) | {"/hunt", "/auth/callback", "/blog"}
for path, fname in PAGES.items():
    for href in re.findall(r'href="(/[^"]*)"', (ROOT / fname).read_text()):
        target = re.split(r"[#?]", href)[0] or "/"
        if target in _served or (ROOT / target.lstrip("/")).is_file() or \
                (ROOT / (target.strip("/") + ".html")).is_file() or target.startswith(("/hunt/", "/assets/")):
            continue
        fail(f"{path}: internal link {href} does not resolve to a built page")

# ---- article freshness (2026-11-28) ----
for route in ARTICLES:
    src = json.loads((ROOT / f"build/blog{route[len('/blog'):]}.json").read_text())
    html_ = (ROOT / PAGES[route]).read_text()
    upd = src.get("updated")
    ld_ = re.findall(r'"dateModified":\s*"([^"]+)"', html_)
    if ld_ != [upd or src["published"]]:
        fail(f"{route}: JSON-LD dateModified {ld_} does not match the source")
    shows = "Last updated" in html_
    if shows != bool(upd and upd != src["published"]):
        fail(f"{route}: 'Last updated' line {'present' if shows else 'missing'} against the source dates")
    if f'>{src.get("eyebrow", "BLOG")}</div>' not in html_:
        fail(f"{route}: eyebrow {src.get('eyebrow', 'BLOG')!r} not rendered")


# ---- product imagery and /press (2026-11-28) ----
import json as _json
_press = (ROOT / "press.html").read_text()
if "<title>Huntz Press Kit | Huntz</title>" not in _press or ">Huntz press kit</h1>" not in _press:
    fail("/press: title or H1 changed")
for needle in ("Huntz is a challenge app where you put real money on your goal and get it back when you finish",
               "is not a hunting app, a treasure-hunt app or a scavenger-hunt app", "team@huntz.ai"):
    if needle not in _press:
        fail(f"/press: missing {needle!r}")
for _slug in ("wake-up-challenge", "step-challenge", "workout-challenge", "reading-challenge", "group-accountability"):
    _t = (ROOT / f"{_slug}.html").read_text()
    for _m in (f'og:image" content="https://www.huntz.ai/assets/social/og-{_slug}.jpg"',
               f'twitter:image" content="https://www.huntz.ai/assets/social/og-{_slug}.jpg"'):
        if _m not in _t:
            fail(f"/{_slug}: per-page share image missing ({_m})")
    if 'alt="Huntz app' not in _t or 'loading="lazy"' not in _t:
        fail(f"/{_slug}: screenshot with Huntz app alt text and lazy loading missing")
if 'alt="Huntz app' not in (ROOT / "how-it-works.html").read_text():
    fail("/how-it-works: screenshot missing")
for _f in sorted((ROOT / "assets/screens").iterdir()) + sorted((ROOT / "assets/social").iterdir()):
    if _f.stat().st_size > 300_000:
        fail(f"{_f.name}: over 300 KB")
_home = (ROOT / "index.html").read_text()
for _blob in __import__("re").findall(r'<script type="application/ld\+json">(.*?)</script>', _home):
    _o = _json.loads(_blob)
    if _o.get("@type") == "MobileApplication" and not (_o.get("screenshot") and _o.get("image")):
        fail("/: MobileApplication lacks screenshot/image")
    if _o.get("@type") == "Organization" and not (_o.get("logo") and _o.get("image")):
        fail("/: Organization lacks logo/image")
    for _u in (_o.get("screenshot") or []):
        if not (ROOT / _u.replace("https://www.huntz.ai/", "")).exists():
            fail(f"/: structured data screenshot missing on disk: {_u}")

# Press lives in the small legal row beside Terms and Privacy, in that order, never in the main footer row (founder, 2026-11-28).
import re as _re
for _page in ("about.html", "faq.html", "how-it-works.html", "step-challenge.html"):
    _nav = _re.search(r'<nav data-hz-footernav.*?</nav>', (ROOT / _page).read_text(), _re.S)
    if not _nav:
        fail(f"{_page}: footer nav missing")
        continue
    _main, _, _legal = _nav.group(0).partition("<span")
    if "/press" in _main:
        fail(f"{_page}: Press is still in the main footer row")
    if _re.findall(r'href="(/[a-z]+)"', _legal) != ["/terms", "/privacy", "/press"]:
        fail(f"{_page}: legal row must be Terms, Privacy, Press")
# One screenshot at most per use-case page, directly after a paragraph (founder, 2026-11-28).
for _slug in ("wake-up-challenge", "step-challenge", "workout-challenge", "reading-challenge", "group-accountability", "how-it-works"):
    _t = (ROOT / f"{_slug}.html").read_text()
    if _t.count('<img src="/assets/screens/') != 1:
        fail(f"/{_slug}: expected exactly one app screenshot")

if failures:
    print(f"FAIL ({len(failures)}):")
    for m in failures:
        print("  -", m)
    sys.exit(1)
print(f"OK: {len(PAGES)} pages, {len(titles)} unique titles, sitemap + robots + icons verified")
print(f"OK: AASA at {len(AASA_FILES)} paths for {EXPECTED_APP_ID}, {SIGNED_ASSOCIATED_DOMAIN}, /hunt fallback token-safe")
print(f"OK: /auth/callback fallback code-safe, apex routing matrix {len(MATRIX)}x2 verified")
print(f"OK: analytics script once on {len(PAGES) + 1} public pages, absent from {len(ANALYTICS_OPT_OUT)} token-handling pages, one project token")
print("OK: /press, per-page share cards, screenshots with alt text, JSON-LD images verified")
