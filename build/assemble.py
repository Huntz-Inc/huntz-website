#!/usr/bin/env python3
"""Build the Huntz landing page into one self-contained HTML file.

    python3 build/assemble.py

Reads the Claude Design export in build/source/, inlines React + the design
runtime + the webfonts, applies the documented content edits, and writes:

  index.html                          — the deployed site (repo root)
  build/huntz-landing.artifact.html   — body-only variant for a Claude artifact

React and the fonts are downloaded once into build/vendor/ and cached, so the
first run needs network access and later runs don't. Nothing is fetched at
page-view time except PostHog's own analytics script, and only on huntz.ai and
www.huntz.ai (build/analytics.js; see README.md, "Analytics").
"""
import base64, json, re, sys, urllib.request, pathlib

BUILD = pathlib.Path(__file__).resolve().parent
ROOT = BUILD.parent
SRC = BUILD / "source"
VENDOR = BUILD / "vendor"
VENDOR.mkdir(exist_ok=True)
(VENDOR / "fonts").mkdir(exist_ok=True)

# Absolute base URL used for og:image and og:url. Must match the canonical
# domain configured in Vercel — huntz.ai 308-redirects to www.huntz.ai, and a
# share image behind a redirect is not reliably fetched by social crawlers.
# If the apex is ever made primary instead, change this back to https://huntz.ai.
SITE_URL = "https://www.huntz.ai"

# react@18.3.1 UMD — the exact versions the design runtime pins, with the
# integrity hashes it ships; verified on download so a bad CDN response fails
# the build instead of silently shipping.
PINNED = {
    "react.js": ("https://unpkg.com/react@18.3.1/umd/react.production.min.js",
                 "sha384-DGyLxAyjq0f9SPpVevD6IgztCFlnMF6oW/XQGmfe+IsZ8TqEiDrcHkMLKI6fiB/Z"),
    "react-dom.js": ("https://unpkg.com/react-dom@18.3.1/umd/react-dom.production.min.js",
                     "sha384-gTGxhz21lVGYNMcdJOyq01Edg0jhn/c22nsx0kyqP0TxaV5WVdsSH1fSDUf5YJj1"),
}
FONTS_CSS_URL = ("https://fonts.googleapis.com/css2?family=Playfair+Display:"
                 "ital,wght@0,500;0,600;0,700;1,500;1,600&family=Figtree:"
                 "wght@400;500;600;700;800&display=swap")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")


def fetch(url: str, dest: pathlib.Path, sri: str | None = None) -> bytes:
    """Download once into build/vendor/, then reuse. Verifies SRI when given."""
    if not dest.exists():
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req) as r:
            dest.write_bytes(r.read())
    data = dest.read_bytes()
    if sri:
        import hashlib
        got = "sha384-" + base64.b64encode(hashlib.sha384(data).digest()).decode()
        if got != sri:
            sys.exit(f"integrity mismatch for {url}\n  expected {sri}\n  got      {got}")
    return data


html = (SRC / "Huntz Landing.dc.html").read_text()
support = (SRC / "support.js").read_text()
react = fetch(PINNED["react.js"][0], VENDOR / "react.js", PINNED["react.js"][1]).decode()
react_dom = fetch(PINNED["react-dom.js"][0], VENDOR / "react-dom.js", PINNED["react-dom.js"][1]).decode()
fonts_css = fetch(FONTS_CSS_URL, VENDOR / "fonts.css").decode()

# ---- 1. fonts: keep latin subsets only, inline woff2 as data URIs ----
faces = re.findall(r"/\* ([a-z-]+) \*/\s*(@font-face \{[^}]+\})", fonts_css)
kept = []
for subset, block in faces:
    if subset != "latin":
        continue
    m = re.search(r"url\((https://[^)]+\.woff2)\)", block)
    if not m:
        sys.exit("no woff2 url in block")
    url = m.group(1)
    b64 = base64.b64encode(fetch(url, VENDOR / "fonts" / url.rsplit("/", 1)[1])).decode()
    kept.append(block.replace(url, f"data:font/woff2;base64,{b64}"))
print(f"embedded {len(kept)} latin font faces")
font_style = "<style>\n/* Playfair Display + Figtree, latin subset, embedded */\n" + "\n".join(kept) + "\n</style>"

# ---- 2. swap the Google Fonts links for the embedded style ----
link_re = re.compile(
    r'<link rel="preconnect" href="https://fonts\.googleapis\.com">\s*'
    r'<link rel="preconnect" href="https://fonts\.gstatic\.com" crossorigin="anonymous">\s*'
    r'<link rel="stylesheet" href="https://fonts\.googleapis\.com/css2[^"]*">'
)
assert link_re.search(html), "font links not found"
# The home page links the fonts as a shared cached asset; the artifact keeps
# them inline. A token marks the spot until the variants split below.
html = link_re.sub("<!--HZ:FONTS-->", html)

# ---- 2b. content edits requested 2026-07-29 (deviations from the original export) ----
# (1) Footer "Contact" goes to email instead of the CTA section.
before = html
html = html.replace(
    """<a href="#cta" style="display:block;font:500 14.5px 'Figtree',Arial,Helvetica,sans-serif;color:#4A453C;text-decoration:none;transition:color .3s ease" style-hover="color:#C24E1F">Contact</a>""",
    """<a href="mailto:team@huntz.ai" style="display:block;font:500 14.5px 'Figtree',Arial,Helvetica,sans-serif;color:#4A453C;text-decoration:none;transition:color .3s ease" style-hover="color:#C24E1F">Contact</a>""",
)
assert html != before, "Contact link not found"

# (2) Drop Blog + Careers footer links until they exist.
for label in ("Blog", "Careers"):
    before = html
    html = re.sub(
        r'\s*<a href="#top"[^>]*>' + label + r'<span[^>]*>COMING SOON</span></a>',
        "", html)
    assert html != before, label + " link not found"

# (3) Drop the whole footer icon row — LinkedIn/TikTok/Instagram don't exist
# yet, and the EMAIL button was redundant (footer "Contact" and the CTA card
# both already link to team@huntz.ai).
html, n = re.subn(
    r'\s*<div style="display:flex;gap:10px;flex-wrap:wrap;font:600 10\.5px[^>]*>.*?</a>\s*</div>',
    "", html, flags=re.S)
assert n == 1, f"expected 1 footer icon row, removed {n}"
assert "LINKEDIN" not in html and "TIKTOK" not in html and "INSTAGRAM" not in html

# (4) FAQ fee copy: no percentage until the ProductConfig number is final.
before = html
html = html.replace(
    "10% service and verification fee when you join a hunt.",
    "Only a service fee when you join a hunt.",
)
assert html != before, "fee copy not found"

# (5) Terms of Service + Privacy Policy: hash-routed full pages (#/terms,
# #/privacy) that take over the viewport — works in the single file and the
# artifact, which can't host separate files. Content lives in legal-overlay.html.
for label, anchor in (("Terms of service", "/terms"), ("Privacy policy", "/privacy")):
    old = f"""<a href="#top" style="display:block;font:500 14.5px 'Figtree',Arial,Helvetica,sans-serif;color:#4A453C;text-decoration:none;transition:color .3s ease" style-hover="color:#C24E1F">{label}</a>"""
    assert old in html, label + " link not found"
    html = html.replace(old, old.replace('href="#top"', f'href="{anchor}"'))

# The two documents are generated from counsel's text by build/legal_build.py;
# the shell here only supplies chrome, routing, and the contents navigation.
legal = (BUILD / "legal-overlay.html").read_text()
for token, doc in (("{{TERMS}}", "legal-terms.html"), ("{{PRIVACY}}", "legal-privacy.html")):
    src = BUILD / doc
    if not src.exists():
        sys.exit(f"missing {doc} — run: python3 build/legal_build.py")
    assert token in legal, f"{token} placeholder not found"
    legal = legal.replace(token, src.read_text())
# The overlay is injected into the ARTIFACT variant only, further down. The
# home page stopped embedding both legal documents: /terms and /privacy are
# real routes, and duplicating ~220 KB of legal text on home hurt both weight
# and semantics (three h1-bearing documents in one page source).

# ---- 2c. design improvements requested 2026-07-29 (second round) ----

# (I-2) "Upcoming" hunt cards become actionable: click/Enter scrolls to the
# final CTA, focuses the email field, and records the interest (submitted with
# the email once the waitlist backend is wired).
HUNT_NAMES = ["Apply to jobs", "Post content", "Read books", "Stay fit", "Live stream"]
_card_i = {"i": 0}
def _card_attrs(m):
    i = _card_i["i"]; _card_i["i"] += 1
    n = HUNT_NAMES[i]
    # role/tabIndex/aria-label are launch-switch-aware (App Store section
    # below): plateRole/plateTabIndex/pickAria<i> resolve to undefined once
    # the App Store link is live, so the runtime drops the attributes and the
    # card goes inert without a template fork.
    return ('<div data-plate="" onClick="{{ pick%d }}" onKeyDown="{{ pickkey%d }}" role="{{ plateRole }}" tabIndex="{{ plateTabIndex }}" '
            'aria-label="{{ pickAria%d }}" style="cursor:pointer;scroll-snap-align:start;' % (i, i, i))
html, n = re.subn(r'<div data-plate="" style="scroll-snap-align:start;', _card_attrs, html)
assert n == 5, f"expected 5 hunt cards, patched {n}"

# Each card states its outcome before it's clicked — otherwise a curious tap
# silently assigns an interest the visitor never asked for.
stake_row = ("""<div style="display:flex;justify-content:space-between;gap:10px;font:500 10.5px 'Figtree',Arial,Helvetica,sans-serif;"""
             """letter-spacing:.1em;color:currentColor"><span style="opacity:.85">STAKE</span><span style="font-weight:700">FROM $50</span></div>""")
assert html.count(stake_row) == 5, f"expected 5 stake rows, found {html.count(stake_row)}"
card_cta = ("""<div style="display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:4px;padding-top:12px;"""
            """border-top:1px solid currentColor;font:700 9.5px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.15em;color:currentColor">"""
            """<span>I WANT THIS HUNT</span><span aria-hidden="true">&#8594;</span></div>""")
html = html.replace(stake_row, stake_row + card_cta)

# (I-3a) FAQ rows respond to Enter/Space, not only clicks.
html, n = re.subn(r'onClick="\{\{ toggle(\d) \}\}" role="button" tabIndex="0"',
                  r'onClick="{{ toggle\1 }}" onKeyDown="{{ faqkey\1 }}" role="button" tabIndex="0"', html)
assert n == 5, f"expected 5 FAQ rows, patched {n}"

# (I-3b) Visible keyboard focus everywhere.
old = "input::placeholder{color:#948D80}"
assert old in html
html = html.replace(old, old + "\na:focus-visible,button:focus-visible,[role=\"button\"]:focus-visible{outline:2px solid #C24E1F;outline-offset:3px}"
    # (I-4b) Mobile: the fixed nav wrapped to 162px tall at phone widths (logo +
    # 4 links stacked). Below 640px keep logo + CTA only — sections are a swipe away.
    + "\n@media (max-width:640px){#hz-nav a[href=\"#mechanic\"],#hz-nav a[href=\"#challenges\"],#hz-nav a[href=\"#why\"]{display:none}}")

# (I-4) Mobile: the FAQ subtitle was nowrap and overflowed at 375px.
before = html
html = html.replace(";color:#4A453C;white-space:nowrap\">The five we get every day.",
                    ";color:#4A453C\">The five we get every day.")
assert html != before, "FAQ subtitle not found"

# (I-5a) Waitlist form: real validation, busy state, inline errors.
hero_btn = """<button type="submit" style="padding: 15px 24px; background: #C24E1F; border: 1.5px solid #C24E1F; color: #F3EFE7; font: 700 12px 'Figtree',Arial,Helvetica,sans-serif; letter-spacing: .12em; cursor: pointer; border-radius: 0; font-family:'Figtree',Arial,Helvetica,sans-serif; transition: background .25s ease, border-color .25s ease, transform .12s ease" style-hover="background:#16130E;border-color:#16130E" style-active="transform:translateY(2px)">JOIN THE WAITLIST</button>"""
assert hero_btn in html
html = html.replace(hero_btn, hero_btn.replace('<button type="submit" ', '<button type="submit" disabled="{{ busy1 }}" ').replace(">JOIN THE WAITLIST<", ">{{ heroBtn }}<"))

final_btn = """<button type="submit" style="padding:17px 28px;background:#C24E1F;border:1px solid #C24E1F;border-radius:14px;color:#F3EFE7;font:700 12.5px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.12em;cursor:pointer;box-shadow:0 18px 30px -22px rgba(194,78,31,.9);transition:background .3s ease,border-color .3s ease,transform .15s ease" style-hover="background:#16130E;border-color:#16130E" style-active="transform:translateY(2px)">JOIN THE WAITLIST</button>"""
assert final_btn in html
html = html.replace(final_btn, final_btn.replace('<button type="submit" ', '<button type="submit" disabled="{{ busy2 }}" ').replace(">JOIN THE WAITLIST<", ">{{ finalBtn }}<"))

err_div = """<sc-if value="{{ %s }}"><div style="flex:1 1 100%%;font:600 11.5px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.04em;color:#C24E1F">{{ %s }}</div></sc-if>"""
old = "\n          </form>\n        </sc-if>"
assert html.count(old) == 1
html = html.replace(old, "\n            " + err_div % ("err1", "err1") + old)
old = "\n            </form>\n          </sc-if>"
assert html.count(old) == 1
html = html.replace(old, "\n              " + err_div % ("err2", "err2") + old)

# (I-2b) Interest chip above the final form.
old = """<div id="fin-form" style="opacity:0;transform:translateY(20px)">"""
assert old in html
html = html.replace(old, old + """\n          <sc-if value="{{ interest }}"><div style="display:inline-flex;align-items:center;gap:9px;margin-bottom:14px;padding:6px 8px 6px 12px;border:1px solid rgba(194,78,31,.45);border-radius:20px;font:700 9.5px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.14em;color:#C24E1F;text-transform:uppercase">Joining for: {{ interest }}<button type="button" onClick="{{ clearInterest }}" aria-label="Remove this interest" style="width:18px;height:18px;display:flex;align-items:center;justify-content:center;border:0;border-radius:50%;background:rgba(194,78,31,.12);color:#C24E1F;font:400 11px 'Figtree',Arial,Helvetica,sans-serif;cursor:pointer;padding:0" style-hover="background:#C24E1F;color:#F3EFE7">&#10005;</button></div></sc-if>""")

# (I-5b) Logic class: validated submit with Mailchimp-ready endpoint.
old = "state = { sub1: false, sub2: false };"
assert old in html
html = html.replace(old, "state = { sub1: false, sub2: false, busy1: false, busy2: false, err1: '', err2: '', interest: '' };")

old = """  submitHero = (e) => { e.preventDefault(); const i = e.target.querySelector('input'); if (i && i.value.indexOf('@') > 0) this.setState({ sub1: true }); };
  submitFinal = (e) => { e.preventDefault(); const i = e.target.querySelector('input'); if (i && i.value.indexOf('@') > 0) this.setState({ sub2: true }); };"""
assert old in html
html = html.replace(old, """  // Waitlist backend: the Loops newsletter-form endpoint (JSON replies, CORS
  // enabled for browser POSTs). Empty = local confirmation only.
  WAITLIST_ENDPOINT = 'https://app.loops.so/api/newsletter-form/cmwilpplp044x0jylopv2w9nf';
  // Client-side bot trap: a generic honeypot name, never sent to the endpoint.
  WAITLIST_HONEYPOT = 'b_b7144d02c740628b3280ff55f_3ee28a30af';
  emailOk(v) { return /^[^\\s@]+@[^\\s@]+\\.[^\\s@]{2,}$/.test(v); }
  submit(e, n) {
    e.preventDefault();
    const i = e.target.querySelector('input');
    const v = i ? i.value.trim() : '';
    if (!this.emailOk(v)) { this.setState({ ['err' + n]: "That email doesn't look right. Check it and try again." }); return; }
    if (!this.WAITLIST_ENDPOINT) { this.setState({ ['sub' + n]: true, ['err' + n]: '' }); return; }
    this.setState({ ['busy' + n]: true, ['err' + n]: '' });
    const FALLBACK = "Couldn't join right now. Try again, or email team@huntz.ai.";
    const RATE = "Too many tries. Give it a minute and try again.";
    const done = (ok, msg) => this.setState(ok
      ? { ['sub' + n]: true, ['busy' + n]: false }
      : { ['busy' + n]: false, ['err' + n]: msg || FALLBACK });
    // Honeypot: a bot that fills the hidden trap field gets a fake success and no request.
    const trap = e.target.querySelector('input[name="' + this.WAITLIST_HONEYPOT + '"]');
    if (trap && trap.value) { done(true); return; }
    fetch(this.WAITLIST_ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: 'email=' + encodeURIComponent(v) + '&userGroup=android-notify&source=website'
    }).then(r => {
      if (r.status === 429) { done(false, RATE); return null; }
      return r.json().catch(() => ({})).then(j => {
        // "Email already on list" is a success from the visitor's point of view.
        if ((r.ok && j && j.success === true) || (j && /already/i.test(String(j.message || '')))) done(true);
        else done(false);
      });
    }).catch(() => done(false));
  }
  submitHero = (e) => this.submit(e, 1);
  submitFinal = (e) => this.submit(e, 2);
  clearInterest = () => this.setState({ interest: '' });
  pickHunt(name) {
    this.setState({ interest: name });
    this.playFinale(true);
    const cta = document.getElementById('cta');
    if (cta) cta.scrollIntoView({ block: 'start' });
    setTimeout(() => { const i = document.querySelector('#fin-form input'); if (i) i.focus({ preventScroll: true }); }, 80);
  }""")

old = "if (!this._faqToggles) this._faqToggles = [0, 1, 2, 3, 4].map(i => () => this.toggleFaq(i));"
assert old in html
html = html.replace(old, old + """
    if (!this._faqKeys) this._faqKeys = [0, 1, 2, 3, 4].map(i => (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); this.toggleFaq(i); } });
    if (!this._picks) {
      const names = ['Apply to jobs', 'Post content', 'Read books', 'Stay fit', 'Live stream'];
      this._picks = names.map(n => () => this.pickHunt(n));
      this._pickKeys = names.map(n => (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); this.pickHunt(n); } });
    }""")

old = "toggle0: this._faqToggles[0], toggle1: this._faqToggles[1], toggle2: this._faqToggles[2], toggle3: this._faqToggles[3], toggle4: this._faqToggles[4]"
assert old in html
html = html.replace(old, old + """,
      faqkey0: this._faqKeys[0], faqkey1: this._faqKeys[1], faqkey2: this._faqKeys[2], faqkey3: this._faqKeys[3], faqkey4: this._faqKeys[4],
      pick0: this._picks[0], pick1: this._picks[1], pick2: this._picks[2], pick3: this._picks[3], pick4: this._picks[4],
      pickkey0: this._pickKeys[0], pickkey1: this._pickKeys[1], pickkey2: this._pickKeys[2], pickkey3: this._pickKeys[3], pickkey4: this._pickKeys[4],
      err1: this.state.err1, err2: this.state.err2, busy1: this.state.busy1, busy2: this.state.busy2,
      interest: this.state.interest, clearInterest: this.clearInterest,
      heroBtn: this.state.busy1 ? 'JOINING…' : 'JOIN THE WAITLIST',
      finalBtn: this.state.busy2 ? 'JOINING…' : 'JOIN THE WAITLIST'""")

# (I-3c) Contrast: the muted warm gray was ~2.8:1 on the cream ground at 11px.
# #6E6759 keeps the same warm hue at ~4.6:1. Applies to template + legal overlay.
n = html.count("#948D80")
assert n > 20, f"unexpected #948D80 count {n}"
html = html.replace("#948D80", "#6E6759")

# (6) Fix: nav/anchor links never scrolled. html{scroll-behavior:smooth} makes
# every anchor jump animate, and the page's 60fps animation loop cancels the
# animation each frame, so it never moves. Native wheel/trackpad scrolling was
# unaffected. Dropping the rule makes nav clicks jump directly to the section.
before = html
html = html.replace("html{scroll-behavior:smooth}", "")
assert html != before, "scroll-behavior rule not found"

# (8) iOS: the page drifted sideways and juddered while scrolling on a phone.
# Two causes, both invisible on desktop:
#
#   a) `background-attachment: fixed` on <body>. iOS Safari does not really
#      implement it — it re-rasterises the gradient against the visual viewport
#      on every momentum-scroll frame, which reads as the page wobbling. The
#      gradient is moved to a fixed pseudo-element instead, which iOS composites
#      properly and which looks identical on desktop.
#   b) `overflow-x: hidden` was on <body> but not <html>, so the document
#      element stayed a horizontal scroll container and iOS allowed sideways
#      panning/rubber-banding. `overflow-x: clip` on both suppresses the pan
#      without creating a scroll container (the `hidden` line stays first as a
#      fallback for older engines).
BODY_CSS_OLD = ("body{margin:0;font-family:'Figtree',Arial,Helvetica,sans-serif;background:#F1EBE0;"
                "background-image:radial-gradient(120% 85% at 50% -10%,#FBF8F2 0%,#F3EEE5 42%,#EBE4D7 100%);"
                "background-attachment:fixed;color:#16130E;overflow-x:hidden;")
assert BODY_CSS_OLD in html, "body background rule not found"
html = html.replace(BODY_CSS_OLD,
    "body{margin:0;font-family:'Figtree',Arial,Helvetica,sans-serif;background:#F1EBE0;"
    "color:#16130E;overflow-x:hidden;overflow-x:clip;overscroll-behavior-x:none;")

STYLE_ANCHOR = "a{color:#16130E}a:hover{color:#C24E1F}"
assert STYLE_ANCHOR in html
html = html.replace(STYLE_ANCHOR,
    "html{overflow-x:hidden;overflow-x:clip;overscroll-behavior-x:none}\n"
    # The gradient <body> used to paint with background-attachment:fixed.
    "body::before{content:'';position:fixed;inset:0;z-index:-2;pointer-events:none;"
    "background-image:radial-gradient(120% 85% at 50% -10%,#FBF8F2 0%,#F3EEE5 42%,#EBE4D7 100%)}\n"
    # Keep a sideways swipe on the Hunts carousel from chaining to the page.
    "#ch-rail{overscroll-behavior-x:contain}\n"
    + STYLE_ANCHOR)

