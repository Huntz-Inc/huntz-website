#!/usr/bin/env python3
"""Render the 1200x630 social cards (assets/social/og-*.jpg) from the product
screenshots in assets/screens/. Run by hand when a card or screenshot changes:
    /opt/homebrew/bin/python3.12 build/cards/make_cards.py
Needs headless Google Chrome and sips (macOS). Output is committed; nothing here
runs at deploy time."""
import html, pathlib, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
S = "huntz-app-"
CARDS = [
    # slug, screenshot, eyebrow, headline, sub
    ("home", "hunt-complete-stake-returned.png", "ACCOUNTABILITY CHALLENGES",
     "Put real money on your goal. Get it back when you finish.",
     "Huntz app: pick a Hunt, stake your own money, post daily proof."),
    ("wake-up-challenge", "hunt-day-streak-grid-stake.png", "WAKE-UP CHALLENGE",
     "A wake-up challenge with real money stakes.",
     "Check in at your wake time. Finish and your stake comes back."),
    ("step-challenge", "hunt-day-streak-grid-stake.png", "STEP CHALLENGE",
     "A daily step challenge you pay to finish.",
     "Hit your step goal every day and recover your stake plus a share."),
    ("workout-challenge", "live-clip-proof-check-in.png", "WORKOUT CHALLENGE",
     "A workout challenge backed by your own stake.",
     "One workout a day, checked against published rules."),
    ("reading-challenge", "discover-hunts-list.jpg", "READING CHALLENGE",
     "A reading challenge with a stake on it.",
     "Read every day, write a short reflection, get your money back."),
    ("group-accountability", "hunt-complete-stake-returned.png", "GROUP ACCOUNTABILITY",
     "Group accountability with a money pot.",
     "Finishers get their stake back plus a share of forfeited stakes."),
]
TPL = """<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="file://{fonts}">
<style>
html,body{{margin:0;width:1200px;height:630px;overflow:hidden}}
body{{background:radial-gradient(120% 85% at 50% -10%,#FBF8F2 0%,#F3EEE5 42%,#EBE4D7 100%);
 font-family:'Figtree',Arial,sans-serif;color:#16130E;position:relative}}
.m{{position:absolute;left:72px;top:60px;font:800 30px 'Figtree';letter-spacing:-.02em}}
.m span{{color:#C24E1F}}
.e{{position:absolute;left:72px;top:176px;font:600 17px 'Figtree';letter-spacing:.2em;color:#6E6759}}
h1{{position:absolute;left:72px;top:214px;width:620px;margin:0;font:600 56px/1.07 'Playfair Display',serif;letter-spacing:-.014em}}
.s{{position:absolute;left:72px;bottom:64px;width:600px;font:500 24px/1.4 'Figtree';color:#4A453C}}
.p{{position:absolute;right:92px;top:44px;width:340px;height:586px;overflow:hidden;border-radius:34px 34px 0 0;
 box-shadow:0 18px 50px rgba(22,19,14,.22),0 0 0 1px rgba(22,19,14,.12)}}
.p img{{display:block;width:400px;position:absolute;left:-30px;top:-{shift}px}}
</style></head><body>
<div class="m">HUNTZ<span>.</span></div><div class="e">{eyebrow}</div>
<h1>{head}</h1><div class="s">{sub}</div>
<div class="p"><img src="file://{img}" alt=""></div></body></html>"""

def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="huntz-cards-"))
    for slug, shot, eyebrow, head, sub in CARDS:
        img = ROOT / "assets/screens" / (S + shot)
        # The screenshots carry a headline in the top third; crop to the phone.
        shift = int(400 * 1170 / 540 * 0.305)
        page = tmp / f"{slug}.html"
        page.write_text(TPL.format(fonts=ROOT / "assets/fonts.css", img=img, shift=shift,
                                   eyebrow=html.escape(eyebrow), head=html.escape(head), sub=html.escape(sub)))
        png = tmp / f"{slug}.png"
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--window-size=1200,630", f"--screenshot={png}", f"file://{page}"],
                       check=True, capture_output=True)
        out = ROOT / f"assets/social/og-{slug}.jpg"
        subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "85", str(png), "--out", str(out)],
                       check=True, capture_output=True)
        print(out.relative_to(ROOT), out.stat().st_size)

if __name__ == "__main__":
    sys.exit(main())
