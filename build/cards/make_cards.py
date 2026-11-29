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
# Screens named MOCK_* below are the full-bleed app-screen renders from build/mocks/make_mocks.py; they
# are shown from the status bar down. The older promo screenshots carry a headline and are cropped to the phone.
CARDS = [
    # slug, screenshot, eyebrow, headline, sub
    ("home", "hunt-complete-stake-returned.png", "ACCOUNTABILITY CHALLENGES",
     "Put real money on your goal. Get it back when you finish.",
     "Huntz app: pick a Hunt, stake your own money, post daily proof."),
    ("wake-up-challenge", "MOCK_wake-up-hunt-today-card.png", "WAKE-UP CHALLENGE",
     "A wake-up challenge with real money stakes.",
     "Check in at your wake time. Finish and your stake comes back."),
    ("step-challenge", "MOCK_step-hunt-today-card.png", "STEP CHALLENGE",
     "A daily step challenge you pay to finish.",
     "Hit your step goal every day and recover your stake plus a share."),
    ("workout-challenge", "MOCK_workout-exercise-check-in.png", "WORKOUT CHALLENGE",
     "A workout challenge backed by your own stake.",
     "One workout a day, checked against published rules."),
    ("reading-challenge", "MOCK_reading-reflection-composer.png", "READING CHALLENGE",
     "A reading challenge with a stake on it.",
     "Read every day, write a short reflection, get your money back."),
    ("group-accountability", "MOCK_group-chat-check-in-cards.png", "GROUP ACCOUNTABILITY",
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
.p{{position:absolute;right:92px;top:{pt}px;width:340px;height:{ph}px;overflow:hidden;border-radius:34px 34px {pb}px {pb}px;
 box-shadow:0 18px 50px rgba(22,19,14,.22),0 0 0 1px rgba(22,19,14,.12)}}
.p img{{display:block;width:{iw}px;position:absolute;left:{il}px;top:-{shift}px}}
</style></head><body>
<div class="m">HUNTZ<span>.</span></div><div class="e">{eyebrow}</div>
<h1>{head}</h1><div class="s">{sub}</div>
<div class="p"><img src="file://{img}" alt=""></div></body></html>"""

def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="huntz-cards-"))
    for slug, shot, eyebrow, head, sub in CARDS:
        mock = shot.startswith("MOCK_")
        img = ROOT / "assets/screens" / (S + shot.removeprefix("MOCK_"))
        # The older screenshots carry a headline in the top third; crop to the phone. A mock is the screen itself.
        shift = 0 if mock else int(400 * 1170 / 540 * 0.305)
        iw, il = (340, 0) if mock else (400, -30)
        pt, ph, pb = 44, 586, 0
        if mock:
            import struct
            w_, h_ = struct.unpack(">II", img.read_bytes()[16:24])
            full = round(340 * h_ / w_)
            if full < 586:  # a cropped mock: show it whole, rounded, centred
                pt, ph, pb = (630 - full) // 2, full, 34
        page = tmp / f"{slug}.html"
        page.write_text(TPL.format(fonts=ROOT / "assets/fonts.css", img=img, shift=shift, iw=iw, il=il, pt=pt, ph=ph, pb=pb,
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