# (7) No em dashes anywhere in the copy. Each one is repunctuated for its own
# sentence rather than swapped for a single substitute, so the rhythm survives:
# a colon where a list follows, a period where two statements were joined.
#
# The hero eyebrow kept its em dash from 2026-07-29 (a middot got lost against
# the page's dot-grid background at that letter spacing) until launch day,
# 2026-10-09, when the no-dashes rule was extended to it. A colon rather than
# a middot, for that same legibility reason. The export carries this eyebrow
# pattern exactly once, so one swap covers both the home page and the artifact.
EM_DASH_COPY = [
    ("HUNTZ — THE MARKETPLACE FOR ACCOUNTABILITY",
     "HUNTZ: THE MARKETPLACE FOR ACCOUNTABILITY"),
    ("Finish and you get 100% back — plus a share of the stakes forfeited by everyone who quit.",
     "Finish and you get 100% back, plus a share of the stakes forfeited by everyone who quit."),
    ("One proof per session — a photo, a screenshot, a check-in.",
     "One proof per session: a photo, a screenshot, a check-in."),
    # The em-dash fix here also drops the 48-hour settlement claim: the
    # approved Terms promise payouts after conclusion + verification + any
    # dispute window, not a clock (founder direction, 2026-08-13).
    ("plus a capped share of the stakes forfeited by those who quit — both settled to your account within 48 hours of the hunt closing.",
     "plus a capped share of the stakes forfeited by those who quit. Both are settled to your account once the Hunt closes and verification is complete."),
    ("Every hunt publishes its rules before you join — allowed misses, grace days, deadlines.",
     "Every hunt publishes its rules before you join: allowed misses, grace days, deadlines."),
    ("checked against the hunt's rules — an automated first pass, human review for anything unclear,",
     "checked against the hunt's rules: an automated first pass, human review for anything unclear,"),
]
for old, new in EM_DASH_COPY:
    assert old in html, "em-dash copy not found: " + old[:60]
    html = html.replace(old, new)

# ---- 2d. SEO phase 1 content edits (2026-08-13, approved plan) ----

# The five use-case pages (build/pages/*.json) are linked from the footer too.
USE_CASE_LINKS = [("wake-up-challenge", "Wake-up challenge"), ("step-challenge", "Step challenge"),
                  ("workout-challenge", "Workout challenge"), ("reading-challenge", "Reading challenge"),
                  ("group-accountability", "Group accountability")]

# (S-1) Footer becomes the crawlable route map. "How it works" points at the
# dedicated page (the home section keeps its header anchor), and the new
# Accountability challenges and FAQ pages join the PLATFORM column.
LINK_STYLE = ('style="display:block;font:500 14.5px \'Figtree\',Arial,Helvetica,sans-serif;color:#4A453C;'
              'text-decoration:none;transition:color .3s ease" style-hover="color:#C24E1F"')
old = f'<a href="#mechanic" {LINK_STYLE}>How it works</a>'
assert old in html, "footer How it works not found"
html = html.replace(old,
    f'<a href="/how-it-works" {LINK_STYLE}>How it works</a>\n'
    f'            <a href="/accountability-challenges" {LINK_STYLE}>Accountability challenges</a>\n'
    f'            <a href="/faq" {LINK_STYLE}>FAQ</a>\n'
    + "".join(f'            <a href="/{s}" {LINK_STYLE}>{l}</a>\n' for s, l in USE_CASE_LINKS).rstrip("\n"))

# (S-2) About is a real page now; the COMING SOON pill comes off.
old = (f'<a href="#top" {LINK_STYLE}>About<span style="display:inline-block;margin-left:9px;padding:3px 8px;'
       'border-radius:20px;background:rgba(194,78,31,.12);color:#C24E1F;white-space:nowrap;'
       "font:700 8px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.14em;vertical-align:1.5px\">COMING SOON</span></a>")
assert old in html, "footer About not found"
html = html.replace(old, f'<a href="/about" {LINK_STYLE}>About</a>\n'
                         f'            <a href="/blog" {LINK_STYLE}>Blog</a>')

# (S-3) Contact gets its own page; the page itself carries the mailto.
old = f'<a href="mailto:team@huntz.ai" {LINK_STYLE}>Contact</a>'
assert old in html, "footer Contact not found"
html = html.replace(old, f'<a href="/contact" {LINK_STYLE}>Contact</a>')

# Press sits in the small legal column beside Terms and Privacy (founder, 2026-11-28).
old = f'<a href="/privacy" {LINK_STYLE}>Privacy policy</a>'
assert old in html, "footer Privacy not found"
html = html.replace(old, old + f'\n            <a href="/press" {LINK_STYLE}>Press</a>')


# (S-4) Removed 2026-08-13 (founder decision): no hero pre-launch disclaimer.
# The waitlist CTA and the COMING SOON labels carry the pre-launch signal.

# (S-5) The dark HUNT No.0412 example card keeps the design's own "PAID IN 48H"
# chip (founder direction, restored 2026-08-13). The unqualified prose promise
# that used to repeat the claim was dropped in the em-dash pass above and stays
# dropped, so the phrase survives exactly once: on the card that is labeled as
# an example directly underneath it.
assert html.count("PAID IN 48H") == 1, "settlement chip not found"

# The worked example is labeled as such, in the founder's exact wording.
old = 'PAID IN 48H</span>\n        </div>'
assert old in html, "settlement strip not found"
html = html.replace(old, old + '\n        '
    '<div style="padding:9px 15px 11px;font:500 9.5px/1.7 \'Figtree\',Arial,Helvetica,sans-serif;'
    'letter-spacing:.02em;color:rgba(243,239,231,.6)">'
    "Example outcome. Each Hunt's rules and verification method are shown before you join.</div>")

# (S-6) The email fields relied on placeholder text alone; give them a
# programmatic label without changing the design.
n = html.count('<input type="email" required="" placeholder="you@email.com"')
assert n == 2, f"expected 2 email inputs, found {n}"
html = html.replace('<input type="email" required="" placeholder="you@email.com"',
                    '<input type="email" required="" aria-label="Email address" placeholder="you@email.com"')

# (S-7) Home keeps its five FAQ answers and links the full page.
old = '>The five we get every day. Not here? team@huntz.ai</p>'
assert old in html, "FAQ subtitle not found"
html = html.replace(old,
    '>The five we get every day. More answers on the <a href="/faq" style="color:#C24E1F">full FAQ</a>. '
    'Not here? team@huntz.ai</p>')

# (S-9) Waitlist anchor and Hunts-section anchor (2026-08-13 correction pass).
# The hero form container becomes #waitlist so every JOIN THE WAITLIST button
# can target and focus one form, on-page and cross-page. The Upcoming section
# is renamed #hunts so the #challenges hash can be reserved as a legacy
# redirect to the /accountability-challenges hub.
assert html.count('id="join"') == 1
html = html.replace('id="join"', 'id="waitlist"')
assert '"#join"' not in html

assert html.count('<a href="#cta"') == 1  # the nav JOIN THE WAITLIST button
html = html.replace('<a href="#cta"', '<a href="#waitlist"')

assert html.count('id="challenges"') == 1
html = html.replace('id="challenges"', 'id="hunts"')
# Three occurrences: the nav HUNTS link, the footer Upcoming hunts link, and
# the mobile-nav CSS selector from (I-4b), which must track the rename.
n = html.count('href="#challenges"')
assert n == 3, f"expected 3 #challenges occurrences (2 links + 1 CSS selector), found {n}"
html = html.replace('href="#challenges"', 'href="#hunts"')
assert "#challenges" not in html

# ---- 2e. site navigation (2026-08-13): one route table, three surfaces ----
# Header bar, mobile drawer and page footers are all generated from ROUTES, so a
# destination cannot exist in one surface and be missing from another, and the
# active-route marking is derived rather than hand-written per page.
INK, BODYC, MUTED, CLAY = "#16130E", "#4A453C", "#6E6759", "#C24E1F"
CREAM = "#F3EFE7"
DONE = "#4F6A45"   # the design's own colour for a completed state
SERIF = "'Playfair Display','Times New Roman',serif"
SANS = "'Figtree',Arial,Helvetica,sans-serif"

# (href, drawer/footer label, header label, in the desktop header?, only >=900px?)
ROUTES = [
    ("/",                          "Home",         "HOME",         False, False),
    ("/how-it-works",              "How it works", "HOW IT WORKS", True,  False),
    ("/accountability-challenges", "Challenges",   "CHALLENGES",   True,  False),
    ("/faq",                       "FAQ",          "FAQ",          True,  False),
    ("/blog",                      "Blog",         "BLOG",         True,  True),
    ("/about",                     "About",        "ABOUT",        True,  True),
    ("/contact",                   "Contact",      "CONTACT",      True,  True),
    ("/terms",                     "Terms",        "TERMS",        False, False),
    ("/privacy",                   "Privacy",      "PRIVACY",      False, False),
    ("/press",                     "Press",        "PRESS",        False, False),
]

# `current` is the route the page is being generated for, so the active state is
# baked into the HTML: no flash, no JavaScript, and it survives with JS off. The
# home page is always "/" whatever the hash, so /#waitlist is not a second page.
def _cur(href: str, current: str) -> str:
    return ' aria-current="page"' if href == current else ""

NAV_CSS = f"""
/* Navigation. The drawer is the only navigation below 641px, so the desktop bar
   and its CTA come off and the menu button comes on at exactly that width. */
[data-hz-menu-btn]{{ display:none }}
#hz-menu[hidden]{{ display:none !important }}
#hz-menu{{ display:block }}
@media (max-width:640px){{
  [data-hz-menu-btn]{{ display:inline-flex !important }}
  [data-hz-desknav]{{ display:none !important }}
}}
/* About and Contact would push the bar into a second line on small laptops. */
@media (max-width:899px){{ [data-hz-wide]{{ display:none !important }} }}
[data-hz-menu-btn]:focus-visible,#hz-menu a:focus-visible,#hz-menu button:focus-visible{{
  outline:2px solid {CLAY}; outline-offset:2px }}
[data-hz-navlink]:hover{{ color:{INK} }}
[data-hz-drawerlink]:hover{{ color:{CLAY} }}
/* Two balanced columns of comfortable tap targets instead of a ragged wrap. */
@media (max-width:640px){{
  [data-hz-footernav]{{ display:grid !important; grid-template-columns:repeat(2,minmax(0,1fr));
                        gap:0 18px !important; margin-left:0 !important }}
  /* The legal row (Terms, Privacy, Press) is wrapped so it can sit right on desktop; the wrapper
     carries an inline display:flex, which only !important can unseat. */
  [data-hz-footernav] > span{{ display:contents !important }}
  [data-hz-footernav] a{{ display:flex; align-items:center; min-height:44px; margin-left:0 !important }}
}}
"""

MENU_BUTTON = (
    '<button type="button" data-hz-menu-btn aria-controls="hz-menu" aria-expanded="false" '
    'aria-label="Menu" style="align-items:center;justify-content:center;flex-direction:column;'
    f'gap:5px;width:44px;height:44px;margin:-5px 0;padding:0;border:0;background:transparent;cursor:pointer;color:{INK}">'
    + '<span aria-hidden="true" style="display:block;width:22px;height:2px;background:currentColor"></span>' * 3
    + "</button>"
)


def header_nav(current: str) -> str:
    """The content-page desktop bar. Home lives on the logo, so it is not a link here."""
    base = (f"font:600 11px {SANS};letter-spacing:.14em;text-decoration:none;"
            "padding:7px 0;border-bottom:2px solid transparent")
    out = []
    for href, _label, head_label, in_head, wide in ROUTES:
        if not in_head:
            continue
        on = href == current
        style = base + (f";color:{INK};border-bottom-color:{CLAY}" if on else f";color:{MUTED}")
        out.append(f'<a href="{href}" data-hz-navlink{" data-hz-wide" if wide else ""}'
                   f'{_cur(href, current)} style="{style}">{head_label}</a>')
    return "\n    ".join(out)


def drawer(current: str, waitlist_href: str) -> str:
    """Full-height sheet: every route plus the waitlist action, one tap each.
    The waitlist/App Store choice is the module-level APP_STORE_URL switch
    (defined with the rest of the App Store launch switch patch, in 2f below),
    so this one shared function renders the right thing on every page from a
    single build-time constant, with no parameter threaded through most call
    sites. There used to be a per-call opt-out keyword for /auth/callback
    (whose copy stays account-agnostic, see its own build/check.py rule) and
    the /hunt fallback opted out the same way until the app launched
    (2026-10-09); the auth page kept its "JOIN THE WAITLIST" link until Huntz
    was on both stores (2026-12-26). Now every page follows the switch."""
    links = []
    for href, _label, head_label, _in_head, _wide in ROUTES:
        on = href == current
        style = (f"display:flex;align-items:center;min-height:52px;font:600 12.5px {SANS};"
                 "letter-spacing:.13em;text-decoration:none;border-bottom:1px solid rgba(22,19,14,.10);"
                 + (f"padding-left:13px;border-left:3px solid {CLAY};color:{CLAY}"
                    if on else f"padding-left:0;color:{INK}"))
        links.append(f'<a href="{href}" data-hz-drawerlink{_cur(href, current)} '
                     f'style="{style}">{head_label}</a>')
    if APP_STORE_URL:
        cta = (f'<a href="{APP_STORE_URL}" data-store-link="" style="display:flex;align-items:center;justify-content:center;'
               f'gap:10px;min-height:52px;margin-top:20px;background:{CLAY};color:{CREAM};font:700 12px {SANS};'
               f'letter-spacing:.12em;text-decoration:none">{apple_mark(18)}<span>Download app</span></a>')
    else:
        cta = (f'<a href="{waitlist_href}" style="display:flex;align-items:center;justify-content:center;'
               f'min-height:52px;margin-top:20px;background:{CLAY};color:{CREAM};font:700 12px {SANS};'
               f'letter-spacing:.12em;text-decoration:none">JOIN THE WAITLIST</a>')
    return f"""<div id="hz-menu" hidden tabindex="-1" role="dialog" aria-modal="true" aria-label="Site menu" style="position:fixed;inset:0;z-index:90;outline:0">
  <div data-hz-scrim style="position:absolute;inset:0;background:rgba(22,19,14,.5)"></div>
  <nav data-hz-panel aria-label="Site" style="position:absolute;top:0;left:0;right:0;max-height:100%;overflow-y:auto;overscroll-behavior:contain;-webkit-overflow-scrolling:touch;background:{CREAM};border-bottom:1px solid rgba(22,19,14,.14);padding:0 clamp(20px,5vw,44px) 24px">
    <div style="display:flex;align-items:center;justify-content:space-between;gap:14px;height:64px">
      <span style="font:800 20px {SANS};letter-spacing:-.02em;color:{INK}">HUNTZ<span style="color:{CLAY}">.</span></span>
      <button type="button" data-hz-menu-close aria-label="Close menu" style="display:inline-flex;align-items:center;justify-content:center;width:44px;height:44px;padding:0;border:0;background:transparent;color:{INK};font:400 21px/1 {SANS};cursor:pointer">&#10005;</button>
    </div>
    <div style="display:flex;flex-direction:column">
      {chr(10).join("      " + l for l in links).strip()}
    </div>
    {cta}
  </nav>
</div>"""


def footer_nav(current: str) -> str:
    """Content-page footer row: one flex line on desktop, two even columns on phones."""
    base = f"font:600 11px {SANS};letter-spacing:.12em;text-decoration:none"
    def link(href, label, extra=""):
        on = href == current
        style = base + (f";color:{CLAY}" if on else f";color:{MUTED}") + extra
        return f'<a href="{href}"{_cur(href, current)} style="{style}">{label.upper()}</a>'
    main = [link(h, hl) for h, _l, hl, _ih, _w in ROUTES if h not in ("/terms", "/privacy", "/press")]
    legal = [link(h, hl) for h, _l, hl, _ih, _w in ROUTES if h in ("/terms", "/privacy", "/press")]
    return ('<nav data-hz-footernav aria-label="Footer" style="display:flex;flex-wrap:wrap;gap:10px 22px;'
            'align-items:baseline;margin-top:26px;padding-top:22px;border-top:1px solid rgba(22,19,14,.14)">\n    '
            + "\n    ".join(main)
            + '\n    <span style="margin-left:auto;display:flex;gap:22px">'
            + "".join(legal) + "</span>\n  </nav>")


# The controller is deliberately outside the design runtime: it delegates from
# `document`, so it keeps working across a React re-render, and it owns nothing
# React renders except the button's aria state, which it re-asserts if the bar
# is ever rebuilt while the sheet is open.
NAV_JS = """<script>
(function () {
  var open = false, opener = null, savedY = 0, obs = null;
  function panel() { var m = document.getElementById('hz-menu'); return m && m.querySelector('[data-hz-panel]'); }
  function sync() {
    var b = document.querySelectorAll('[data-hz-menu-btn]');
    for (var i = 0; i < b.length; i++) b[i].setAttribute('aria-expanded', open ? 'true' : 'false');
  }
  function focusable() {
    var p = panel();
    if (!p) return [];
    return Array.prototype.filter.call(
      p.querySelectorAll('a[href],button:not([disabled]),input,select,textarea,[tabindex]:not([tabindex="-1"])'),
      function (el) { return el.getClientRects().length > 0; });
  }
  function openMenu(trigger) {
    var m = document.getElementById('hz-menu');
    if (!m || open) return;
    opener = trigger || document.activeElement;
    open = true;
    m.hidden = false;
    // iOS ignores overflow:hidden on a scrolled document, so the body is pinned
    // at its current offset and released to the same offset on close.
    savedY = window.pageYOffset || document.documentElement.scrollTop || 0;
    document.documentElement.style.overflow = 'hidden';
    document.body.style.position = 'fixed';
    document.body.style.top = -savedY + 'px';
    document.body.style.left = '0';
    document.body.style.right = '0';
    document.body.style.width = '100%';
    sync();
    m.focus({ preventScroll: true });
    if (window.MutationObserver) {
      obs = new MutationObserver(sync);
      obs.observe(document.body, { childList: true, subtree: true });
    }
  }
  function closeMenu(restoreFocus) {
    var m = document.getElementById('hz-menu');
    if (!m || !open) return;
    open = false;
    m.hidden = true;
    if (obs) { obs.disconnect(); obs = null; }
    document.documentElement.style.overflow = '';
    document.body.style.position = '';
    document.body.style.top = '';
    document.body.style.left = '';
    document.body.style.right = '';
    document.body.style.width = '';
    window.scrollTo(0, savedY);
    sync();
    if (restoreFocus !== false && opener && opener.isConnected) opener.focus({ preventScroll: true });
    opener = null;
  }
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    var btn = t.closest('[data-hz-menu-btn]');
    if (btn) { e.preventDefault(); open ? closeMenu() : openMenu(btn); return; }
    if (!open) return;
    if (t.closest('[data-hz-menu-close]') || t.closest('[data-hz-scrim]')) { e.preventDefault(); closeMenu(); return; }
    // Selecting a destination closes the sheet; focus follows the navigation,
    // so it is not pulled back to the button that is about to disappear.
    if (t.closest('#hz-menu a[href]')) closeMenu(false);
  });
  document.addEventListener('keydown', function (e) {
    if (!open) return;
    if (e.key === 'Escape' || e.key === 'Esc') { e.preventDefault(); closeMenu(); return; }
    if (e.key !== 'Tab') return;
    var f = focusable();
    if (!f.length) return;
    var first = f[0], last = f[f.length - 1];
    if (e.shiftKey && (document.activeElement === first || !panel().contains(document.activeElement))) {
      e.preventDefault(); last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault(); first.focus();
    }
  });
  // A phone rotated to landscape, or a window dragged wider, must not leave the
  // sheet open over a desktop layout whose menu button is no longer rendered.
  addEventListener('resize', function () { if (open && innerWidth > 640) closeMenu(false); });
})();
</script>"""


# In-app browser notice (2026-10-19). TikTok's and Instagram's in-app browsers
# will not hand a link to the App Store, so the "Download on the App Store"
# button looks dead to a visitor who came from a creator's post. This script,
# build/in-app-notice.js, adds a small card (how to open the page in the real
# browser, a "Copy link" fallback, a dismiss control) ONLY when the user agent
# is one of those two browsers; the card is built by the script and is not in
# any generated HTML. It goes on every page that has an App Store button: the
# home page, the content pages, the blog and its articles, and the /hunt
# page (api/hunt.js serves that file's bytes, so resolved Hunts carry it too).
# It stays off /auth/callback, whose copy never claims the App Store, and off
# the legal pages, which have no button. The file's header comment is for
# readers of the source; it is not shipped. See test/in-app-notice.test.js.
_IN_APP_SRC = (BUILD / "in-app-notice.js").read_text()
_IN_APP_BODY = re.sub(r"\A/\*.*?\*/\n", "", _IN_APP_SRC, count=1, flags=re.S)
assert _IN_APP_BODY != _IN_APP_SRC and "</script" not in _IN_APP_BODY.lower(), "in-app-notice.js header/shape"
IN_APP_JS = "<script>\n" + _IN_APP_BODY.rstrip("\n") + "\n</script>"


# (N-1) The home bar gets the menu button. It is plain markup with no runtime
# binding, so the delegated controller in NAV_JS keeps working across a React
# re-render, and the button is the only header control left below 641px.
old = 'style-active="transform:translateY(1px)">JOIN THE WAITLIST</a>'
assert html.count(old) == 1, "nav CTA not found"
html = html.replace(old, old + "\n    " + MENU_BUTTON)

# ---- 2f. App Store launch switch (2026-09-25, founder decision) ----
# ONE constant flips the home page, and the shared mobile drawer on every
# page, from "join the waitlist" to "download on the App Store". Empty
# (default) leaves every existing waitlist piece exactly as it renders today:
# each patch below has its own untouched default branch. Set APP_STORE_URL to
# the live App Store listing and: the nav CTA and the drawer's own link (2e
# above) become "Download app" links, with the Apple mark below, to that URL;
# the hero and the closing CTA carry Apple's own "Download on the App Store"
# badge instead of a pill (founder revision, 2026-10-09: see the badge block
# below); the five interest plates go inert (no click handler, no button
# role, no aria-label); and the waitlist form survives as a relocated,
# retitled Android fallback, directly under the closing badge, with a small
# link to it under the hero's badge. See README.md, "App Store launch
# switch", for the day-of-approval steps.
#
# This is the one value to change on launch day: it feeds the Component
# class field directly (AS-5 below) and drawer() reads it too, so both
# surfaces flip together from this single assignment.
APP_STORE_URL = "https://apps.apple.com/app/id6802558635"

# The known App Store listing URL, independent of the switch above: CSS can't
# read a JS/Python constant, so HOME_NAV_CSS (below) matches this literal
# directly to pre-hide the nav's live link on mobile, whether or not the
# switch is on yet. Change it only if the listing URL itself ever changes,
# and keep it equal to APP_STORE_URL's own value once that goes live.
APP_STORE_URL_LITERAL = "https://apps.apple.com/app/id6802558635"

# Huntz's Google Play listing (2026-12-26, Huntz is on Google Play). Same
# one-constant arrangement as APP_STORE_URL: the home closing section's second
# store button, the Component's PLAY_STORE_URL field (AS-5) and the Android
# link routine below all read this one value.
PLAY_STORE_URL = "https://play.google.com/store/apps/details?id=ai.huntz.app"

# Every "Download app" button that points at the App Store carries
# data-store-link="". On an Android device this routine, the only user-agent
# test on the site, points those buttons at Google Play instead; with no
# JavaScript the App Store link simply stays. It rides in NAV_JS, which every
# page that has a store button already carries.
ANDROID_LINK_JS = (
    "  // Android visitors: the buttons marked data-store-link open Google Play.\n"
    "  if (/Android/.test(navigator.userAgent)) {\n"
    "    var stores = document.querySelectorAll('a[data-store-link]');\n"
    "    for (var s = 0; s < stores.length; s++) stores[s].setAttribute('href', '" + PLAY_STORE_URL + "');\n"
    "  }\n")
assert NAV_JS.count("})();\n</script>") == 1, "NAV_JS tail not found"
NAV_JS = NAV_JS.replace("})();\n</script>", ANDROID_LINK_JS + "})();\n</script>")

# ---- 2f-bis. PostHog website analytics (2026-11-01) ----
# The project token is a public, write-only key: PostHog designs it to sit in
# page source, and this repo is public by design. It is defined here and
# nowhere else in the build. The api/ functions get the same value through the
# generated api/_lib/analytics.js (written below), so there are two copies at
# most and test/analytics.test.js fails if they ever differ.
POSTHOG_PROJECT_TOKEN = "phc_A4buFSjkR5ephS7noLfcGKSM7fx67vKGNE7a4p5iTrnb"

# build/analytics.js is the whole client: the guards (huntz.ai and www.huntz.ai
# only, never with Do Not Track), PostHog's loader and init options, and the
# click/submit handlers. Its header comment is for readers of the source and is
# not shipped, the same arrangement as build/in-app-notice.js.
_ANALYTICS_SRC = (BUILD / "analytics.js").read_text()
_ANALYTICS_BODY = re.sub(r"\A/\*.*?\*/\n", "", _ANALYTICS_SRC, count=1, flags=re.S)
assert _ANALYTICS_BODY != _ANALYTICS_SRC and "</script" not in _ANALYTICS_BODY.lower(), "analytics.js header/shape"
for _ph in ("__POSTHOG_TOKEN__", "__WAITLIST_CTA__"):
    assert _ANALYTICS_BODY.count(_ph) == 1, f"analytics.js: placeholder {_ph} must appear exactly once"
# The home page has no email form and no #waitlist anchor any more (Huntz is on
# Google Play, 2026-12-26); the one remaining "#waitlist" link is the
# account-agnostic /auth/callback page's, which is still the waitlist.
ANALYTICS_JS = ("<script>\n" + _ANALYTICS_BODY.rstrip("\n")
                .replace("__POSTHOG_TOKEN__", POSTHOG_PROJECT_TOKEN)
                .replace("__WAITLIST_CTA__", "join_waitlist")
                + "\n</script>")
assert not any(_ph in ANALYTICS_JS for _ph in ("__POSTHOG_TOKEN__", "__WAITLIST_CTA__")), \
    "analytics.js: unfilled placeholder"


def with_analytics(page: str) -> str:
    """Adds the analytics script to a public page, once, at the end of <head>.
    Applied by hand to each public page at its write site, so the pages that
    must never run analytics (/auth/callback, the payout and Gmail pairing
    pages, the unresolved /hunt fallback, the Claude artifact) are opted out by
    the absence of this call, and test/analytics.test.js pins both lists."""
    assert page.count("</head>") == 1, "analytics: expected exactly one </head>"
    assert "posthog.init(" not in page, "analytics: page already carries the PostHog snippet"
    return page.replace("</head>", ANALYTICS_JS + "\n</head>", 1)


# The one place the api/ functions learn the token and the script. Generated,
# like the other copies under api/_lib; api/hunt.js adds ANALYTICS_SCRIPT (with
# the validated Hunt id stamped on its tag) to a resolved /hunt/<id> page, and
# test/analytics.test.js compares both constants with this file and with the
# pages. The unresolved /hunt fallback deliberately does not use it.
(ROOT / "api" / "_lib").mkdir(parents=True, exist_ok=True)
(ROOT / "api" / "_lib" / "analytics.js").write_text(
    "'use strict';\n"
    "// GENERATED by build/assemble.py (PostHog website analytics). Do not edit by hand:\n"
    "// change POSTHOG_PROJECT_TOKEN in build/assemble.py or the script in build/analytics.js,\n"
    "// then rebuild. The token is PostHog's public, write-only project key.\n"
    "module.exports = Object.freeze({\n"
    f"  POSTHOG_PROJECT_TOKEN: {json.dumps(POSTHOG_PROJECT_TOKEN)},\n"
    f"  ANALYTICS_SCRIPT: {json.dumps(ANALYTICS_JS)},\n"
    "});\n")


# Single-path Apple logo mark for our own accent pills (the nav link, the
# drawer's own link, and the inner pages' and /hunt buttons), once
# APP_STORE_URL is live. (The hero and closing CTA carry Apple's badge
# instead, below; this mark is not Apple's artwork.) No external asset: fill
# is currentColor, so it always matches its own link's text colour with no
# colour of its own, and vertically centred by their flex styling. A function
# rather than a constant because the nav link (smaller text) and the
# drawer/page links (larger text) each need a different fixed pixel
# size (2026-09-25 founder feedback: the original 0.8em read as "super tiny"
# at ~10px, so this is sized in px against each button's actual rendered
# size instead of scaling off font-size again) - the viewBox keeps the glyph
# itself proportioned, so only width/height change per call site.
def apple_mark(px: int) -> str:
    return (f'<svg aria-hidden="true" viewBox="0 0 384 512" width="{px}px" height="{px}px" '
            'style="flex:0 0 auto" xmlns="http://www.w3.org/2000/svg">'
            '<path fill="currentColor" d="M318.7 268.7c-.2-36.7 16.4-64.4 50-84.8-18.8-26.9-47.2-41.7-84.7-44.6-35.5-2.8-74.3 20.7-88.5 20.7-15 0-49.4-19.7-76-19.7C63.3 141.2 4 184.8 4 273.5q0 39.3 14.4 81.2c12.8 36.7 59 126.7 107.2 125.2 25.2-.6 43-17.9 75.8-17.9 31.8 0 48.3 17.9 76.4 17.9 48.6-.7 90.4-82.5 102.6-119.3-65.2-30.7-61.7-90-61.7-91.9zm-56.6-164.2c27.3-32.4 24.8-61.9 24-72.5-24.1 1.4-52 16.4-67.9 34.9-17.5 19.8-27.8 44.3-25.6 71.9 26.1 2 49.9-11.4 69.5-34.3z"/></svg>')

# Single-path Google Play triangle for the Google Play button: the same shape of
# helper as apple_mark (fill is currentColor, fixed pixel size, centred by the
# button's own flex styling), so the two marks match in size and colour. Not
# Google's artwork: a plain monochrome triangle.
def play_mark(px: int) -> str:
    return (f'<svg aria-hidden="true" viewBox="0 0 24 24" width="{px}px" height="{px}px" '
            'style="flex:0 0 auto" xmlns="http://www.w3.org/2000/svg">'
            '<path fill="currentColor" d="M5.2 2.6c-.5.3-.8.8-.8 1.5v15.8c0 .7.3 1.2.8 1.5.5.3 1.1.3 1.7-.1l13-7.9c.5-.3.8-.8.8-1.4s-.3-1.1-.8-1.4L6.9 2.7c-.6-.4-1.2-.4-1.7-.1z"/></svg>')


# Apple's official "Download on the App Store" badge, black version, English
# (US-UK), for the hero and the closing CTA (founder revision, 2026-10-09:
# the two big pills become the badge; our small accent pill stays in the nav
# and the drawer). The artwork is Apple's, used unaltered as a referenced
# file: never inlined, recoloured, filtered, faded, animated or given a hover
# state, and its link carries no animation of its own. What Apple's marketing
# guidelines (https://developer.apple.com/app-store/marketing/guidelines/,
# "Graphic Standards") ask for, and where it is met:
#   - the artwork exactly as supplied, grey outline included: the file below
#     is pinned by SHA-256, so the build stops if it is ever edited;
#   - at least 40px high on screen: 48px, and 44px at 640px and below, in the
#     style block (APP_STORE_BADGE_CSS);
#   - clear space of a quarter of the badge height on every side (12px at
#     48px, 11px at 44px): whatever sits beside or under a badge is 20px or
#     more away;
#   - one badge per layout: the hero and the closing section are two layouts
#     a full page apart.
#
# Source: Apple's App Store Marketing Tools, which tools.applemediaservices.com/
# app-store/ now forwards to, for this app's listing:
#   https://toolbox.marketingtools.apple.com/en-us/app-store/us/app/6802558635
# Its "Download Badges" button serves
#   https://toolbox.marketingtools.apple.com/api/v2/badges/download-on-the-app-store/black/en-us/download
# a zip whose black.svg is this file (the same bytes the tool's own embed code
# serves from .../badges/download-on-the-app-store/black/en-us), fetched
# 2026-10-09. The file's own <title> is
# Download_on_the_App_Store_Badge_US-UK_RGB_blk_4SVG_092917; it is 119.66 x 40
# user units, so the on-screen width follows from the height. If Apple ever
# reissues the badge, replace the file and update the pin on purpose.
#
# build/source/ holds the file as downloaded; section 4 serves it from
# assets/ under a content-hashed name, like the other shared assets, so the
# one-year immutable cache that vercel.json gives /assets/ is safe.
import hashlib
APP_STORE_BADGE_SRC = SRC / "app-store-badge-black-en-us.svg"
APP_STORE_BADGE_SHA256 = "a26fc5b38380272c92e9019a2eb8b45542a66814b3e2b203772db8904b9fb99f"
APP_STORE_BADGE_BYTES = APP_STORE_BADGE_SRC.read_bytes()
assert hashlib.sha256(APP_STORE_BADGE_BYTES).hexdigest() == APP_STORE_BADGE_SHA256, (
    "build/source/app-store-badge-black-en-us.svg is not the badge Apple supplied (SHA-256 pin)")
APP_STORE_BADGE_HREF = f"/assets/app-store-badge-black.{APP_STORE_BADGE_SHA256[:8]}.svg"
APP_STORE_BADGE_ALT = "Download on the App Store"
# 144 x 48 is the badge's own 2.99:1 shape at the desktop height; the CSS below
# sets the displayed height and lets the width follow.
APP_STORE_BADGE_LINK = (
    '<a href="{{ appStoreUrl }}" data-appstore-badge="" '
    f'aria-label="{APP_STORE_BADGE_ALT}">'
    f'<img src="{APP_STORE_BADGE_HREF}" alt="{APP_STORE_BADGE_ALT}" width="144" height="48"></a>')
# The link only shrink-wraps the image (a rounded box, so the keyboard focus
# ring from (I-3b) follows the badge's own corners); the image has no
# transition, transform or filter, and nothing here reacts to hover.
APP_STORE_BADGE_CSS = (
    "[data-appstore-badge]{display:inline-block;line-height:0;border-radius:11px}\n"
    "[data-appstore-badge] img{display:block;height:48px;width:auto}\n"
    "@media (max-width:640px){[data-appstore-badge] img{height:44px}}\n")
old = "#ch-rail{overscroll-behavior-x:contain}\n"
assert html.count(old) == 1, "rail style rule not found (badge CSS anchor)"
html = html.replace(old, old + APP_STORE_BADGE_CSS)

# Google's official "Get it on Google Play" badge, English, beside Apple's in
# the hero (2026-12-26, the day Huntz went live on Google Play). Like Apple's
# it is Google's artwork used unaltered as a referenced file: never inlined,
# recoloured, filtered, faded, cropped, animated or given a hover state.
#
# Source: Google's badge generator, https://play.google.com/intl/en_us/badges/,
# now forwards to the Partner Marketing Hub page
# https://partnermarketinghub.withgoogle.com/brands/google-play/google-play/lockups-icons-badges/
# whose downloadable asset pack sits behind a form. The generator's own embed
# snippet serves
#   https://play.google.com/intl/en_us/badges/static/images/badges/en_badge_web_generic.png
# which is exactly this file, fetched 2026-12-26 (SHA-256 pinned below, so the
# build stops if it is ever edited). It is a 646 x 250 px PNG, 8-bit palette
# (colour type 3) with a tRNS chunk (chunks IHDR, PLTE, tRNS, IDAT, IEND). The
# badge artwork itself is 564 x 168 px starting at (41, 41): the file carries a
# 41px transparent margin on every side, which is Google's own clear space of a
# quarter of the badge height baked in (41 / 168 = 0.244).
#
# What Google's rules (the Badges section of that page) ask for, and where met:
#   - "The badge height must be a minimum of 28px" (digital): the visible badge
#     is 72 * 168 / 250 = 48.4px high on desktop and 66 * 168 / 250 = 44.4px at
#     640px and below, far above 28;
#   - "When placing the Google Play badge with other application store badges,
#     make sure the Google Play badge is the same size or larger than the
#     other badges": 48.4px against Apple's 48px, 44.4px against Apple's 44px;
#   - clear space of one quarter of the badge height: at 72px the image's own
#     transparent margin is 72 * 41 / 250 = 11.8px (10.8px at 66px). Side by
#     side the visible gap between the two badges is the 14px column gap plus
#     Google's 11.8px margin minus the 12px negative left margin below =
#     13.8px (Apple wants 12px, a quarter of 48; Google 12.1px); on phones
#     14 + 10.8 - 11 = 13.8px against the 11px needed. Stacked, the 4px row
#     gap plus Google's own top margin gives 15.8px;
#   - "Don't change the badge color", "Don't remove or rearrange badge
#     elements, or otherwise adjust the badge in any way", "Don't alter the
#     scale of the wordmark or icon": the image is only ever scaled
#     proportionally (height set, width auto), nothing recolours it.
# The negative left margin cancels the file's own transparent margin so that
# when the row wraps on a narrow phone Google's visible left edge lines up with
# Apple's. outline-offset pulls the site's focus ring (a:focus-visible, 2px
# outline, offset 3px) in to roughly the visible badge instead of the
# transparent margin around it.
#
# Section 4 serves the file from assets/ under a content-hashed name, like the
# Apple badge, so the one-year immutable cache is safe.
PLAY_BADGE_SRC = SRC / "google-play-badge-en.png"
PLAY_BADGE_SHA256 = "f72611e2df8e88204009fd896d05d5e8e83c77009c63943bbffa169559934849"
PLAY_BADGE_BYTES = PLAY_BADGE_SRC.read_bytes()
assert hashlib.sha256(PLAY_BADGE_BYTES).hexdigest() == PLAY_BADGE_SHA256, (
    "build/source/google-play-badge-en.png is not the badge Google supplied (SHA-256 pin)")
PLAY_BADGE_HREF = f"/assets/google-play-badge.{PLAY_BADGE_SHA256[:8]}.png"
PLAY_BADGE_ALT = "Get it on Google Play"
# 186 x 72 is the file's 646:250 shape at the desktop height; the CSS sets the
# displayed height and lets the width follow.
PLAY_BADGE_LINK = (
    '<a href="{{ playStoreUrl }}" data-playstore-badge="" '
    f'aria-label="{PLAY_BADGE_ALT}">'
    f'<img src="{PLAY_BADGE_HREF}" alt="{PLAY_BADGE_ALT}" width="186" height="72"></a>')
PLAY_BADGE_CSS = (
    "[data-playstore-badge]{display:inline-block;line-height:0;margin-left:-12px;outline-offset:-9px}\n"
    "[data-playstore-badge] img{display:block;height:72px;width:auto}\n"
    "@media (max-width:640px){[data-playstore-badge]{margin-left:-11px}"
    "[data-playstore-badge] img{height:66px}}\n")
html = html.replace(old, old + PLAY_BADGE_CSS)

# Both badge licences ask for a trademark credit (Apple's marketing guidelines
# for the App Store badge, Google's for the Google Play badge), so the home
# footer's bottom row carries them as a second small-print line under the
# (c) line (2026-12-26): same 11px muted type, full width of the row.
STORE_CREDIT = ("Apple, the Apple logo and App Store are trademarks of Apple Inc. "
                "Google Play and the Google Play logo are trademarks of Google LLC.")
old = "Not a bank, not a bookmaker</span>\n"
assert html.count(old) == 1, "footer (c) row not found (badge credit anchor)"
html = html.replace(old, old +
    "      <span data-store-credit=\"\" style=\"flex:1 1 100%;font:500 11px 'Figtree',Arial,Helvetica,sans-serif;"
    "letter-spacing:.06em;color:#6E6759\">" + STORE_CREDIT + "</span>\n")

# Below 641px the bar is logo + menu button: the three section anchors were
# already hidden by (I-4b), and the CTA moves into the sheet. The second
# selector is the App Store switch above: CSS can't read the JS field, so it
# matches the literal URL directly. The third selector is for Android: the
# routine in NAV_JS rewrites the marked nav button's href to Google Play, which
# would otherwise stop the literal-URL selector from matching and bring the
# pill back beside the menu button.
HOME_NAV_CSS = ('@media (max-width:640px){#hz-nav a[href="#waitlist"],'
                 f'#hz-nav a[href="{APP_STORE_URL_LITERAL}"],'
                 '#hz-nav a[data-store-link]'
                 '{display:none !important}}\n')

# (S-2b) Launch day, 2026-10-09: the iOS app is on the App Store, so the
# "What happens next" card stops calling it COMING SOON. Extended the same day
# by the founder-approved launch copy mix (2h below): the card is retitled
# "What's live", creator-hosted and private Hunts are LIVE in the shipped app
# (the same accent pill). Android followed on 2026-12-26: its row now reads
# ON GOOGLE PLAY, beside the iOS row. Only when the store switch is on; before launch the
# design's own card stands, title and pre-launch rows included.
ROW_STYLE = ('style="display:flex;justify-content:space-between;align-items:baseline;gap:12px;'
             'padding:11px 0;border-bottom:1px solid rgba(22,19,14,.1)"')
# The design rules under every row but the last; whichever row is last keeps that.
ROW_LAST_STYLE = ('style="display:flex;justify-content:space-between;align-items:baseline;gap:12px;'
                  'padding:11px 0"')
ROW_LABEL = "style=\"font:600 15px 'Playfair Display','Times New Roman',serif;letter-spacing:-.01em\""
ROW_PILL = ("style=\"font:700 8.5px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.13em;"
            "color:#C24E1F;white-space:nowrap\"")

def live_row(label: str, pill: str, *, last: bool = False) -> str:
    return (f'<div {ROW_LAST_STYLE if last else ROW_STYLE}><span {ROW_LABEL}>{label}</span>'
            f'<span {ROW_PILL}>{pill}</span></div>')

old = (f'<div {ROW_STYLE}><span {ROW_LABEL}>iOS &amp; Android app</span>'
       f'<span {ROW_PILL}>COMING SOON</span></div>')
assert old in html, "what-happens-next iOS row not found"
old_creator = live_row("Creator-hosted hunts", "COMING SOON")
old_private = live_row("Private hunts with friends", "COMING SOON", last=True)
old_title = ">WHAT HAPPENS NEXT</div>"
for frag in (old_creator, old_private, old_title):
    assert html.count(frag) == 1, "what-happens-next row/title not found: " + frag[-64:]
if APP_STORE_URL:
    html = html.replace(old, live_row("iOS app", "ON THE APP STORE") + "\n          "
                        + live_row("Android app", "ON GOOGLE PLAY"))
    html = html.replace(old_creator, live_row("Creator-hosted hunts", "LIVE"))
    html = html.replace(old_private, live_row("Private hunts with friends", "LIVE", last=True))
    html = html.replace(old_title, ">WHAT'S LIVE</div>")

# (AS-1) Nav CTA: the default anchor is left completely untouched in its own
# branch; a second branch swaps in the App Store link with identical font,
# colour and size, plus a pill radius, the Apple mark, and a small icon-text
# gap.
old = ('<a href="#waitlist" style="font: 700 11px \'Figtree\',Arial,Helvetica,sans-serif; letter-spacing: .12em; '
       'color: #F3EFE7; background: #C24E1F; padding: 11px 18px; text-decoration: none; '
       'font-family:\'Figtree\',Arial,Helvetica,sans-serif" style-hover="background:#16130E;color:#F3EFE7" '
       'style-active="transform:translateY(1px)">JOIN THE WAITLIST</a>')
assert html.count(old) == 1, "home nav CTA not found"
nav_appstore = (old
    .replace('href="#waitlist"', 'href="{{ appStoreUrl }}" data-store-link=""')
    .replace('style="font: 700 11px',
             'style="display:inline-flex;align-items:center;gap:10px;border-radius:999px;font: 700 11px')
    .replace('>JOIN THE WAITLIST<', '>' + apple_mark(15) + '<span>{{ appStoreLabel }}</span><'))
html = html.replace(old,
    '<sc-if value="{{ !appStoreMode }}" hint-placeholder-val="{{ true }}">' + old + '</sc-if>'
    '<sc-if value="{{ appStoreMode }}" hint-placeholder-val="{{ false }}">' + nav_appstore + '</sc-if>')

# (AS-2) Hero CTA: default form/confirmation/"no spam" note is left untouched
# in its own branch; a second branch renders Apple's badge, linked to the App
# Store, in their place. #waitlist itself only exists in the default branch:
# the id moves to the relocated form below once appStoreMode is on, so it is
# never duplicated in the live DOM.
old = ('<div id="waitlist" style="animation:hzRise .7s ease .74s both;scroll-margin-top:110px">\n        <sc-if value="{{ heroIdle }}" hint-placeholder-val="{{ true }}">\n          <form onSubmit="{{ submitHero }}" style="display:flex;flex-wrap:wrap;gap:10px;max-width:520px">\n            <input type="email" required="" aria-label="Email address" placeholder="you@email.com" style="flex: 1 1 220px; padding: 15px 16px; border: 1.5px solid #16130E; background: transparent; font: 500 14px \'Figtree\',Arial,Helvetica,sans-serif; color: #16130E; outline: none; border-radius: 0; font-family:\'Figtree\',Arial,Helvetica,sans-serif; transition: border-color .25s ease" style-focus="border-color:#C24E1F">\n            <button type="submit" disabled="{{ busy1 }}" style="padding: 15px 24px; background: #C24E1F; border: 1.5px solid #C24E1F; color: #F3EFE7; font: 700 12px \'Figtree\',Arial,Helvetica,sans-serif; letter-spacing: .12em; cursor: pointer; border-radius: 0; font-family:\'Figtree\',Arial,Helvetica,sans-serif; transition: background .25s ease, border-color .25s ease, transform .12s ease" style-hover="background:#16130E;border-color:#16130E" style-active="transform:translateY(2px)">{{ heroBtn }}</button>\n            <sc-if value="{{ err1 }}"><div style="flex:1 1 100%;font:600 11.5px \'Figtree\',Arial,Helvetica,sans-serif;letter-spacing:.04em;color:#C24E1F">{{ err1 }}</div></sc-if>\n          </form>\n        </sc-if>\n        <sc-if value="{{ sub1 }}" hint-placeholder-val="{{ false }}">\n          <div style="display:inline-block;border:2px solid #C24E1F;color:#C24E1F;padding:15px 22px;font:700 12px \'Figtree\',Arial,Helvetica,sans-serif;letter-spacing:.1em;animation:hzStamp .55s cubic-bezier(.2,1.6,.4,1) both">YOU\'RE IN. WE\'LL EMAIL YOU WHEN WE LAUNCH.</div>\n        </sc-if>\n      </div>\n      <div style="margin-top: 20px; font: 500 11px \'Figtree\',Arial,Helvetica,sans-serif; letter-spacing: .1em; color: #6E6759; animation: hzRise .7s ease .84s both; font-family:\'Figtree\',Arial,Helvetica,sans-serif">NO SPAM. ONE EMAIL WHEN WE LAUNCH.</div>')
assert html.count(old) == 1, "hero waitlist block not found"
# The block's own entrance (one rise, like every other hero element) is the
# page's, not the badges': the badges have no motion of their own.
#
# Two badges sit in one flex row, Apple's first and Google's beside it
# (2026-12-26): wrapping on a narrow phone puts Google's under Apple's, with
# the clear-space arithmetic in the Google block above. Under the row there
# used to be a small "Not on iPhone? Get notified for Android" text link; it
# went when Huntz reached Google Play. The closing section (AS-3) carries the
# labelled store pills.
hero_appstore = (
    '<div data-store-badges="" style="display:flex;flex-wrap:wrap;align-items:center;gap:4px 14px;animation:hzRise .7s ease .74s both">\n'
    '        ' + APP_STORE_BADGE_LINK + '\n'
    '        ' + PLAY_BADGE_LINK + '\n'
    '      </div>'
)
html = html.replace(old,
    '<sc-if value="{{ !appStoreMode }}" hint-placeholder-val="{{ true }}">' + old + '</sc-if>\n'
    '      <sc-if value="{{ appStoreMode }}" hint-placeholder-val="{{ false }}">' + hero_appstore + '</sc-if>')

# (AS-3) Closing CTA: id="fin-form" stays put in both branches, since the
# scroll-reveal animation (componentDidMount's finBits) targets it by id
# regardless of mode. Only the content inside it swaps; live, it is Apple's
# badge, like the hero's.
fin_open = '<div id="fin-form" style="opacity:0;transform:translateY(20px)">'
fin_close = '</div>'
old = (fin_open + '\n          <sc-if value="{{ interest }}"><div style="display:inline-flex;align-items:center;gap:9px;margin-bottom:14px;padding:6px 8px 6px 12px;border:1px solid rgba(194,78,31,.45);border-radius:20px;font:700 9.5px \'Figtree\',Arial,Helvetica,sans-serif;letter-spacing:.14em;color:#C24E1F;text-transform:uppercase">Joining for: {{ interest }}<button type="button" onClick="{{ clearInterest }}" aria-label="Remove this interest" style="width:18px;height:18px;display:flex;align-items:center;justify-content:center;border:0;border-radius:50%;background:rgba(194,78,31,.12);color:#C24E1F;font:400 11px \'Figtree\',Arial,Helvetica,sans-serif;cursor:pointer;padding:0" style-hover="background:#C24E1F;color:#F3EFE7">&#10005;</button></div></sc-if>\n          <sc-if value="{{ finalIdle }}" hint-placeholder-val="{{ true }}">\n            <form onSubmit="{{ submitFinal }}" style="display:flex;flex-wrap:wrap;gap:10px;max-width:520px">\n              <input type="email" required="" aria-label="Email address" placeholder="you@email.com" style="flex:1 1 220px;padding:17px 18px;border:1px solid rgba(22,19,14,.28);border-radius:14px;background:rgba(255,255,255,.6);font:500 15px \'Figtree\',Arial,Helvetica,sans-serif;color:#16130E;outline:none" style-focus="border-color:#C24E1F">\n              <button type="submit" disabled="{{ busy2 }}" style="padding:17px 28px;background:#C24E1F;border:1px solid #C24E1F;border-radius:14px;color:#F3EFE7;font:700 12.5px \'Figtree\',Arial,Helvetica,sans-serif;letter-spacing:.12em;cursor:pointer;box-shadow:0 18px 30px -22px rgba(194,78,31,.9);transition:background .3s ease,border-color .3s ease,transform .15s ease" style-hover="background:#16130E;border-color:#16130E" style-active="transform:translateY(2px)">{{ finalBtn }}</button>\n              <sc-if value="{{ err2 }}"><div style="flex:1 1 100%;font:600 11.5px \'Figtree\',Arial,Helvetica,sans-serif;letter-spacing:.04em;color:#C24E1F">{{ err2 }}</div></sc-if>\n            </form>\n          </sc-if>\n          <sc-if value="{{ sub2 }}" hint-placeholder-val="{{ false }}">\n            <div style="display:inline-block;border:2px solid #C24E1F;border-radius:14px;color:#C24E1F;padding:17px 24px;font:700 clamp(13px,1.4vw,17px) \'Figtree\',Arial,Helvetica,sans-serif;letter-spacing:.04em;animation:hzStamp .55s cubic-bezier(.2,1.6,.4,1) both">YOU\'RE IN.</div>\n          </sc-if>\n          <div style="margin-top:16px;font:500 10.5px \'Figtree\',Arial,Helvetica,sans-serif;letter-spacing:.12em;color:#6E6759">NO SPAM · ONE EMAIL WHEN WE LAUNCH</div>\n        </div>')
assert html.count(old) == 1, "closing CTA fin-form block not found"
assert old.startswith(fin_open) and old.endswith(fin_close)
fin_inner_default = old[len(fin_open):-len(fin_close)]
STORE_PILL = (
    "display:inline-flex;align-items:center;justify-content:center;gap:10px;flex:1 1 180px;max-width:220px;"
    "border-radius:999px;font:700 12px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.12em;"
    "color:#F3EFE7;background:#C24E1F;padding:14px 22px;text-decoration:none;"
    "font-family:'Figtree',Arial,Helvetica,sans-serif")
STORE_PILL_STATES = 'style-hover="background:#16130E;color:#F3EFE7" style-active="transform:translateY(1px)"'
# The closing section (Huntz is on Google Play, 2026-12-26): one short line, then
# the two store buttons, the nav pill's own primitive at the content pages'
# closing size (Apple mark, Figtree 700, clay pill, ink on hover). They sit side
# by side and wrap to a stack when the column is narrower than both. The App
# Store button is labelled "App Store", so it is not a data-store-link: the
# Android routine only rewrites the "Download app" buttons.
fin_appstore = (
    f'\n          <p style="margin:0 0 18px;font:500 clamp(15px,1.4vw,18px)/1.5 {SANS};color:{MUTED}">'
    'Huntz is on iPhone and Android.</p>\n'
    '          <div data-store-buttons="" style="display:flex;flex-wrap:wrap;gap:12px">\n'
    f'            <a href="{{{{ appStoreUrl }}}}" style="{STORE_PILL}" {STORE_PILL_STATES}>{apple_mark(18)}<span>App Store</span></a>\n'
    f'            <a href="{{{{ playStoreUrl }}}}" style="{STORE_PILL}" {STORE_PILL_STATES}>{play_mark(18)}<span>Google Play</span></a>\n'
    '          </div>\n        ')
html = html.replace(old,
    fin_open
    + '<sc-if value="{{ !appStoreMode }}" hint-placeholder-val="{{ true }}">' + fin_inner_default + '</sc-if>'
    + '<sc-if value="{{ appStoreMode }}" hint-placeholder-val="{{ false }}">' + fin_appstore + '</sc-if>'
    + fin_close)
assert html.count('id="waitlist"') == 1, "expected only the hero's default (switched-off) form to carry #waitlist"
assert '<section id="waitlist"' not in html and "Android Waitlist" not in html
assert html.count('</section>\n\n<footer data-screen-label="Footer"') == 1, "footer anchor not found"

# (AS-5) Component class: the launch-switch constant itself, alongside
# WAITLIST_ENDPOINT/WAITLIST_HONEYPOT so all three "flip this to go live"
# knobs live in one place. Its default is generated straight from the
# module-level APP_STORE_URL above, so that one Python constant is the real
# switch and this field is just its compiled-in copy, not a second place to
# edit.
old = "WAITLIST_HONEYPOT = 'b_b7144d02c740628b3280ff55f_3ee28a30af';\n  emailOk(v)"
assert html.count(old) == 1, "honeypot field not found"
html = html.replace(old,
    "WAITLIST_HONEYPOT = 'b_b7144d02c740628b3280ff55f_3ee28a30af';\n"
    "  // App Store launch switch, generated from APP_STORE_URL in\n"
    "  // build/assemble.py. Empty = default site (waitlist everywhere, as\n"
    "  // today); set to flip the nav, hero, closing CTA and mobile drawer to\n"
    "  // App Store links; the closing section also carries the Google Play\n"
    "  // button (PLAY_STORE_URL, below). Kept in sync with HOME_NAV_CSS's mobile\n"
    "  // nav-hide rule (build/assemble.py), which cannot read this constant\n"
    "  // at runtime.\n"
    f"  APP_STORE_URL = '{APP_STORE_URL}';\n"
    f"  PLAY_STORE_URL = '{PLAY_STORE_URL}';\n"
    "  emailOk(v)")

# (AS-6) Component class: pick0..pick4/pickkey0..pickkey4 become launch-switch
# aware in place (same keys, no duplicate object-literal entries) so the five
# plates lose their handlers, and, via plateRole/plateTabIndex/pickAria<i>
# below, their button semantics, the instant the switch is on.
old = "pick0: this._picks[0], pick1: this._picks[1], pick2: this._picks[2], pick3: this._picks[3], pick4: this._picks[4],\n      pickkey0: this._pickKeys[0], pickkey1: this._pickKeys[1], pickkey2: this._pickKeys[2], pickkey3: this._pickKeys[3], pickkey4: this._pickKeys[4],"
assert html.count(old) == 1, "pick0..pickkey4 fields not found"
html = html.replace(old,
    "pick0: appStoreMode ? undefined : this._picks[0], pick1: appStoreMode ? undefined : this._picks[1], "
    "pick2: appStoreMode ? undefined : this._picks[2], pick3: appStoreMode ? undefined : this._picks[3], "
    "pick4: appStoreMode ? undefined : this._picks[4],\n"
    "      pickkey0: appStoreMode ? undefined : this._pickKeys[0], pickkey1: appStoreMode ? undefined : this._pickKeys[1], "
    "pickkey2: appStoreMode ? undefined : this._pickKeys[2], pickkey3: appStoreMode ? undefined : this._pickKeys[3], "
    "pickkey4: appStoreMode ? undefined : this._pickKeys[4],")

# (AS-7) Component class: appStoreMode is computed once per render, right
# before the values it gates are assembled.
old = "    }\n    return {"
assert html.count(old) == 1, "renderVals return statement not found"
html = html.replace(old, "    }\n    const appStoreMode = !!this.APP_STORE_URL;\n    return {")

# (AS-8) Component class: the remaining launch-switch values: the two link
# labels, the plates' now-conditional role/tabIndex/aria-label, and the
# relocated form's own button text.
old = "heroBtn: this.state.busy1 ? 'JOINING…' : 'JOIN THE WAITLIST',\n      finalBtn: this.state.busy2 ? 'JOINING…' : 'JOIN THE WAITLIST'"
assert html.count(old) == 1, "renderVals heroBtn/finalBtn tail not found"
html = html.replace(old, old + """,
      appStoreMode: appStoreMode, appStoreUrl: this.APP_STORE_URL, playStoreUrl: this.PLAY_STORE_URL,
      appStoreLabel: 'Download app',
      plateRole: appStoreMode ? undefined : 'button', plateTabIndex: appStoreMode ? undefined : '0',
      pickAria0: appStoreMode ? undefined : 'Join the waitlist: interested in Apply to jobs',
      pickAria1: appStoreMode ? undefined : 'Join the waitlist: interested in Post content',
      pickAria2: appStoreMode ? undefined : 'Join the waitlist: interested in Read books',
      pickAria3: appStoreMode ? undefined : 'Join the waitlist: interested in Stay fit',
      pickAria4: appStoreMode ? undefined : 'Join the waitlist: interested in Live stream'""")

# ---- 2g. Content-page + blog App Store launch switch (2026-09-25, founder
# follow-up) ----
# 2f only covered index.html. how-it-works, faq, about, contact,
# accountability-challenges, the blog hub and both articles each carry their
# own copy of the same desktop nav pill and closing CTA block, byte-identical
# across build/content-page.html, build/article-page.html and
# build/blog-index.html (some also carry a waitlist sentence inside the
# page's own copy, handled per page in section 6 below, near the
# build/pages/*.json loop). None of this is reactive like index.html's
# Component: these are plain static pages, so the switch applies once, at
# Python build time, from the same APP_STORE_URL constant, the same way
# drawer()'s own app_store branch (2e above) already does.
NAV_PILL_OLD = ('<a data-hz-desknav href="/#waitlist" style="font:700 11px \'Figtree\',Arial,Helvetica,sans-serif;'
                 'letter-spacing:.12em;color:#F3EFE7;background:#C24E1F;padding:11px 18px;text-decoration:none;'
                 'white-space:nowrap">JOIN THE WAITLIST</a>')
NAV_PILL_LIVE = (f'<a data-hz-desknav href="{APP_STORE_URL}" data-store-link="" style="display:inline-flex;align-items:center;'
                  'gap:10px;border-radius:999px;font:700 11px \'Figtree\',Arial,Helvetica,sans-serif;'
                  'letter-spacing:.12em;color:#F3EFE7;background:#C24E1F;padding:11px 18px;text-decoration:none;'
                  f'white-space:nowrap">{apple_mark(15)}<span>Download app</span></a>')

# The heading's own margin-bottom grows in the live variant since the
# supporting waitlist paragraph is dropped entirely (matching index.html's
# own hero/closing CTA, which drop their "NO SPAM" note once live) rather
# than rewritten: once the app is out, there is nothing left to explain.
CLOSING_BLOCK_OLD = (
    '<div style="font:600 clamp(20px,2.4vw,27px)/1.25 \'Playfair Display\',\'Times New Roman\',serif;'
    'letter-spacing:-.012em;color:#16130E;margin-bottom:8px">Ready when you are'
    '<span style="color:#C24E1F">.</span></div>\n'
    '    <p style="margin:0 0 16px;font:400 15px/1.65 \'Figtree\',Arial,Helvetica,sans-serif;'
    'color:#4A453C">Join the waitlist and we\'ll email you when the first Hunts open.</p>\n'
    '    <a href="/#waitlist" style="display:inline-block;font:700 12px \'Figtree\',Arial,'
    'Helvetica,sans-serif;letter-spacing:.12em;color:#F3EFE7;background:#C24E1F;padding:14px 22px;'
    'text-decoration:none">JOIN THE WAITLIST &#8594;</a>'
)
CLOSING_BLOCK_LIVE = (
    # Founder review 2026-09-25: heading on the left, the store button on the
    # right of the same row (space-between), vertically centred. flex-wrap lets
    # a phone-width card stack the button under the text with no media query,
    # matching the inline-style-only convention of the rest of the shell.
    '<div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;'
    'gap:18px 28px">\n'
    '      <div style="flex:1 1 300px">\n'
    '        <div style="font:600 clamp(20px,2.4vw,27px)/1.25 \'Playfair Display\',\'Times New Roman\',serif;'
    'letter-spacing:-.012em;color:#16130E">Huntz is on iPhone and Android'
    '<span style="color:#C24E1F">.</span></div>\n'
    '      </div>\n'
    f'      <a href="{APP_STORE_URL}" data-store-link="" style="display:inline-flex;align-items:center;gap:10px;flex:0 0 auto;'
    'border-radius:999px;font:700 12px \'Figtree\',Arial,Helvetica,sans-serif;letter-spacing:.12em;'
    f'color:#F3EFE7;background:#C24E1F;padding:14px 22px;text-decoration:none">{apple_mark(18)}'
    '<span>Download app</span></a>\n'
    '    </div>'
)

def apply_content_app_store_switch(tpl: str) -> str:
    """Applies the nav-pill/closing-block half of the launch switch to a page
    shell's raw template text. The two assertions run unconditionally, so an
    upstream template edit is still caught while APP_STORE_URL is empty and
    this function is otherwise a no-op; the replacement itself only happens
    once the switch is actually on."""
    assert tpl.count(NAV_PILL_OLD) == 1, "desktop nav pill not found"
    assert tpl.count(CLOSING_BLOCK_OLD) == 1, "closing CTA block not found"
    if APP_STORE_URL:
        tpl = tpl.replace(NAV_PILL_OLD, NAV_PILL_LIVE).replace(CLOSING_BLOCK_OLD, CLOSING_BLOCK_LIVE)
    return tpl

# ---- 2h. Launch copy mix (2026-10-09, founder-approved) ----
# The hero, a new "Sound familiar?" block, the Upcoming plates and the closing
# section carry the launch copy; the "What's live" card is folded into (S-2b)
# above, which already owned that card. Everything else on the home page is
# left exactly as it was: the marquee strips, the mechanic and its four steps,
# the example card, the FAQ, the Android notify form, the footer. Copy rules
# for this pass, enforced by test/launch-copy.test.js: sentence case, no em or
# en dashes, no exclamation marks, "service fee" never "join fee", no provider
# or platform names, the minimum stake is $25, never "free".

# (LC-1) Hero. The headline keeps the design's word-by-word rise (one span per
# word, the same 80 ms stagger) and its accent treatment on the last word
# (italic, with the full stop in clay). Founder revision, 2026-10-11: the
# headline is "Make quitting cost something." on one sentence, no forced line
# break (the earlier "You don't need motivation. You need consequences." read
# as shouting). The sub keeps its paragraph styling and changes only its sentence;
# founder revisions, later the same day: the sentence is the one below (the
# second revision of it), and HEAD_META's og:description and
# twitter:description both repeat it.
HERO_H1_STYLE = ("style=\"margin:0 0 28px;font:600 clamp(46px,6.8vw,104px)/1.05 'Playfair Display',"
                 "'Times New Roman',serif;letter-spacing:-.012em;text-wrap:balance\"")

def _hero_word(i: int, word: str, *, last: bool = False) -> str:
    style = f"display:inline-block;animation:hzWord .9s cubic-bezier(.18,1.25,.4,1) {0.08 * (i + 1):.2f}s both"
    if last:
        return (f'<span style="{style};font-style:italic">{word.rstrip(".")}'
                '<span style="color:#C24E1F;font-style:normal">.</span></span>')
    return f'<span style="{style}">{word}</span>'

_old_words = ["Put", "your", "money", "where", "your", "goals", "are."]
HERO_H1_OLD = (f"<h1 {HERO_H1_STYLE}>\n        "
               + "\n        ".join(_hero_word(i, w, last=i == 6) for i, w in enumerate(_old_words))
               + "\n      </h1>")
assert html.count(HERO_H1_OLD) == 1, "hero headline not found"
HERO_WORDS = ["Make", "quitting", "cost", "something."]
HERO_H1_NEW = (f"<h1 {HERO_H1_STYLE}>\n        "
               + "\n        ".join(_hero_word(i, w, last=i == len(HERO_WORDS) - 1)
                                   for i, w in enumerate(HERO_WORDS))
               + "\n      </h1>")
html = html.replace(HERO_H1_OLD, HERO_H1_NEW)

HERO_SUB_OLD = ("Stake $50–$500 of your own money on your own goal. Post proof every day. "
                "Finish and you get 100% back, plus a share of the stakes forfeited by everyone who quit.")
HERO_SUB_NEW = ("Pick a goal. Put $25 to $500 on the line. Prove it daily. "
                "Finish and get it all back, plus a cut of what the quitters lost.")
assert html.count(HERO_SUB_OLD) == 1, "hero sub not found"
html = html.replace(HERO_SUB_OLD, HERO_SUB_NEW)

# (LC-2) "Sound familiar?": a block directly after the hero's marquee strip and
# before the mechanic, built from the mechanic's own pieces. Founder revision,
# 2026-10-09: it began as a plain block of four text lines; it now sits on the
# page's card system, like the four mechanic steps.
#   - The section pattern (container width, side padding) and the eyebrow are
#     the mechanic's: "SOUND FAMILIAR?" wears THE MECHANIC's label style, set
#     uppercase by CSS so the source stays in sentence case.
#   - No headline (founder revision, 2026-10-11): the "Sound familiar?" label
#     already sets the block up, and the two-sentence headline under it repeated
#     the point. The label leads straight into the cards.
#   - Under it, three cards in a row, stacked at 960px and below (so on every
#     phone). Each takes its surface, radius, shadow, hover, label chip and big
#     index number from the mechanic's first step card, read out of that card's
#     markup below rather than retyped, so they cannot drift from it; each is
#     one chip and one line, the line in the card title's display serif.
#     They are not data-plate cards: that marker is the mechanic steps' and the
#     Hunts' (counted in (LC-3)).
# The bottom padding is shorter than the top so the block reads as the lead-in
# to "The mechanic" that answers it.
FAMILIAR_CARDS = [
    ("THE GYM", "Third gym membership. Zero workouts."),
    ("THE MONDAY", "You said Monday. That was six Mondays ago."),
    ("THE CAMERA ROLL", "Your camera roll is full of day-one screenshots. There is no day two."),
]
_step = re.search(
    r'<div data-plate="" style="position:relative;margin-right:clamp\(0px,4vw,42px\);([^"]*)" style-hover="([^"]*)">\s*'
    r'<div style="([^"]*)">01</div>\s*'
    r'<div style="([^"]*)">STAKE</div>\s*'
    r'<h3 style="margin:0 0 7px;([^"]*)">Stake what hurts to lose', html)
assert _step, "the mechanic's first step card was not found"
CARD_FACE, CARD_HOVER, CARD_NUMBER, CARD_CHIP, CARD_TITLE = _step.groups()
assert CARD_FACE.startswith("padding:clamp(16px,2vw,22px) clamp(18px,2.2vw,24px);border:1px solid rgba(22,19,14,.12);"
                            "border-radius:16px;background:linear-gradient("), "mechanic card surface drifted"
assert "box-shadow:0 1px 0 rgba(255,255,255,.8) inset,0 20px 34px -30px rgba(22,19,14,.55)" in CARD_FACE
assert CARD_NUMBER.startswith("position:absolute;top:clamp(14px,1.8vw,20px);right:clamp(16px,2vw,22px);"
                              "font:400 clamp(26px,3vw,38px) 'Playfair Display'"), "mechanic index number drifted"
assert CARD_CHIP.startswith("display:inline-block;padding:5px 11px;border-radius:20px;border:1px solid currentColor;"), \
    "mechanic label chip drifted"
assert CARD_TITLE.startswith("padding-right:46px;font:600 clamp(20px,2vw,26px)/1.2 "), "mechanic card title drifted"
_eyebrow = re.search(r'<div style="([^"]*)">THE MECHANIC</div>', html)
assert _eyebrow, "THE MECHANIC eyebrow was not found"

CARD_LINE_STYLE = "margin:0;" + CARD_TITLE + ";text-wrap:balance"
familiar_cards = "\n      ".join(
    f'<div data-familiar-card="" style="position:relative;{CARD_FACE}" style-hover="{CARD_HOVER}">\n'
    f'        <div style="{CARD_NUMBER}">{i + 1:02d}</div>\n'
    f'        <div style="{CARD_CHIP}">{chip}</div>\n'
    f'        <p style="{CARD_LINE_STYLE}">{line}</p>\n'
    '      </div>'
    for i, (chip, line) in enumerate(FAMILIAR_CARDS))
FAMILIAR_SECTION = f"""<section id="familiar" data-screen-label="Sound familiar" style="position:relative;padding:clamp(64px,9vh,104px) clamp(20px,5vw,64px) clamp(8px,2vh,24px)">
  <div style="max-width:1220px;margin:0 auto">
    <div style="{_eyebrow.group(1)};text-transform:uppercase">Sound familiar?</div>
    <div data-familiar-cards="" style="margin-top:clamp(18px,3vh,30px)">
      {familiar_cards}
    </div>
  </div>
</section>

"""
old = '<section id="mechanic" data-screen-label="Mechanic"'
assert html.count(old) == 1, "mechanic section not found"
assert html.count('data-screen-label="Ticker"') == 1
assert html.index('data-screen-label="Ticker"') < html.index(old)
html = html.replace(old, FAMILIAR_SECTION + old)
# Three across, then one column from 960px down: with the section's side
# padding that keeps every card wide enough for its longest line.
FAMILIAR_CSS = ("[data-familiar-cards]{display:grid;grid-template-columns:repeat(3,1fr);gap:clamp(12px,1.6vw,20px)}\n"
                "@media (max-width:960px){[data-familiar-cards]{grid-template-columns:1fr}}\n")
old = "#ch-rail{overscroll-behavior-x:contain}\n"
assert html.count(old) == 1, "rail style rule not found (familiar CSS anchor)"
html = html.replace(old, old + FAMILIAR_CSS)

# (LC-3) Upcoming: these are the outage fallback cards, fetched from
# https://api.huntz.ai/v1/hunts?limit=50 on 2026-10-09. api/home.js replaces
# the marked rail at request time using the public Discover list. Both paths
# use this same card template and apex Universal Links.
LIVE_HUNTS = [
    {"id": "07bfc657-8dba-4a48-9842-63ea34d0f5e3", "title": "45-Minute Exercise Streak",
     "windows": 14, "unit": "day", "start_at": "2026-10-12T07:00:00.000Z", "tz": "America/Los_Angeles"},
    {"id": "70b48ded-9210-4aff-ab43-8a6a5fc0b9a9", "title": "Post daily on your platform",
     "windows": 30, "unit": "day", "start_at": "2026-10-12T07:00:00.000Z", "tz": "America/Los_Angeles"},
    {"id": "a2c3422e-209d-460c-8c60-1ee57fd8d548", "title": "Read 20 Minutes a Day",
     "windows": 30, "unit": "day", "start_at": "2026-10-12T07:00:00.000Z", "tz": "America/Los_Angeles"},
]
assert 1 <= len(LIVE_HUNTS) <= 5
HUNT_LINK = "https://huntz.ai/hunt/{id}"
# The API carries stakeRange.minMinor as a minor-unit string ("2500"); every
# listed Hunt opens at the platform minimum, so the plates say so directly.
HUNT_STAKE = "FROM $25"
HUNT_CADENCE = {"day": "1 CHECK-IN A DAY", "week": "1 CHECK-IN A WEEK"}
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]

def hunt_starts(h: dict) -> str:
    """'OCT 12': the Hunt's first day in its own time zone, not the viewer's."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    d = datetime.fromisoformat(h["start_at"].replace("Z", "+00:00")).astimezone(ZoneInfo(h["tz"]))
    return f"{MONTHS[d.month - 1]} {d.day}"

def hunt_length(h: dict) -> str:
    n, unit = h["windows"], h["unit"].upper()
    return f"{n} {unit}{'S' if n != 1 else ''}"

rail_start = html.index('<div id="ch-rail"')
rail_end = html.index('<section id="why"', rail_start)
old_rail = html[rail_start:rail_end]
RAIL_CLOSE = "\n    </div>\n  </div>\n</section>\n\n"
assert old_rail.endswith(RAIL_CLOSE), "Upcoming rail does not close as expected"
rail_open = old_rail[:old_rail.index(">") + 1]
plates_old = old_rail[len(rail_open):-len(RAIL_CLOSE)]
assert plates_old.count('<div data-plate=""') == 5, "expected the five placeholder plates"

# The design's plate, lifted from the first plate as (I-2) left it: its own
# card style and hover, the header row, the title, the two row styles and
# the CTA row. Each is asserted against the old rail so the new plates cannot
# drift from the design's card.
m = re.search(r'<div data-plate="" onClick="\{\{ pick0 \}\}"[^>]*? style="cursor:pointer;([^"]*)" style-hover="([^"]*)">', plates_old)
assert m, "first plate's style not found"
PLATE_STYLE, PLATE_HOVER = m.group(1), m.group(2)
assert PLATE_STYLE.startswith("scroll-snap-align:start;") and "position:" not in PLATE_STYLE
PLATE_HEAD = ('<div style="display:flex;justify-content:space-between;align-items:baseline;gap:10px;margin-bottom:clamp(26px,4vh,44px)">\n'
              "              <span style=\"font:700 9px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.16em;color:currentColor;opacity:.88\">HUNT {nn}</span>\n"
              "              <span style=\"font:400 clamp(24px,2.4vw,34px) 'Playfair Display','Times New Roman',serif;letter-spacing:-.01em;color:currentColor;opacity:.17;line-height:1\">{nn}</span>\n"
              "            </div>\n"
              "            <div style=\"font:600 clamp(22px,2.2vw,30px)/1.15 'Playfair Display','Times New Roman',serif;letter-spacing:-.012em;color:currentColor\">{title}</div>")
ROW_RULED = ("<div style=\"display:flex;justify-content:space-between;gap:10px;padding-bottom:9px;border-bottom:1px solid currentColor;"
             "font:500 10.5px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.1em;color:currentColor\">"
             '<span style="opacity:.85">{k}</span><span style="font-weight:700">{v}</span></div>')
ROW_PLAIN = ("<div style=\"display:flex;justify-content:space-between;gap:10px;"
             "font:500 10.5px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.1em;color:currentColor\">"
             '<span style="opacity:.85">{k}</span><span style="font-weight:700">{v}</span></div>')
CTA_STYLE = ("display:flex;align-items:center;justify-content:space-between;gap:10px;margin-top:4px;padding-top:12px;"
             "border-top:1px solid currentColor;font:700 9.5px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:.15em;color:currentColor")
CTA_OLD = f'<div style="{CTA_STYLE}"><span>I WANT THIS HUNT</span><span aria-hidden="true">&#8594;</span></div>'
assert PLATE_HEAD.format(nn="01", title="Apply to jobs") in plates_old, "plate header/title markup drifted"
assert ROW_RULED.format(k="CADENCE", v="5 JOBS / DAY") in plates_old, "ruled row markup drifted"
assert ROW_PLAIN.format(k="STAKE", v="FROM $50") in plates_old, "plain row markup drifted"
assert plates_old.count(CTA_OLD) == 5, "I WANT THIS HUNT rows not found"

def _esc(s: str) -> str:
    """Text and double-quoted attribute escaping for the Hunt titles, which are
    creator-written and arrive from the API, not from this file."""
    import html as _h
    return _h.escape(s, quote=True)

def render_plate(nn, title, url, cadence, length, stake, starts) -> str:
    link = (f'<a data-hunt-link="" href="{url}" aria-label="I want this hunt: {title}" '
            f'style="{CTA_STYLE};text-decoration:none"><span>I WANT THIS HUNT</span><span aria-hidden="true">&#8594;</span></a>')
    return (f'        <div data-plate="" style="position:relative;{PLATE_STYLE}" style-hover="{PLATE_HOVER}">\n'
            f'          <div>\n'
            f'            {PLATE_HEAD.format(nn=nn, title=title)}\n'
            f'          </div>\n'
            f'          <div style="display:flex;flex-direction:column;gap:9px">\n'
            f'            {ROW_RULED.format(k="CADENCE", v=cadence)}\n'
            f'            {ROW_RULED.format(k="LENGTH", v=length)}\n'
            f'            {ROW_RULED.format(k="STAKE", v=stake)}\n'
            f'            {ROW_PLAIN.format(k="STARTS", v=starts)}\n'
            f'            {link}\n'
            f'          </div>\n'
            f'        </div>')

def hunt_plate(i: int, h: dict) -> str:
    return render_plate(f"{i + 1:02d}", _esc(h["title"]), HUNT_LINK.format(id=h["id"]),
                        HUNT_CADENCE[h["unit"]], hunt_length(h), HUNT_STAKE, hunt_starts(h))

# Generated from the exact same design as the static fallback.
card_template = render_plate("%%NUMBER%%", "%%TITLE%%", "%%URL%%", "%%CADENCE%%",
                             "%%LENGTH%%", "%%STAKE%%", "%%STARTS%%")
(ROOT / "api" / "_lib").mkdir(parents=True, exist_ok=True)

plates_new = "\n".join(hunt_plate(i, h) for i, h in enumerate(LIVE_HUNTS))
html = html[:rail_start] + rail_open + "\n<!-- HUNT_RAIL_START -->\n" + plates_new + "\n<!-- HUNT_RAIL_END -->" + RAIL_CLOSE + html[rail_end:]
assert html.count('<div data-plate=""') == 5 + len(LIVE_HUNTS), "plate count off (4 mechanic steps + the closing card + the Hunts)"
assert "FROM $50" not in html

# One tap anywhere on the card follows its link.
old = "#ch-rail{overscroll-behavior-x:contain}\n"
assert html.count(old) == 1, "rail style rule not found"
html = html.replace(old, old + "[data-plate] a[data-hunt-link]::after{content:'';position:absolute;inset:0}\n")

# The plates stopped being waitlist "interest" pickers, so the handlers, the
# button semantics and the placeholder names that existed only for that are
# retired here: (I-2), (I-5b), (AS-6) and (AS-8) above still assert the design
# and build them, this is where they come back out. The interest chip, its
# clear button and the INTEREST merge field stay as inert plumbing: nothing
# sets the interest any more, and the field goes out empty.
PICK_METHOD = """
  pickHunt(name) {
    this.setState({ interest: name });
    this.playFinale(true);
    const cta = document.getElementById('cta');
    if (cta) cta.scrollIntoView({ block: 'start' });
    setTimeout(() => { const i = document.querySelector('#fin-form input'); if (i) i.focus({ preventScroll: true }); }, 80);
  }"""
PICKS_BLOCK = """
    if (!this._picks) {
      const names = ['Apply to jobs', 'Post content', 'Read books', 'Stay fit', 'Live stream'];
      this._picks = names.map(n => () => this.pickHunt(n));
      this._pickKeys = names.map(n => (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); this.pickHunt(n); } });
    }"""
PICK_VALS = ("\n      pick0: appStoreMode ? undefined : this._picks[0], pick1: appStoreMode ? undefined : this._picks[1], "
             "pick2: appStoreMode ? undefined : this._picks[2], pick3: appStoreMode ? undefined : this._picks[3], "
             "pick4: appStoreMode ? undefined : this._picks[4],\n"
             "      pickkey0: appStoreMode ? undefined : this._pickKeys[0], pickkey1: appStoreMode ? undefined : this._pickKeys[1], "
             "pickkey2: appStoreMode ? undefined : this._pickKeys[2], pickkey3: appStoreMode ? undefined : this._pickKeys[3], "
             "pickkey4: appStoreMode ? undefined : this._pickKeys[4],")
PLATE_VALS = """,
      plateRole: appStoreMode ? undefined : 'button', plateTabIndex: appStoreMode ? undefined : '0',
      pickAria0: appStoreMode ? undefined : 'Join the waitlist: interested in Apply to jobs',
      pickAria1: appStoreMode ? undefined : 'Join the waitlist: interested in Post content',
      pickAria2: appStoreMode ? undefined : 'Join the waitlist: interested in Read books',
      pickAria3: appStoreMode ? undefined : 'Join the waitlist: interested in Stay fit',
      pickAria4: appStoreMode ? undefined : 'Join the waitlist: interested in Live stream'"""
for dead in (PICK_METHOD, PICKS_BLOCK, PICK_VALS, PLATE_VALS):
    assert html.count(dead) == 1, "interest-picker code not found: " + dead.strip()[:48]
    html = html.replace(dead, "")
for name in HUNT_NAMES:
    assert name not in html, f"placeholder Hunt {name!r} survived"
for token in ("pickHunt", "_picks", "_pickKeys", "plateRole", "plateTabIndex", "pickAria", "pickkey"):
    assert token not in html, f"{token} survived"

# (LC-4) Closing section. The headline keeps the design's per-word reveal
# (data-fw spans, animated by playFinale) and the accent treatment on the
# last word. Founder revision, 2026-10-11: the headline stands alone (the
# "Quitting just got expensive." line under it repeated the hero's "Make
# quitting cost something."), so the headline keeps the design's own bottom
# margin and the badge's clear space comes from it. The eyebrow becomes YOUR MOVE. The store badge
# below it, and the Android form under that, are (AS-3) and (AS-4).
FW_STYLE = 'style="display:inline-block;opacity:0;transform:translateY(38px) rotate(2deg)"'
FW_ITALIC_STYLE = 'style="display:inline-block;opacity:0;transform:translateY(38px) rotate(2deg);font-style:italic"'
CLOSING_H2_STYLE_OLD = ("style=\"margin:0 0 clamp(24px,4vh,34px);font:600 clamp(40px,5.6vw,78px)/1.03 'Playfair Display',"
                        "'Times New Roman',serif;letter-spacing:-.012em;text-wrap:balance;color:#16130E\"")
CLOSING_H2_OLD = (
    f"<h2 {CLOSING_H2_STYLE_OLD}>\n"
    f'          <span data-fw="" {FW_STYLE}>Hunt&nbsp;</span><span data-fw="" {FW_STYLE}>your&nbsp;</span>'
    f'<span data-fw="" {FW_STYLE}>goals<span style="color:#C24E1F">.</span></span>\n'
    "          <br>\n"
    f'          <span data-fw="" {FW_ITALIC_STYLE}>Stop&nbsp;</span>'
    f'<span data-fw="" {FW_ITALIC_STYLE}>hiding<span style="color:#C24E1F;font-style:normal">.</span></span>\n'
    "        </h2>")
assert html.count(CLOSING_H2_OLD) == 1, "closing headline not found"
CLOSING_H2_NEW = (
    f"<h2 {CLOSING_H2_STYLE_OLD}>\n"
    f'          <span data-fw="" {FW_STYLE}>Become&nbsp;</span><span data-fw="" {FW_STYLE}>someone&nbsp;</span>'
    f'<span data-fw="" {FW_STYLE}>who&nbsp;</span>'
    f'<span data-fw="" {FW_ITALIC_STYLE}>finishes<span style="color:#C24E1F;font-style:normal">.</span></span>\n'
    "        </h2>")
html = html.replace(CLOSING_H2_OLD, CLOSING_H2_NEW)

old = ">READY WHEN YOU ARE</div>"
assert html.count(old) == 1, "closing eyebrow not found"
html = html.replace(old, ">YOUR MOVE</div>")

# (LC-5) The giant HUNTZ. wordmark at the very bottom of the closing section
# stands on its own. Founder revisions, 2026-10-09: the line under it, "Put your
# money where your goals are.", first became "The marketplace for accountability.";
# the footer's own brand block, a few hundred pixels below (HUNTZ., that same
# line, the not-a-gambling-platform chip), already said exactly that, so the
# line under the wordmark is removed and the footer's is the page's one tagline.
# The inner pages' footers are the route map and nothing else (no wordmark, no
# tagline), so nothing changes there. The share card's titles are HEAD_META's.
FOOTER_TAGLINE = ('\n      <div style="margin-top:clamp(6px,1.5vh,14px);font:500 italic clamp(15px,1.5vw,20px) '
                  "'Playfair Display','Times New Roman',serif;color:#6E6759\">Put your money where your goals are.</div>")
assert html.count(FOOTER_TAGLINE) == 1, "closing wordmark tagline not found"
assert html.count('id="fin-mark"') == 1
assert html.index('id="fin-mark"') < html.index(FOOTER_TAGLINE) < html.index('<footer data-screen-label="Footer"'), \
    "the tagline is no longer between the wordmark and the footer"
html = html.replace(FOOTER_TAGLINE, "")
assert html.count("The marketplace for accountability.") == 1, "the footer brand block should hold the one tagline"

# ---- 3. inline React + ReactDOM + support.js (replaces the src include) ----
def js_escape(src: str) -> str:
    # keep inline <script> content safe; \/ == / inside JS strings/regexes
    return src.replace("</script", "<\\/script").replace("<!--", "<\\!--")

# Two single-file adaptations of the runtime (everything else is verbatim):
# 1. boot() re-fetches location.href and re-parses the raw source for the first
#    "<x-dc" — with support.js inlined, its own error-string "has no <x-dc> block"
#    appears before the real template and would be adopted as the template.
#    window.__resources = {} makes boot() treat the page as pre-bundled and skip
#    that re-fetch (the DOM template it already adopted is identical).
# 2. Split the literal "<x-dc>" inside that error string so no raw-source scan
#    (now or in any future re-parse path) can mistake it for the template tag.
support = support.replace(
    '"has no <x-dc> block \\u2014 not a Design Component."',
    '"has no <x-" + "dc> block \\u2014 not a Design Component."',
)
assert '"has no <x-' in support

inline_scripts = (
    "<script>window.__resources = {};/* single-file build: template + logic are inline, no sibling fetches */</script>\n"
    "<script>/* react@18.3.1 umd (sha384-DGyLxAyjq0f9SPpVevD6IgztCFlnMF6oW/XQGmfe+IsZ8TqEiDrcHkMLKI6fiB/Z) */\n"
    + js_escape(react) + "</script>\n"
    "<script>/* react-dom@18.3.1 umd (sha384-gTGxhz21lVGYNMcdJOyq01Edg0jhn/c22nsx0kyqP0TxaV5WVdsSH1fSDUf5YJj1) */\n"
    + js_escape(react_dom) + "</script>\n"
    "<script>/* dc-runtime support.js (verbatim from the Claude Design export, two single-file tweaks noted above) */\n"
    + js_escape(support) + "</script>"
)
assert '<script src="./support.js"></script>' in html
html = html.replace('<script src="./support.js"></script>', "<!--HZ:SCRIPTS-->")

# One concatenated, content-hashed file for the home page: execution order
# (React, ReactDOM, the __resources flag, the runtime) is preserved inside it.
app_js = (
    "/* react@18.3.1 + react-dom@18.3.1 UMD + Claude Design dc-runtime.\n"
    "   Generated by build/assemble.py — do not edit. */\n"
    + react + "\n;\n" + react_dom + "\n;\n"
    + "window.__resources = {};/* single-file build: template + logic are inline, no sibling fetches */\n"
    + support
)

# ---- 4. shared assets: hashed, immutable-cacheable ----
import hashlib
import json

ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)

def write_hashed(stem: str, ext: str, content: "str | bytes") -> str:
    """Write assets/<stem>.<hash8>.<ext>, prune stale siblings, return the path.
    Bytes are written exactly as given (the App Store badge is Apple's file)."""
    data = content.encode() if isinstance(content, str) else content
    digest = hashlib.sha256(data).hexdigest()[:8]
    name = f"{stem}.{digest}.{ext}"
    for old in ASSETS.glob(f"{stem}.????????.{ext}"):
        if old.name != name:
            old.unlink()
    (ASSETS / name).write_bytes(data)
    return f"/assets/{name}"

fonts_css_out = ("/* Playfair Display + Figtree, latin subset, embedded. Generated by "
                 "build/assemble.py — do not edit. */\n" + "\n".join(kept) + "\n")
FONTS_HREF = write_hashed("fonts", "css", fonts_css_out)
# The home page no longer loads the React + dc-runtime bundle: its template is
# rendered at build time (build/prerender.py). Only the content hash is kept,
# so build/home-template.generated.html (the pre-render page that the template
# tests read) still names the bundle it would load. Stale bundles are removed.
APP_HREF = "/assets/app." + hashlib.sha256(app_js.encode()).hexdigest()[:8] + ".js"
for _stale in ASSETS.glob("app.????????.js"):
    _stale.unlink()
# Apple's badge, byte for byte; its name was fixed earlier (the markup that
# references it is patched in 2f), so the two must agree.
assert write_hashed("app-store-badge-black", "svg", APP_STORE_BADGE_BYTES) == APP_STORE_BADGE_HREF
assert write_hashed("google-play-badge", "png", PLAY_BADGE_BYTES) == PLAY_BADGE_HREF
# Kept for any cached copy of the earlier legal pages that still links it.
(ASSETS / "fonts.css").write_text(fonts_css_out)

# ---- 4b. head metadata, icons, structured data ----
# Stable root URLs, generated by build/icons.py from the brand mark. Root paths
# rather than hashed ones: a favicon is cached hard by browsers and referenced by
# crawlers, so the address has to stay put across deployments.
ICON_LINKS = """<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" href="/favicon-48x48.png" type="image/png" sizes="48x48">
<link rel="icon" href="/icon-192.png" type="image/png" sizes="192x192">
<link rel="icon" href="/icon-512.png" type="image/png" sizes="512x512">
<link rel="apple-touch-icon" href="/apple-touch-icon.png" sizes="180x180">"""

# Facts only: name, entity, address (already public in the legal pages), contact.
ORG_LD = {
    "@context": "https://schema.org",
    "@type": "Organization",
    "name": "Huntz",
    "legalName": "Huntz, Inc.",
    "url": SITE_URL + "/",
    "logo": SITE_URL + "/icon-512.png",
    "image": SITE_URL + "/assets/social/og-home.jpg",
    "email": "team@huntz.ai",
    "description": ("Huntz is a mobile accountability marketplace. Hunters stake their own money on a goal, "
                    "post proof every day, and finishers get their stake back plus a share of what the "
                    "quitters forfeit."),
    # Only profiles that exist: the App Store listing. The footer links no social accounts.
    "sameAs": [APP_STORE_URL, PLAY_STORE_URL],
    "address": {"@type": "PostalAddress", "streetAddress": "1177 Market Street",
                "addressLocality": "San Francisco", "addressRegion": "CA",
                "postalCode": "94103", "addressCountry": "US"},
}
SITE_LD = {"@context": "https://schema.org", "@type": "WebSite",
           "name": "Huntz", "url": SITE_URL + "/"}
# Home page only. No rating, review count or install claims: none are ours to assert here.
SCREENSHOT_FILES = ["huntz-app-hunt-day-streak-grid-stake.png", "huntz-app-discover-hunts-list.jpg",
                    "huntz-app-live-clip-proof-check-in.png", "huntz-app-hunt-complete-stake-returned.png",
                    "huntz-app-payout-screen.png"]
APP_LD = {"@context": "https://schema.org", "@type": "MobileApplication",
          "name": "Huntz", "operatingSystem": "iOS, Android", "applicationCategory": "LifestyleApplication",
          "url": APP_STORE_URL,
          "image": SITE_URL + "/assets/social/og-home.jpg",
          "screenshot": [SITE_URL + "/assets/screens/" + f for f in SCREENSHOT_FILES],
          "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}}

def ld(obj) -> str:
    return '<script type="application/ld+json">' + json.dumps(obj, separators=(",", ":")) + "</script>"

def breadcrumb_ld(title: str, slug: str) -> str:
    return ld({"@context": "https://schema.org", "@type": "BreadcrumbList",
               "itemListElement": [
                   {"@type": "ListItem", "position": 1, "name": "Huntz", "item": SITE_URL + "/"},
                   {"@type": "ListItem", "position": 2, "name": title, "item": f"{SITE_URL}/{slug}"}]})

# Browser sharing may use the document title instead of og:title, so all
# three titles use the approved card copy. This also changes the search title.
# Chrome on iOS supplies its own page snapshot; these tags cannot replace it.
# The social descriptions repeat the hero sub so the card agrees with the page.
SHARE_TITLE = "Huntz: Accountability Challenges With Real Money Stakes"
HEAD_META = f"""<title>{SHARE_TITLE}</title>
<meta name="description" content="{HERO_SUB_NEW}">
<link rel="canonical" href="{SITE_URL}/">
<meta property="og:site_name" content="Huntz">
<meta property="og:title" content="{SHARE_TITLE}">
<meta property="og:description" content="{HERO_SUB_NEW}">
<meta property="og:type" content="website">
<meta property="og:url" content="{SITE_URL}/">
<meta property="og:image" content="{SITE_URL}/assets/social/og-home.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{SHARE_TITLE}">
<meta name="twitter:description" content="{HERO_SUB_NEW}">
<meta name="twitter:image" content="{SITE_URL}/assets/social/og-home.jpg">
<meta name="apple-itunes-app" content="app-id=6802558635">
{ICON_LINKS}
<link rel="preload" href="{FONTS_HREF}" as="style">
<link rel="stylesheet" href="{FONTS_HREF}">
{ld(ORG_LD)}
{ld(SITE_LD)}
{ld(APP_LD)}
<script>if(/^#\/(terms|privacy)$/.test(location.hash))location.replace(location.hash.slice(2));else if(location.hash==="#challenges")location.replace("/accountability-challenges");</script>
<style>{NAV_CSS}{HOME_NAV_CSS}</style>"""

# ---- 4c. the two variants ----
assert html.count("<!--HZ:FONTS-->") == 1 and html.count("<!--HZ:SCRIPTS-->") == 1
html = html.replace("<html>", '<html lang="en">', 1)

home = html.replace("<!--HZ:FONTS-->", "")
home = home.replace("<!--HZ:SCRIPTS-->", f'<script src="{APP_HREF}" defer></script>')
home = home.replace('<head>\n<meta charset="utf-8">',
                    '<head>\n<meta charset="utf-8">\n' + HEAD_META, 1)
assert "HZ:" not in home
# The home page has no email form to scroll to any more, so there is no #waitlist
# focus script: a /#waitlist link from another page simply opens the page.
home = home.replace("</body>", drawer("/", "#waitlist") + "\n" + NAV_JS + "\n" + IN_APP_JS + "\n</body>")
home = with_analytics(home)
home = re.sub(r"(?m)^[ \t]+$", "", home)

# The pre-render page: the reactive template exactly as the runtime used to
# receive it. Not deployed (build/ is .vercelignored); the tests that check
# template-level facts read it, and the shipped page is derived from it below.
(BUILD / "home-template.generated.html").write_text(home)

# Shipped page: the template evaluated for the live state, the runtime script
# dropped, and build/home.js (vanilla) inlined in its place. No {{ }}, no <sc-if>.
import prerender
home = home.replace(f'<script src="{APP_HREF}" defer></script>\n', "").replace(f'<script src="{APP_HREF}" defer></script>', "")
home, (card_template_static,) = prerender.to_static(
    home, APP_STORE_URL, PLAY_STORE_URL, js_escape((BUILD / "home.js").read_text()), extra=[card_template])
(ROOT / "api" / "_lib" / "hunt-card.html").write_text(card_template_static + "\n")
home = re.sub(r"(?m)^[ \t]+$", "", home)
assert "{{" not in home and "<sc-" not in home and "<x-dc" not in home, "unrendered template markers in index.html"
(ROOT / "index.html").write_text(home)

art = html.replace("<!--HZ:FONTS-->", font_style)
art = art.replace("<!--HZ:SCRIPTS-->", "")
# The artifact has no assets/ beside it: both store badges travel as data URIs.
assert art.count(APP_STORE_BADGE_HREF) == 1, "expected the hero badge in the artifact"
art = art.replace(APP_STORE_BADGE_HREF,
                  "data:image/svg+xml;base64," + base64.b64encode(APP_STORE_BADGE_BYTES).decode())
assert art.count(PLAY_BADGE_HREF) == 1, "expected the Google Play hero badge in the artifact"
art = art.replace(PLAY_BADGE_HREF,
                  "data:image/png;base64," + base64.b64encode(PLAY_BADGE_BYTES).decode())
art = art.replace("</body>", legal + "\n</body>")
m = re.search(r"<body>\n?(.*)\n?</body>", art, re.S)
fragment = (inline_scripts + "\n" + m.group(1) + "\n<style>" + NAV_CSS + HOME_NAV_CSS + "</style>\n"
            + drawer("/", "#waitlist") + "\n" + NAV_JS)
# The artifact is one file with no /terms to navigate to, so its footer keeps
# the in-page hash routes that the embedded overlay still serves.
for a, b in (('href="/terms"', 'href="#/terms"'), ('href="/privacy"', 'href="#/privacy"'),
             ('href="/faq"', 'href="#why"'), ('href="/how-it-works"', 'href="#mechanic"'),
             ('href="/about"', 'href="#top"'), ('href="/contact"', 'href="mailto:team@huntz.ai"'),
             ('href="/accountability-challenges"', 'href="#hunts"'),
             ('href="/"', 'href="#top"')):
    fragment = fragment.replace(a, b)
(BUILD / "huntz-landing.artifact.html").write_text(fragment)

# ---- 5. legal pages ----
page_tpl = (BUILD / "legal-page.html").read_text()
LEGAL_PAGES = [
    ("terms", "legal-terms.html", "Terms of Service",
     "The agreement governing Huntz: stakes, proof, verification, payouts, fees, and disputes.",
     "/privacy", "PRIVACY POLICY →"),
    ("privacy", "legal-privacy.html", "Privacy Policy",
     "How Huntz collects, uses, shares, retains, and protects your personal information.",
     "/terms", "TERMS OF SERVICE →"),
]
for slug, doc, title, desc, other_href, other_label in LEGAL_PAGES:
    page = (page_tpl
            .replace("{{TITLE}}", title)
            .replace("{{DESC}}", desc)
            .replace("{{CANONICAL}}", f"{SITE_URL}/{slug}")
            .replace("{{SITE}}", SITE_URL)
            .replace("{{ICONS}}", ICON_LINKS)
            .replace("{{FONTS_HREF}}", FONTS_HREF)
            .replace("{{BREADCRUMB_LD}}", breadcrumb_ld(title, slug))
            .replace("{{OTHER_HREF}}", other_href)
            .replace("{{OTHER_LABEL}}", other_label)
            .replace("{{BODY}}", (BUILD / doc).read_text()))
    assert "{{" not in page, f"unfilled placeholder in {slug}.html"
    (ROOT / f"{slug}.html").write_text(with_analytics(page))

# ---- 6. content pages (About, Contact, FAQ, How it works, hub) ----
# Copy lives in build/pages/<slug>.json as typed blocks; this renderer maps the
# blocks onto the site's type system so pages cannot drift stylistically.
BS = {
    "h2": f"margin:38px 0 12px;font:600 clamp(23px,2.5vw,30px)/1.2 {SERIF};letter-spacing:-.012em;color:{INK};text-wrap:balance",
    "h3": f"margin:26px 0 8px;font:700 13px {SANS};letter-spacing:.13em;text-transform:uppercase;color:{CLAY}",
    "p": f"margin:0 0 15px;font:400 15.5px/1.75 {SANS};color:{BODYC};text-wrap:pretty",
    "ul": f"margin:0 0 18px;padding-left:20px;display:flex;flex-direction:column;gap:7px;list-style:none",
    "li": f"position:relative;font:400 15.5px/1.7 {SANS};color:{BODYC};text-wrap:pretty",
    "note": (f"margin:26px 0 15px;padding:14px 18px;border-left:2px solid {CLAY};background:rgba(194,78,31,.05);"
             f"font:600 12px/1.8 {SANS};letter-spacing:.05em;text-transform:uppercase;color:{INK}"),
}

LINK_RE = re.compile(r"\{a:(https://[^|}]+|/[a-z0-9#/.-]*|/#[a-z-]+)\|([^}]+)\}")

def H_ESCAPE(s: str) -> str:
    """Escape for both text and double-quoted attributes. Apostrophes are left
    alone: they are safe in either position and &#x27; only makes titles ugly."""
    import html as H
    return H.escape(str(s), quote=False).replace('"', "&quot;")

def render_text(s: str) -> str:
    import html as H
    s = H.escape(s, quote=False)
    s = s.replace("team@huntz.ai",
                  f'<a href="mailto:team@huntz.ai" style="color:{CLAY};text-decoration:none;'
                  f'border-bottom:1px solid rgba(194,78,31,.4)">team@huntz.ai</a>')
    def _link(m):
        href, label = m.group(1), m.group(2)
        style = f'color:{CLAY};text-decoration:none;border-bottom:1px solid rgba(194,78,31,.4)'
        if href in (APP_STORE_URL, PLAY_STORE_URL):
            # Huntz's own listings stay plain anchors, like every other store
            # button on the site (the stores open them natively).
            return f'<a href="{href}" style="{style}">{label}</a>'
        if href.startswith("https://"):
            # Citations and competitor sources leave the site, so they open in a
            # new tab and cannot reach back through window.opener.
            return (f'<a href="{href}" target="_blank" rel="noopener noreferrer" '
                    f'style="{style}">{label}</a>')
        return f'<a href="{href}" style="{style}">{label}</a>'
    return LINK_RE.sub(_link, s)

def render_figure(b, style, link=False) -> str:
    """A product screenshot: fixed width/height so the page does not shift, lazy
    loaded, with descriptive alt text and a visible caption."""
    src = "/assets/screens/" + b["src"]
    img = (f'<img src="{src}" alt="{H_ESCAPE(b["alt"])}" width="{b["w"]}" height="{b["h"]}" loading="lazy" '
           f'decoding="async" style="display:block;width:100%;height:auto;border-radius:18px;'
           f'border:1px solid rgba(22,19,14,.14)">')
    if link:
        img = f'<a href="{src}" style="border:0">{img}</a>'
    return (f'<figure style="{style}">{img}<figcaption style="margin-top:10px;font:400 13.5px/1.55 {SANS};'
            f'color:{MUTED}">{render_text(b["caption"])}</figcaption></figure>')

def render_blocks(blocks) -> str:
    out = []
    for b in blocks:
        k = b["type"]
        if k in ("h2", "h3", "p", "note"):
            tag = {"h2": "h2", "h3": "h3", "p": "p", "note": "p"}[k]
            attr = f' id="{b["id"]}"' if b.get("id") else ""
            out.append(f'<{tag}{attr} style="{BS[k]}">{render_text(b.get("text", ""))}</{tag}>')
        elif k == "form":
            out.append(contact_form())
        elif k == "table":
            head = b["head"]
            ths = "".join(f"<th scope=\"col\">{render_text(h)}</th>" for h in head)
            trs = ""
            for row in b["rows"]:
                tds = "".join(
                    f'<td data-label="{H_ESCAPE(head[i])}">{render_text(c)}</td>'
                    for i, c in enumerate(row))
                trs += f"<tr>{tds}</tr>"
            cap = f"<caption>{render_text(b['caption'])}</caption>" if b.get("caption") else ""
            out.append(f'<div data-hz-tablewrap><table data-hz-table>{cap}'
                       f"<thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table></div>")
        elif k == "image":
            out.append(render_figure(b, "margin:6px auto 28px;max-width:260px"))
        elif k == "gallery":
            figs = "".join(render_figure(i, "flex:0 1 220px;margin:0", link=True) for i in b["images"])
            out.append(f'<div style="display:flex;flex-wrap:wrap;gap:24px;margin:8px 0 30px">{figs}</div>')
        elif k == "ul":
            items = "".join(
                f'<li style="{BS["li"]}"><span style="position:absolute;left:-20px;top:.62em;width:5px;height:5px;'
                f'border-radius:50%;background:{CLAY};opacity:.55"></span>{render_text(i)}</li>'
                for i in b.get("items", []))
            out.append(f'<ul style="{BS["ul"]}">{items}</ul>')
    return "\n".join(out)

# ---- 6b. the contact form (2026-08-13) ----
# Markup and behaviour for /contact. The endpoint that receives it lives in
# api/; the copy below is the founder's exact wording and is asserted by
# build/check.py so a later edit cannot quietly reword it.

CONTACT_INTRO = ("Questions, partnerships, press, or interested in creating a Hunt? "
                 "Send us a note.")
CONTACT_SUCCESS_TITLE = "Message sent."
CONTACT_SUCCESS = "Thanks\u2014your message reached the Huntz team."
CONTACT_AGAIN = "Send another message"
CONTACT_FAILURE = "Something went wrong. Please email team@huntz.ai."
CONTACT_PRIVACY = "We'll use your information only to respond to your message."
CONTACT_SUBMIT = "Send message"
# value -> visible label. The server holds the same list and builds the email
# Subject from it, so no visitor text ever reaches a mail header.
CONTACT_REASONS = [
    ("create-a-hunt", "I want to create a Hunt"),
    ("partnership", "Partnership"),
    ("press", "Press"),
    ("general-question", "General question"),
    ("website-issue", "Website issue"),
]

FORM_CSS = f"""
#hz-contact label{{ display:block; font:600 11px {SANS}; letter-spacing:.14em; text-transform:uppercase;
  color:{MUTED}; margin-bottom:7px }}
#hz-contact input,#hz-contact select,#hz-contact textarea{{ width:100%; box-sizing:border-box; min-height:48px;
  padding:12px 14px; border:1px solid rgba(22,19,14,.22); border-radius:0; background:rgba(255,255,255,.72);
  color:{INK}; font:400 15.5px/1.5 {SANS}; -webkit-appearance:none; appearance:none }}
#hz-contact textarea{{ min-height:150px; resize:vertical }}
#hz-contact select{{ background-image:linear-gradient(45deg,transparent 50%,{MUTED} 50%),
  linear-gradient(135deg,{MUTED} 50%,transparent 50%);
  background-position:calc(100% - 20px) 21px,calc(100% - 14px) 21px; background-size:6px 6px,6px 6px;
  background-repeat:no-repeat; padding-right:42px }}
#hz-contact input:focus-visible,#hz-contact select:focus-visible,#hz-contact textarea:focus-visible{{
  outline:2px solid {CLAY}; outline-offset:1px }}
#hz-contact [aria-invalid="true"]{{ border-color:{CLAY}; background:rgba(194,78,31,.05) }}
#hz-contact [data-hz-err]{{ margin:7px 0 0; font:600 12px/1.5 {SANS}; color:{CLAY} }}
#hz-contact button[disabled]{{ opacity:.6; cursor:progress }}
#hz-contact-status:empty{{ display:none }}
/* Never an inline display here: it would outrank [hidden] and leave the success
   panel rendering under the form on every page load. */
/* A compact card, not a reserved block: it stands in for the form and its
   heading, and the page is allowed to shorten around it. */
#hz-contact-done{{ display:flex; align-items:flex-start }}
#hzc-again:hover{{ border-color:{CLAY}; color:{CLAY} }}
#hz-contact-done[hidden]{{ display:none !important }}
#hz-contact-done-title:focus-visible{{ outline:2px solid {CLAY} }}
"""


def contact_form() -> str:
    # The success panel is rendered here, hidden, rather than assembled in
    # JavaScript: it stays in the page source, keeps the site's type system, and
    # build/check.py can assert its copy the same way it asserts the form's.
    fields = []

    def wrap(inner, fid, label):
        return (f'<div style="margin-bottom:20px">'
                f'<label for="{fid}">{label}</label>{inner}'
                f'<p id="{fid}-err" data-hz-err hidden></p></div>')

    fields.append(wrap(
        f'<input id="hzc-name" name="name" type="text" required maxlength="100" autocomplete="name" '
        f'aria-describedby="hzc-name-err">', "hzc-name", "Name"))
    fields.append(wrap(
        f'<input id="hzc-email" name="email" type="email" required maxlength="254" autocomplete="email" '
        f'inputmode="email" aria-describedby="hzc-email-err">', "hzc-email", "Email"))
    options = '<option value="">Choose one</option>' + "".join(
        f'<option value="{v}">{l}</option>' for v, l in CONTACT_REASONS)
    fields.append(wrap(
        f'<select id="hzc-reason" name="reason" required aria-describedby="hzc-reason-err">{options}</select>',
        "hzc-reason", "Reason"))
    fields.append(wrap(
        f'<textarea id="hzc-message" name="message" required maxlength="5000" rows="7" '
        f'aria-describedby="hzc-message-err"></textarea>', "hzc-message", "Message"))

    # Off-screen rather than display:none, which some form-fillers skip.
    honeypot = ('<div aria-hidden="true" style="position:absolute;width:1px;height:1px;overflow:hidden;'
                'clip:rect(0 0 0 0);white-space:nowrap">'
                '<label for="hzc-company">Company</label>'
                '<input id="hzc-company" name="company" type="text" tabindex="-1" autocomplete="off">'
                '</div>')

    return f"""<form id="hz-contact" novalidate style="margin:8px 0 10px">
  <p style="{BS['p']}">{CONTACT_INTRO}</p>
  {"".join(fields)}
  {honeypot}
  <button type="submit" id="hzc-submit" style="font:700 12px {SANS};letter-spacing:.12em;text-transform:uppercase;color:{CREAM};background:{CLAY};border:1px solid {CLAY};padding:15px 26px;cursor:pointer">{CONTACT_SUBMIT}</button>
  <p id="hz-contact-status" role="status" aria-live="polite" style="margin:18px 0 0;padding:13px 16px;border-left:2px solid {CLAY};background:rgba(194,78,31,.06);font:600 13.5px/1.6 {SANS};color:{INK}"></p>
  <p style="margin:16px 0 0;font:400 13px/1.6 {SANS};color:{MUTED}"><a href="/privacy" style="color:{MUTED};text-decoration:none;border-bottom:1px solid rgba(22,19,14,.2)">{CONTACT_PRIVACY}</a></p>
  <noscript><p style="{BS['p']}">This form needs JavaScript. Email team@huntz.ai instead and we will pick it up the same way.</p></noscript>
</form>
<div id="hz-contact-done" hidden role="status" style="margin:8px 0 10px;gap:15px;padding:clamp(20px,2.6vw,26px);border:1px solid rgba(22,19,14,.14);border-radius:18px;background:linear-gradient(180deg,rgba(255,255,255,.72),rgba(255,255,255,.34))">
  <span aria-hidden="true" style="flex:0 0 auto;display:flex;align-items:center;justify-content:center;width:30px;height:30px;margin-top:2px;border-radius:50%;background:{DONE}"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="{CREAM}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12.5l5.2 5.2L20 7"></path></svg></span>
  <div style="min-width:0">
    <h2 id="hz-contact-done-title" tabindex="-1" style="margin:0 0 7px;font:600 clamp(20px,2.2vw,25px)/1.25 {SERIF};letter-spacing:-.012em;color:{INK};outline-offset:4px">{CONTACT_SUCCESS_TITLE}</h2>
    <p style="margin:0 0 17px;font:400 15px/1.6 {SANS};color:{BODYC};text-wrap:pretty">{CONTACT_SUCCESS}</p>
    <button type="button" id="hzc-again" style="padding:11px 18px;border:1px solid rgba(22,19,14,.26);border-radius:12px;background:transparent;font:700 11.5px {SANS};letter-spacing:.12em;text-transform:uppercase;color:{INK};cursor:pointer">{CONTACT_AGAIN}</button>
  </div>
</div>"""


CONTACT_JS = """<script>
(function () {
  var form = document.getElementById('hz-contact');
  if (!form) return;
  var status = document.getElementById('hz-contact-status');
  var submit = document.getElementById('hzc-submit');
  var SUBMIT_LABEL = submit.textContent;
  var heading = document.getElementById('hz-contact-heading');
  var done = document.getElementById('hz-contact-done');
  var doneTitle = document.getElementById('hz-contact-done-title');
  var again = document.getElementById('hzc-again');
  var FIELDS = ['name', 'email', 'reason', 'message'];
  var busy = false;

  function setError(name, msg) {
    var input = document.getElementById('hzc-' + name);
    var slot = document.getElementById('hzc-' + name + '-err');
    if (!input || !slot) return;
    if (msg) { input.setAttribute('aria-invalid', 'true'); slot.textContent = msg; slot.hidden = false; }
    else { input.removeAttribute('aria-invalid'); slot.textContent = ''; slot.hidden = true; }
  }
  function clearErrors() { FIELDS.forEach(function (f) { setError(f, null); }); }
  function say(msg) { status.textContent = msg; }

  var EMAIL = /^[^\s@,;<>()\[\]\\"]+@[^\s@,;<>()\[\]\\".]+\.[^\s@,;<>()\[\]\\"]{2,}$/;
  function localCheck(v) {
    var e = {};
    if (!v.name) e.name = 'Tell us your name.';
    if (!v.email) e.email = 'We need an email address to reply to.';
    else if (!EMAIL.test(v.email)) e.email = 'That email address does not look right.';
    if (!v.reason) e.reason = 'Pick a reason.';
    if (!v.message) e.message = 'Add a message.';
    return e;
  }
  function showErrors(e) {
    clearErrors();
    FIELDS.forEach(function (f) { if (e[f]) setError(f, e[f]); });
    var first = FIELDS.filter(function (f) { return e[f]; })[0];
    if (first) { var el = document.getElementById('hzc-' + first); if (el) el.focus(); }
  }
  function setBusy(on) {
    busy = on;
    submit.disabled = on;
    submit.textContent = on ? 'Sending' : SUBMIT_LABEL;
  }

  function showSuccess() {
    form.reset();
    clearErrors();
    say('');
    if (heading) heading.hidden = true;
    form.hidden = true;
    done.hidden = false;
    // Focus is what reliably announces the new state; role="status" covers
    // readers that would otherwise miss a revealed region.
    doneTitle.focus();
  }

  again.addEventListener('click', function () {
    done.hidden = true;
    if (heading) heading.hidden = false;
    form.hidden = false;
    form.reset();
    clearErrors();
    say('');
    var first = document.getElementById('hzc-name');
    if (first) first.focus();
  });

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (busy) return;                       // no double send while one is in flight
    var v = {
      name: form.name.value.trim(),
      email: form.email.value.trim(),
      reason: form.reason.value,
      message: form.message.value.trim(),
      company: form.company.value
    };
    var local = localCheck(v);
    if (Object.keys(local).length) { say(''); showErrors(local); return; }
    clearErrors();
    say('');
    setBusy(true);
    fetch('/api/contact', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
      body: JSON.stringify(v)
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { return { r: r, j: j }; });
    }).then(function (o) {
      setBusy(false);
      if (o.r.ok && o.j.ok) { showSuccess(); return; }
      var err = (o.j && o.j.error) || {};
      if (err.fieldErrors && Object.keys(err.fieldErrors).length) { showErrors(err.fieldErrors); say(''); return; }
      // Values are left exactly as typed so nothing has to be retyped.
      say(FAILURE);
    }).catch(function () {
      setBusy(false);
      say(FAILURE);
    });
  });
})();
</script>"""

CONTACT_JS = CONTACT_JS.replace("FAILURE", "'" + CONTACT_FAILURE + "'")
assert "SUCCESS" not in CONTACT_JS, "success copy belongs in the markup, not the script"


content_tpl = apply_content_app_store_switch((BUILD / "content-page.html").read_text())

# Per-page in-copy waitlist sentences (build/pages/*.json), each rewritten by
# hand for its own paragraph rather than a single generic swap, since none of
# them read the same. "meta" covers the <meta name="description">/og:description
# pair (both filled from the same spec["meta_description"], so one substitution
# on the rendered text covers both); "body" covers rendered <p>/<li> fragments
# inside the page's own copy (matched post render_blocks(), i.e. as real HTML,
# not the {a:href|text} source syntax). A slug with no waitlist mention in its
# body, or none in its meta description, simply omits that key.
CONTENT_LIVE_COPY = {
    "about": {
        "meta": (
            "Huntz is the marketplace for accountability: stake-backed challenges with rules posted first. "
            "Built in San Francisco by Huntz, Inc. Pre-launch, waitlist open.",
            "Huntz is the marketplace for accountability: stake-backed challenges with rules posted first. "
            "Built in San Francisco by Huntz, Inc. Now on iPhone and Android.",
        ),
        "body": [(
            '<p style="margin:0 0 15px;font:400 15.5px/1.75 \'Figtree\',Arial,Helvetica,sans-serif;color:#4A453C;'
            'text-wrap:pretty">The first Hunts are being developed now, directly with selected creators for their '
            'communities. Self-service tools for creators to launch Hunts independently are planned for later. The '
            '<a href="/#waitlist" style="color:#C24E1F;text-decoration:none;border-bottom:1px solid '
            'rgba(194,78,31,.4)">waitlist</a> is the way in.</p>',
            '<p style="margin:0 0 15px;font:400 15.5px/1.75 \'Figtree\',Arial,Helvetica,sans-serif;color:#4A453C;'
            'text-wrap:pretty">Huntz is live on iPhone and Android, with the first Hunts developed directly with selected '
            'creators for their communities. Self-service tools for creators to launch Hunts independently are planned '
            'for later. The '
            f'<a href="{APP_STORE_URL}" style="color:#C24E1F;text-decoration:none;border-bottom:1px solid '
            'rgba(194,78,31,.4)">app</a> is the way in.</p>',
        )],
    },
    "accountability-challenges": {
        "meta": (
            "What accountability challenges are, what good rules look like, and how Huntz runs them with real "
            "stakes and published rules. Pre-launch; iOS waitlist open.",
            "What accountability challenges are, what good rules look like, and how Huntz runs them with real "
            "stakes and published rules. Available now on iPhone and Android.",
        ),
    },
    "contact": {
        "meta": (
            "Reach the Huntz team. Questions about accountability challenges, the waitlist, privacy, or "
            "partnerships: team@huntz.ai. Based in San Francisco, California.",
            "Reach the Huntz team. Questions about accountability challenges, the app, privacy, or partnerships: "
            "team@huntz.ai. Based in San Francisco, California.",
        ),
        "body": [(
            '<li style="position:relative;font:400 15.5px/1.7 \'Figtree\',Arial,Helvetica,sans-serif;color:#4A453C;'
            'text-wrap:pretty"><span style="position:absolute;left:-20px;top:.62em;width:5px;height:5px;'
            'border-radius:50%;background:#C24E1F;opacity:.55"></span>Problems with the waitlist or this website: '
            'tell us what broke and on what device.</li>',
            '<li style="position:relative;font:400 15.5px/1.7 \'Figtree\',Arial,Helvetica,sans-serif;color:#4A453C;'
            'text-wrap:pretty"><span style="position:absolute;left:-20px;top:.62em;width:5px;height:5px;'
            'border-radius:50%;background:#C24E1F;opacity:.55"></span>Problems with the app or this website: '
            'tell us what broke and on what device.</li>',
        )],
    },
    "faq": {
        "meta": (
            "Plain answers on Hunts, stakes, proof, fees, and privacy. Huntz is pre-launch: the iOS app is in "
            "development and the waitlist at huntz.ai is open.",
            "Plain answers on Hunts, stakes, proof, fees, and privacy. Huntz is live: the app is available "
            "now on iPhone and Android.",
        ),
        "body": [(
            '<p style="margin:0 0 15px;font:400 15.5px/1.75 \'Figtree\',Arial,Helvetica,sans-serif;color:#4A453C;'
            'text-wrap:pretty">Not yet. The first Hunts are being developed now with our first creators. '
            '<a href="/#waitlist" style="color:#C24E1F;text-decoration:none;border-bottom:1px solid '
            'rgba(194,78,31,.4)">Join the waitlist</a> and we will email you when they open. Huntz is for adults '
            '18 and up.</p>',
            '<p style="margin:0 0 15px;font:400 15.5px/1.75 \'Figtree\',Arial,Helvetica,sans-serif;color:#4A453C;'
            'text-wrap:pretty">Yes. Huntz is live on iPhone and Android, with the first Hunts developed directly with '
            f'our first creators. Get it on the <a href="{APP_STORE_URL}" style="color:#C24E1F;text-decoration:none;'
            'border-bottom:1px solid rgba(194,78,31,.4)">App Store</a> or '
            f'<a href="{PLAY_STORE_URL}" style="color:#C24E1F;text-decoration:none;'
            'border-bottom:1px solid rgba(194,78,31,.4)">Google Play</a> to join one. Huntz is for adults '
            '18 and up.</p>',
        )],
    },
    "how-it-works": {
        "meta": (
            "How a Hunt works: rules published before anyone joins, a committed stake, proof on a schedule, "
            "finishers recover their stake plus forfeit shares. Pre-launch.",
            "How a Hunt works: rules published before anyone joins, a committed stake, proof on a schedule, "
            "finishers recover their stake plus forfeit shares.",
        ),
        "body": [(
            '<p style="margin:0 0 15px;font:400 15.5px/1.75 \'Figtree\',Arial,Helvetica,sans-serif;color:#4A453C;'
            'text-wrap:pretty">The first Hunts are being developed now, directly with our first creators. '
            '<a href="/#waitlist" style="color:#C24E1F;text-decoration:none;border-bottom:1px solid '
            'rgba(194,78,31,.4)">Join the waitlist</a> and we will email you when they open.</p>',
            '<p style="margin:0 0 15px;font:400 15.5px/1.75 \'Figtree\',Arial,Helvetica,sans-serif;color:#4A453C;'
            'text-wrap:pretty">The first Hunts are live in '
            f'<a href="{APP_STORE_URL}" style="color:#C24E1F;text-decoration:none;border-bottom:1px solid '
            'rgba(194,78,31,.4)">the app</a>.</p>',
        )],
    },
}

def human_date(iso: str) -> str:
    from datetime import date
    d = date.fromisoformat(iso)
    return f"{d.strftime('%B')} {d.day}, {d.year}"


ARTICLE_CSS = f"""
/* Article body: a measure that stays readable, and a table that restacks rather
   than scrolling sideways on a phone - the same treatment the legal pages give
   their retention table. */
article h2{{ text-wrap:pretty !important }}
[data-hz-toc] a{{ color:{BODYC}; text-decoration:none; border-bottom:1px solid rgba(22,19,14,.16) }}
[data-hz-toc] a:hover{{ color:{CLAY} }}
[data-hz-tablewrap]{{ margin:0 0 22px; overflow-x:auto; -webkit-overflow-scrolling:touch }}
[data-hz-table]{{ width:100%; border-collapse:collapse; font:400 14.5px/1.55 {SANS}; color:{BODYC} }}
[data-hz-table] caption{{ caption-side:bottom; padding-top:12px; font:400 12.5px/1.6 {SANS};
  color:{MUTED}; text-align:left }}
[data-hz-table] th{{ text-align:left; font:700 10.5px {SANS}; letter-spacing:.13em;
  text-transform:uppercase; color:{MUTED}; padding:0 16px 10px 0;
  border-bottom:1px solid rgba(22,19,14,.20) }}
[data-hz-table] td{{ padding:13px 16px 13px 0; border-bottom:1px solid rgba(22,19,14,.10);
  vertical-align:top }}
[data-hz-table] td:first-child{{ font-weight:600; color:{INK} }}
@media (max-width:640px){{
  [data-hz-tablewrap]{{ overflow-x:visible }}
  /* Once the table is no longer a table, caption-side stops applying and the
     caption would jump above the rows. Flex ordering puts it back underneath. */
  [data-hz-table]{{ display:flex; flex-direction:column; width:auto }}
  [data-hz-table] caption{{ order:2; padding-top:10px }}
  [data-hz-table] tbody{{ order:1 }}
  [data-hz-table] tbody,[data-hz-table] tr,[data-hz-table] td{{ display:block; width:auto }}
  [data-hz-table] thead{{ display:none }}
  [data-hz-table] tr{{ padding:15px 0; border-bottom:1px solid rgba(22,19,14,.14) }}
  [data-hz-table] td{{ padding:0 0 8px; border:0 }}
  [data-hz-table] td::before{{ content:attr(data-label); display:block; font:700 9.5px {SANS};
    letter-spacing:.13em; text-transform:uppercase; color:{MUTED}; margin-bottom:3px }}
}}
"""

PAGES_DIR = BUILD / "pages"
CONTENT_PAGES = []
for spec_path in sorted(PAGES_DIR.glob("*.json")):
    spec = json.loads(spec_path.read_text())
    slug = spec_path.stem
    body = render_blocks(spec["blocks"])
    meta_description = spec["meta_description"]
    if APP_STORE_URL:
        live_copy = CONTENT_LIVE_COPY.get(slug, {})
        if live_copy.get("meta"):
            old_desc, new_desc = live_copy["meta"]
            assert meta_description == old_desc, f"{slug}: meta description drifted from CONTENT_LIVE_COPY's source"
            meta_description = new_desc
        for old_frag, new_frag in live_copy.get("body", []):
            assert body.count(old_frag) == 1, f"{slug}: expected in-copy waitlist sentence not found"
            body = body.replace(old_frag, new_frag)
    if spec.get("updated"):
        # Optional visible "Last updated" line under the H1 (ISO date in the JSON).
        body = (f'<p style="margin:-8px 0 22px;font:600 12px {SANS};letter-spacing:.06em;color:{MUTED}">'
                f'Last updated <time datetime="{spec["updated"]}">{human_date(spec["updated"])}</time></p>\n' + body)
    # A use-case page has no navigation entry of its own, so the nav marks the
    # Challenges hub it hangs under (as articles mark /blog).
    nav_current = "/accountability-challenges" if slug in dict(USE_CASE_LINKS) else f"/{slug}"
    page = (content_tpl
            .replace("{{TITLE_TAG}}", spec["title_tag"])
            .replace("{{TITLE}}", spec["h1"])
            .replace("{{EYEBROW}}", spec.get("eyebrow", "HUNTZ"))
            .replace("{{DESC}}", meta_description)
            .replace("{{CANONICAL}}", f"{SITE_URL}/{slug}")
            .replace("{{OG_IMAGE}}", SITE_URL + spec.get("og_image", "/og-image.jpg?v=2"))
            .replace("{{SITE}}", SITE_URL)
            .replace("{{ICONS}}", ICON_LINKS)
            .replace("{{FONTS_HREF}}", FONTS_HREF)
            .replace("{{BREADCRUMB_LD}}", breadcrumb_ld(spec["h1"], slug))
            .replace("{{NAV_CSS}}", NAV_CSS)
            .replace("{{HEADER_NAV}}", header_nav(nav_current))
            .replace("{{MENU_BUTTON}}", MENU_BUTTON)
            .replace("{{DRAWER}}", drawer(nav_current, "/#waitlist"))
            .replace("{{FOOTER_NAV}}", footer_nav(nav_current))
            .replace("{{NAV_JS}}", NAV_JS + "\n" + IN_APP_JS)
            .replace("{{PAGE_CSS}}", FORM_CSS + "\n" if slug == "contact" else (ARTICLE_CSS + "\n" if '"type": "table"' in json.dumps(spec["blocks"]) else ""))
            .replace("{{PAGE_JS}}", CONTACT_JS + "\n" if slug == "contact" else "")
            .replace("{{BODY}}", body))
    assert "{{" not in page, f"unfilled placeholder in {slug}.html"
    # The contact success line is the founder's exact wording and is the one
    # sanctioned em dash; build/check.py asserts it verbatim.
    assert "—" not in body.replace(CONTACT_SUCCESS, ""), f"em dash in {slug} content"
    (ROOT / f"{slug}.html").write_text(with_analytics(page))
    CONTENT_PAGES.append(slug)

# ---- 6c. the blog (2026-08-14) ----
# Articles are structured content in build/blog/*.json, rendered through the same
# block renderer the marketing pages use, so an article is copy rather than a
# hand-built page. Everything below is derived: reading time, heading ids, the
# table of contents, breadcrumbs and the BlogPosting record.

BLOG_DIR = BUILD / "blog"
BLOG_H1 = "Notes on accountability."
BLOG_INTRO = ("Why goals fall apart, what actually holds them together, and how the tools "
              "compare. Written by the team building Huntz.")
BLOG_TITLE_TAG = "Huntz Blog | Accountability, Goals and Follow-Through"
BLOG_DESC = ("Notes on accountability from the team building Huntz: why goals fall apart, "
             "what holds them together, and how the accountability apps compare.")



def reading_time(blocks) -> str:
    words = 0
    for b in blocks:
        words += len(b.get("text", "").split())
        words += sum(len(i.split()) for i in b.get("items", []))
        words += sum(len(c.split()) for row in b.get("rows", []) for c in row)
    return f"{max(1, round(words / 200))} min read"


def heading_id(text: str) -> str:
    keep = [c.lower() if c.isalnum() else "-" for c in text]
    slug = re.sub(r"-+", "-", "".join(keep)).strip("-")
    return "s-" + slug[:60].strip("-")


def crumbs(trail) -> str:
    """trail: [(name, href)] - the last entry is the page you are on, so it is
    rendered as text rather than a link back to itself. The structured-data
    version below still carries its URL, which is what schema.org expects."""
    out = []
    last = len(trail) - 1
    for i, (name, href) in enumerate(trail):
        sep = ('<li aria-hidden="true" style="color:rgba(22,19,14,.3)">/</li>' if i else "")
        if i == last:
            out.append(sep + f'<li aria-current="page" style="color:{INK}">{H_ESCAPE(name)}</li>')
        else:
            out.append(sep + f'<li><a href="{href}" style="color:{MUTED};text-decoration:none;'
                             f'border-bottom:1px solid rgba(22,19,14,.2)">{H_ESCAPE(name)}</a></li>')
    return "\n      ".join(out)


def crumb_ld(trail):
    items = []
    for i, (name, href) in enumerate(trail, start=1):
        items.append({"@type": "ListItem", "position": i, "name": name,
                      "item": SITE_URL + (href if href else trail[-1][1] or "/")})
    return ld({"@context": "https://schema.org", "@type": "BreadcrumbList",
               "itemListElement": items})


def toc_of(blocks) -> str:
    heads = [b for b in blocks if b["type"] == "h2"]
    if len(heads) < 3:
        return ""
    items = "".join(
        f'<li style="margin:0 0 7px"><a href="#{b["id"]}">{render_text(b["text"])}</a></li>'
        for b in heads)
    return (f'<nav data-hz-toc aria-label="On this page" style="margin:26px 0 6px;padding:18px 20px;'
            f'border:1px solid rgba(22,19,14,.14);border-radius:14px;'
            f'background:rgba(255,255,255,.45)">'
            f'<p style="margin:0 0 10px;font:700 10px {SANS};letter-spacing:.14em;'
            f'text-transform:uppercase;color:{MUTED}">On this page</p>'
            # Unnumbered: these headings already carry their own numbering, and an
            # ordered list would render "1. 1. Nobody knows whether you quit".
            f'<ul style="margin:0;padding:0;list-style:none;font:400 14.5px/1.5 {SANS};color:{BODYC}">'
            f"{items}</ul></nav>")


article_tpl = apply_content_app_store_switch((BUILD / "article-page.html").read_text())
index_tpl = apply_content_app_store_switch((BUILD / "blog-index.html").read_text())
ARTICLES = []

for spec_path in sorted(BLOG_DIR.glob("*.json")):
    a = json.loads(spec_path.read_text())
    slug = spec_path.stem
    route = f"/blog/{slug}"
    for b in a["blocks"]:
        if b["type"] == "h2":
            b["id"] = heading_id(b["text"])

    trail = [("Huntz", "/"), ("Blog", "/blog"), (a["title"], route)]
    # `updated` is optional; it is only shown (and only differs from the
    # published date in the record) when it is a later date than `published`.
    modified = a.get("updated") or a["published"]
    assert modified >= a["published"], f"{slug}: updated is before published"
    show_updated = modified != a["published"]
    posting = ld({
        "@context": "https://schema.org", "@type": "BlogPosting",
        "headline": a["title"],
        "description": a["meta_description"],
        "datePublished": a["published"],
        "dateModified": modified,
        "author": {"@type": "Organization", "name": a["author"], "url": SITE_URL + "/"},
        "publisher": {"@type": "Organization", "name": "Huntz",
                      "logo": {"@type": "ImageObject", "url": SITE_URL + "/icon-512.png"}},
        "image": SITE_URL + "/og-image.jpg?v=2",
        "mainEntityOfPage": {"@type": "WebPage", "@id": SITE_URL + route},
        "url": SITE_URL + route,
        "inLanguage": "en",
    })

    page = (article_tpl
            .replace("{{TITLE_TAG}}", H_ESCAPE(a["title_tag"]))
            .replace("{{DESC}}", H_ESCAPE(a["meta_description"]))
            .replace("{{CANONICAL}}", SITE_URL + route)
            .replace("{{SITE}}", SITE_URL)
            .replace("{{ICONS}}", ICON_LINKS)
            .replace("{{FONTS_HREF}}", FONTS_HREF)
            .replace("{{BREADCRUMB_LD}}", crumb_ld(trail))
            .replace("{{ARTICLE_LD}}", posting)
            .replace("{{NAV_CSS}}", NAV_CSS)
            .replace("{{ARTICLE_CSS}}", ARTICLE_CSS)
            .replace("{{HEADER_NAV}}", header_nav("/blog"))
            .replace("{{MENU_BUTTON}}", MENU_BUTTON)
            .replace("{{DRAWER}}", drawer("/blog", "/#waitlist"))
            .replace("{{FOOTER_NAV}}", footer_nav("/blog"))
            .replace("{{NAV_JS}}", NAV_JS + "\n" + IN_APP_JS)
            .replace("{{BREADCRUMBS}}", crumbs(trail))
            .replace("{{EYEBROW}}", a.get("eyebrow", "BLOG"))
            .replace("{{TITLE}}", H_ESCAPE(a["title"]))
            .replace("{{AUTHOR}}", H_ESCAPE(a["author"]))
            .replace("{{PUBLISHED_ISO}}", a["published"])
            .replace("{{PUBLISHED_HUMAN}}", human_date(a["published"]))
            .replace("{{MODIFIED_META}}",
                     f'<meta property="article:modified_time" content="{modified}">' if show_updated else "")
            .replace("{{UPDATED_HTML}}",
                     f'<span aria-hidden="true">·</span><span>Last updated '
                     f'<time datetime="{modified}">{human_date(modified)}</time></span>' if show_updated else "")
            .replace("{{READING_TIME}}", reading_time(a["blocks"]))
            .replace("{{TOC}}", toc_of(a["blocks"]))
            .replace("{{BODY}}", render_blocks(a["blocks"])))
    assert "{{" not in page, f"unfilled placeholder in {route}"
    out = ROOT / "blog" / f"{slug}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(with_analytics(page))
    ARTICLES.append({"slug": slug, "route": route, "title": a["title"],
                     "description": a["description"], "published": a["published"],
                     "updated": modified, "eyebrow": a.get("eyebrow", "BLOG"),
                     "author": a["author"], "reading": reading_time(a["blocks"])})

# Newest first, so the index does not silently depend on filename order.
ARTICLES.sort(key=lambda x: (x["published"], x["title"]), reverse=True)

def card_label(x) -> str:
    """Comparison pieces say so on their index card; plain posts carry no label."""
    if x["eyebrow"] != "COMPARISON":
        return ""
    return (f'<span style="font-weight:700;letter-spacing:.14em;color:{CLAY}">COMPARISON</span>'
            f' <span aria-hidden="true">·</span> ')


cards = "\n  ".join(
    f'<article><a data-hz-post href="{x["route"]}" style="display:block;margin:0 0 18px;'
    f'padding:clamp(20px,2.6vw,26px);border:1px solid rgba(22,19,14,.14);border-radius:18px;'
    f'background:linear-gradient(180deg,rgba(255,255,255,.72),rgba(255,255,255,.34));'
    f'text-decoration:none;transition:border-color .25s ease">'
    f'<div style="font:500 12px {SANS};color:{MUTED};margin-bottom:9px">'
    f'{card_label(x)}<time datetime="{x["published"]}">{human_date(x["published"])}</time>'
    f' <span aria-hidden="true">·</span> {x["reading"]}</div>'
    f'<h2 data-hz-posttitle style="margin:0 0 9px;font:600 clamp(21px,2.5vw,27px)/1.25 {SERIF};'
    f'letter-spacing:-.012em;color:{INK};transition:color .25s ease">{H_ESCAPE(x["title"])}</h2>'
    f'<p style="margin:0 0 12px;font:400 15px/1.65 {SANS};color:{BODYC};text-wrap:pretty">'
    f'{H_ESCAPE(x["description"])}</p>'
    f'<span style="font:700 11px {SANS};letter-spacing:.12em;text-transform:uppercase;'
    f'color:{CLAY}">Read the article &#8594;</span></a></article>'
    for x in ARTICLES)

blog_trail = [("Huntz", "/"), ("Blog", "/blog")]
list_ld = ld({"@context": "https://schema.org", "@type": "Blog",
              "name": "Huntz Blog", "url": SITE_URL + "/blog",
              "description": BLOG_DESC,
              "publisher": {"@type": "Organization", "name": "Huntz",
                            "logo": {"@type": "ImageObject", "url": SITE_URL + "/icon-512.png"}},
              "blogPost": [{"@type": "BlogPosting", "headline": x["title"],
                            "url": SITE_URL + x["route"], "datePublished": x["published"],
                            "dateModified": x["updated"], "description": x["description"]} for x in ARTICLES]})

index_page = (index_tpl
              .replace("{{TITLE_TAG}}", H_ESCAPE(BLOG_TITLE_TAG))
              .replace("{{DESC}}", H_ESCAPE(BLOG_DESC))
              .replace("{{CANONICAL}}", SITE_URL + "/blog")
              .replace("{{SITE}}", SITE_URL)
              .replace("{{ICONS}}", ICON_LINKS)
              .replace("{{FONTS_HREF}}", FONTS_HREF)
              .replace("{{BREADCRUMB_LD}}", crumb_ld(blog_trail))
              .replace("{{LIST_LD}}", list_ld)
              .replace("{{NAV_CSS}}", NAV_CSS)
              .replace("{{HEADER_NAV}}", header_nav("/blog"))
              .replace("{{MENU_BUTTON}}", MENU_BUTTON)
              .replace("{{DRAWER}}", drawer("/blog", "/#waitlist"))
              .replace("{{FOOTER_NAV}}", footer_nav("/blog"))
              .replace("{{NAV_JS}}", NAV_JS + "\n" + IN_APP_JS)
              .replace("{{BREADCRUMBS}}", crumbs(blog_trail))
              .replace("{{H1}}", H_ESCAPE(BLOG_H1))
              .replace("{{INTRO}}", H_ESCAPE(BLOG_INTRO))
              .replace("{{POSTS}}", cards))
assert "{{" not in index_page, "unfilled placeholder in /blog"
(ROOT / "blog.html").write_text(with_analytics(index_page))


# ---- 7. robots + sitemap: canonical, public, 200 pages only ----
SITEMAP_PATHS = (["/", "/terms", "/privacy"] + [f"/{s}" for s in sorted(CONTENT_PAGES)]
                 + ["/blog"] + [a["route"] for a in ARTICLES])

# <lastmod> is the date of the last commit that touched the files a page is built
# from (git log), so the output is a pure function of the repo state. The build
# date is only a fallback for a tree with no git history. The home page's copy
# is patched into the design export by this file, so assemble.py counts for it.
import datetime
import subprocess

def _source_files(path: str) -> list:
    if path == "/":
        return ["build/source/Huntz Landing.dc.html", "build/home.js", "build/prerender.py", "build/assemble.py"]
    if path in ("/terms", "/privacy"):
        slug = path[1:]
        return [f"build/source/legal/{slug}.txt", f"build/legal-{slug}.html", "build/legal-page.html"]
    if path == "/blog":
        return ["build/blog-index.html"] + [f"build/blog/{p.name}" for p in sorted(BLOG_DIR.glob("*.json"))]
    if path.startswith("/blog/"):
        return [f"build/blog/{path[len('/blog/'):]}.json", "build/article-page.html"]
    return [f"build/pages/{path[1:]}.json", "build/content-page.html"]

def _last_change(files: list) -> str:
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--"] + files, cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        out = ""
    return out or datetime.date.today().isoformat()

sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
for path in SITEMAP_PATHS:
    sitemap.append(f"  <url><loc>{SITE_URL}{path}</loc><lastmod>{_last_change(_source_files(path))}</lastmod></url>")
sitemap.append("</urlset>")
(ROOT / "sitemap.xml").write_text("\n".join(sitemap) + "\n")

# robots.txt: everything is crawlable. The search and user-fetch bots of the main
# answer engines are named explicitly so the intent is on record; there is no
# Disallow for any training crawler (that is a separate policy decision).
ROBOTS_AGENTS = ["Googlebot", "Bingbot", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot",
                 "Perplexity-User", "Claude-SearchBot", "Claude-User"]
robots = "".join(f"User-agent: {a}\nAllow: /\n\n" for a in ROBOTS_AGENTS)
robots += f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n"
(ROOT / "robots.txt").write_text(robots)

# IndexNow ownership file: <key>.txt at the site root holding the key. Public by
# design (the protocol makes the host prove it controls the key by serving it).
# scripts/indexnow-ping.mjs reads the key from this file name; nothing pings
# automatically.
INDEXNOW_KEY = "1f6d1cc94cb8a380469614096b12cd41"
for _old in ROOT.glob("????????????????????????????????.txt"):
    if re.fullmatch(r"[0-9a-f]{32}\.txt", _old.name) and _old.name != INDEXNOW_KEY + ".txt":
        _old.unlink()
(ROOT / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY)

# ---- 8. Universal Links: AASA + the /hunt fallback (2026-08-22) ----
# Apple fetches the association file through its CDN and follows no redirects
# (TN3155: "host your AASA at each domain and subdomain included in your
# applinks"), so the file is written as a real static asset rather than served
# by a function, and vercel.json gives it application/json.
#
# APPLE_TEAM_ID is confirmed from the signed Build 7 provisioning profile, whose
# entitlement carries the BARE APEX domain (applinks:huntz.ai) - not www. That is
# what forces the apex to serve this file directly; see the host-scoped redirect
# in vercel.json.
APPLE_TEAM_ID = "JVTW9DH25L"
IOS_BUNDLE_ID = "ai.huntz.app"

# Narrow on purpose. Only app-owned path families are associated, so a
# tapped marketing or blog link never leaves the browser:
#
#   /hunt/*        Hunt invitations. In the modern format the "?" key defaults to
#                  matching any query, so this one entry covers ?ref=<token> too.
#   /auth/callback The Supabase email-confirmation return. Associating it is what
#                  lets an installed app take the confirmation instead of the web
#                  page; the app's deep-link handler treats a /auth/callback URL
#                  carrying ?code= as a PKCE auth return.
AASA = {
    "applinks": {
        "details": [
            {
                "appIDs": [f"{APPLE_TEAM_ID}.{IOS_BUNDLE_ID}"],
                "components": [
                    {
                        "/": "/hunt/*",
                        "comment": "Hunt invitations, including referral links such as "
                                   "/hunt/<id>?ref=<token>",
                    },
                    {
                        "/": "/hunt",
                        "comment": "The bare /hunt path, which /hunt/* does not match",
                    },
                    {
                        "/": "/auth/callback",
                        "comment": "Supabase email-confirmation return, with or without "
                                   "its ?code= query",
                    },
                    {
                        "/": "/mailbox/gmail-action/pair",
                        "comment": "Gmail account pairing; confirmation happens only in the app",
                    },
                ],
            }
        ]
    },
    # ASWebAuthenticationSession's HTTPS callback API requires the callback
    # host to associate the calling app through the webcredentials service.
    # This is association metadata only; Huntz stores no website passwords.
    "webcredentials": {
        "apps": [f"{APPLE_TEAM_ID}.{IOS_BUNDLE_ID}"]
    },
}

AASA_JSON = json.dumps(AASA, indent=2) + "\n"
# Both paths are written from the one object so they cannot drift apart.
AASA_PATHS = [".well-known/apple-app-site-association", "apple-app-site-association"]
for rel in AASA_PATHS:
    out = ROOT / rel
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(AASA_JSON)


# The /hunt fallback. This exact byte stream is what api/hunt.js (2026-09-23)
# serves verbatim whenever it cannot resolve a per-Hunt preview - API non-200,
# unreachable, slow, or no id in the URL at all - and it is also what a
# per-Hunt response starts from: only its <title>/description/og:* values get
# replaced, so the rest of the page (nav, store button, the id-display script)
# is guaranteed byte-identical in every case. ?ref=/?via= are still never read
# server-side beyond api/hunt.js's own id/code parsing; neither ever reaches
# this template, a request, or a log line. "/hunt" is not in ROUTES, so it
# stays out of the nav, and not in SITEMAP_PATHS, so it stays unindexed.
HUNT_TITLE_TAG = "Hunt invitation | Huntz"
HUNT_DESC = ("This Hunt invitation opens in the Huntz app. Get Huntz on the App Store or Google Play, "
             "then open your invitation again on your phone to see the Hunt and join.")
# Launch day, 2026-10-09: rewritten for the launched app. The page sends the
# recipient to the live listing (the home page's own store-button pill with
# the 18px Apple mark; build/check.py requires the link) and keeps no
# pre-launch variant, so it needs the switch on: with APP_STORE_URL empty
# the build stops here rather than shipping a page that claims an
# availability the rest of the site would deny.
assert APP_STORE_URL, ("api/_lib/hunt-fallback.html is written for the launched app (2026-10-09): "
                       "set APP_STORE_URL, or give build/hunt-page.html a pre-launch variant first")
hunt_tpl = (BUILD / "hunt-page.html").read_text()
# The desktop nav pill is the one the content pages carry, swapped by the
# same switch (2g above); the drawer reads the switch on its own.
assert hunt_tpl.count(NAV_PILL_OLD) == 1, "hunt page desktop nav pill not found"
hunt_page = (hunt_tpl
             .replace(NAV_PILL_OLD, NAV_PILL_LIVE)
             .replace("{{TITLE_TAG}}", HUNT_TITLE_TAG)
             .replace("{{DESC}}", HUNT_DESC)
             .replace("{{SITE}}", SITE_URL)
             .replace("{{APP_STORE_URL}}", APP_STORE_URL)
             .replace("{{PLAY_STORE_URL}}", PLAY_STORE_URL)
             .replace("{{APPLE_MARK}}", apple_mark(18))
             .replace("{{PLAY_MARK}}", play_mark(18))
             .replace("{{ICONS}}", ICON_LINKS)
             .replace("{{FONTS_HREF}}", FONTS_HREF)
             .replace("{{NAV_CSS}}", NAV_CSS)
             .replace("{{HEADER_NAV}}", header_nav("/hunt"))
             .replace("{{MENU_BUTTON}}", MENU_BUTTON)
             .replace("{{DRAWER}}", drawer("/hunt", "/#waitlist"))
             .replace("{{FOOTER_NAV}}", footer_nav("/hunt"))
             .replace("{{NAV_JS}}", NAV_JS + "\n" + IN_APP_JS))
assert "{{" not in hunt_page, "unfilled placeholder in hunt-fallback.html"
# Written under api/_lib, NOT the repo root. api/hunt.js now owns /hunt and
# /hunt/:path+ (vercel.json rewrites both there ahead of the filesystem), and
# Vercel gives an existing static file precedence over a rewrite that targets
# its own clean URL - a same-named file at the repo root would keep answering
# /hunt directly via cleanUrls and silently shadow the function for every
# invitation link. The leading _lib keeps this off the function router, the
# same as api/_lib/validate.js, while still shipping in the deployment so
# api/hunt.js can read these exact bytes at runtime (vercel.json's
# functions["api/hunt.js"].includeFiles).
HUNT_FALLBACK_PATH = ROOT / "api" / "_lib" / "hunt-fallback.html"
HUNT_FALLBACK_PATH.parent.mkdir(parents=True, exist_ok=True)
HUNT_FALLBACK_PATH.write_text(hunt_page)

# Retain root build outputs for local preview/checks, but deploy the copies
# under _lib only (.vercelignore). Static root files would shadow rewrites.
(ROOT / "api/_lib/home-fallback.html").write_bytes((ROOT / "index.html").read_bytes())
(ROOT / "api/_lib/sitemap-base.xml").write_bytes((ROOT / "sitemap.xml").read_bytes())


# The /auth/callback browser fallback. Written as auth/callback.html and served
# at /auth/callback by cleanUrls, the same way the blog articles are - no rewrite
# needed. Like the /hunt page it is one constant static file, so a single-use
# auth code cannot be rendered into it or reach any server code of ours.
#
# It exists because a Supabase email confirmation currently returns to a target
# no browser can display, which is what produces the blank desktop page. On an
# iPhone with Huntz installed the universal link wins and this page never
# renders; it is the fallback for desktop, for other browsers, and for anyone
# without the app.
# One static file serves confirmation, password-reset and expired-link arrivals
# alike, so the title and description have to be true for all of them. Only the
# body copy is allowed to name the specific outcome.
AUTH_TITLE_TAG = "Continue in Huntz"
AUTH_DESC = "Finish signing in to Huntz. Email links open in the Huntz app on your phone."
auth_tpl = (BUILD / "auth-callback-page.html").read_text()
# Until Huntz was on both stores (2026-12-26) this page kept the waitlist pill;
# it now follows the store switch like every other page, so its nav pill is the
# shared live one (the waitlist form it pointed at no longer exists).
assert auth_tpl.count(NAV_PILL_OLD) == 1, "auth page desktop nav pill not found"
auth_page = (auth_tpl
             .replace(NAV_PILL_OLD, NAV_PILL_LIVE)
             .replace("{{TITLE_TAG}}", AUTH_TITLE_TAG)
             .replace("{{DESC}}", AUTH_DESC)
             .replace("{{SITE}}", SITE_URL)
             .replace("{{ICONS}}", ICON_LINKS)
             .replace("{{FONTS_HREF}}", FONTS_HREF)
             .replace("{{NAV_CSS}}", NAV_CSS)
             .replace("{{HEADER_NAV}}", header_nav("/auth/callback"))
             .replace("{{MENU_BUTTON}}", MENU_BUTTON)
             # The page now carries the shared "Download app" pill and drawer
             # link: plain https links to the App Store, pointed at Google Play
             # on Android by the shared routine in NAV_JS. Its body copy stays
             # account-agnostic and still never claims a sign-in happened
             # (build/check.py). No IN_APP_JS: the page is reached from email,
             # never from a creator's post.
             .replace("{{DRAWER}}", drawer("/auth/callback", "/#waitlist"))
             .replace("{{FOOTER_NAV}}", footer_nav("/auth/callback"))
             .replace("{{NAV_JS}}", NAV_JS))
assert "{{" not in auth_page, "unfilled placeholder in auth/callback.html"
(ROOT / "auth").mkdir(exist_ok=True)
(ROOT / "auth" / "callback.html").write_text(auth_page)

# A browser fallback is required when Gmail's browser or Apple's association
# cache does not hand the HTTPS link to the installed app. No third-party assets.
gmail_pair_dir = ROOT / "mailbox" / "gmail-action"
gmail_pair_dir.mkdir(parents=True, exist_ok=True)
(gmail_pair_dir / "pair.html").write_text((BUILD / "gmail-pair-page.html").read_text())

# Stripe requires HTTPS return/refresh destinations. These browser fallbacks
# hand control to the fixed native route without forwarding provider input.
payout_dir = ROOT / "payouts"
payout_dir.mkdir(exist_ok=True)
payout_page = (BUILD / "payout-return-page.html").read_text()
(payout_dir / "return.html").write_text(payout_page)
(payout_dir / "refresh.html").write_text(payout_page)


print(f"index.html  {(ROOT / 'index.html').stat().st_size:,} bytes")
print(f"app js      {APP_HREF}")
print(f"fonts css   {FONTS_HREF}")
print(f"pages       {', '.join(['terms', 'privacy'] + CONTENT_PAGES)}")
print(f"blog        /blog + {len(ARTICLES)} articles")
print(f"aasa        {APPLE_TEAM_ID}.{IOS_BUNDLE_ID} at {len(AASA_PATHS)} paths")
print(f"hunt        /hunt, /hunt/* -> api/hunt.js (public detail or noindex fallback; "
      f"falls back to api/_lib/hunt-fallback.html)")
print(f"auth        /auth/callback (noindex, unlisted)")
print(f"sitemap     {len(SITEMAP_PATHS)} urls")
print(f"artifact    {(BUILD / 'huntz-landing.artifact.html').stat().st_size:,} bytes")
