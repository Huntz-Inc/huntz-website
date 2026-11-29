#!/usr/bin/env python3
"""Render the five page-specific Huntz app screens (assets/screens/huntz-app-*.png).

These are HTML re-creations of real app screens, drawn from the mobile app's own
source (colours, type ramp, radii and copy from packages/ui-tokens and
apps/mobile/src) with a fictional Hunter, because production screens carry real
users' names. Run by hand when a screen changes:
    /opt/homebrew/bin/python3.12 build/mocks/make_mocks.py
Needs headless Google Chrome, sips (macOS) and network access for the font.
Output is committed; nothing here runs at deploy time. Source mapping per screen
is in the SCREENS table at the bottom."""
import html, pathlib, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# packages/ui-tokens/src/index.ts, copied value for value.
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Schibsted+Grotesk:wght@400;500;600;700&display=swap');
:root{--bg:#F5F2ED;--surface:#fff;--sunken:#EFEDE8;--media:#DCD6CB;--ink:#211F1C;--muted:#6F6A62;--accent:#AA5820;
--onfill:#fff;--onfillm:rgba(255,255,255,.8);--positive:#4A6B4E;--danger:#8C2F1F;--accentsoft:#F6EAE1;--positivesoft:#E8EDE7;--outline:#DED9D0}
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:390px;height:844px;overflow:hidden;background:var(--bg)}
body{font-family:'Schibsted Grotesk',-apple-system,sans-serif;color:var(--ink);-webkit-font-smoothing:antialiased;position:relative}
.sb{position:absolute;left:0;right:0;top:0;height:54px;z-index:5}
.sb .t{position:absolute;left:52px;top:18px;font:600 17px/22px -apple-system,'SF Pro Text','Helvetica Neue',sans-serif;letter-spacing:-.2px}
.sb .isl{position:absolute;left:50%;top:11px;width:126px;height:37px;margin-left:-63px;border-radius:20px;background:#000}
.sb .r{position:absolute;right:30px;top:19px;display:flex;gap:6px;align-items:center}
.home{position:absolute;left:50%;bottom:8px;width:134px;height:5px;margin-left:-67px;border-radius:3px;background:var(--ink);z-index:5}
.screen{position:absolute;inset:0;padding:59px 16px 0}
.display{font:700 33px/36.96px 'Schibsted Grotesk'}
.displaySm{font:700 30px/33.6px 'Schibsted Grotesk'}
.title{font:700 20px/25px 'Schibsted Grotesk'}
.titleSm{font:600 15px/20px 'Schibsted Grotesk'}
.body{font:400 16px/23.68px 'Schibsted Grotesk'}
.bodySm{font:400 15px/21.75px 'Schibsted Grotesk'}
.caption{font:500 13px/18px 'Schibsted Grotesk'}
.captionSm{font:500 12px/16px 'Schibsted Grotesk'}
.label{font:700 11px/14px 'Schibsted Grotesk';letter-spacing:1px;text-transform:uppercase}
.buttonSm{font:500 14px/19px 'Schibsted Grotesk'}
.muted{color:var(--muted)}.accent{color:var(--accent)}
.hdr{display:flex;align-items:center;min-height:52px;margin-bottom:12px;gap:12px}
.back{width:44px;height:44px;border-radius:22px;background:#fff;box-shadow:0 6px 16px rgba(33,31,28,.12);display:flex;align-items:center;justify-content:center;flex-shrink:0}
.back i{display:block;width:10px;height:10px;border-left:2px solid var(--ink);border-bottom:2px solid var(--ink);transform:rotate(45deg) translate(1.5px,-1.5px)}
.hdr .side{min-width:44px}
.card{background:#fff;border:1px solid var(--outline);border-radius:16px;padding:16px;margin-bottom:16px;box-shadow:0 4px 12px rgba(33,31,28,.06)}
.card.roomy{padding:24px}
.card .ch{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px}
.card .ct{font:700 18px/23px 'Schibsted Grotesk'}
.today{background:var(--accent);border-radius:18px;padding:16px;margin-bottom:16px;display:flex;flex-direction:column;gap:8px}
.today .h{color:#fff}.today .s{color:var(--onfillm)}
.cta{margin-top:8px;min-height:44px;border-radius:10px;background:#fff;display:flex;align-items:center;justify-content:center;padding:0 16px;color:var(--ink)}
.cta.dim{opacity:.4}
.olink{align-self:center;min-height:44px;display:flex;align-items:center;padding:0 16px;color:#fff}
.pbtn,.sbtn{min-height:56px;border-radius:16px;display:flex;align-items:center;justify-content:center;padding:0 20px;font:600 17px/22px 'Schibsted Grotesk'}
.pbtn{background:var(--ink);color:#fff}.sbtn{background:#fff;border:1.5px solid var(--ink);color:var(--ink)}
.badge{display:inline-block;border-radius:999px;padding:5px 12px;font:700 10px/13px 'Schibsted Grotesk';letter-spacing:.8px;text-transform:uppercase}
.tally{display:flex;gap:4px;margin-bottom:4px}
.cell{flex:1;aspect-ratio:1;max-height:46px;border-radius:8px;display:flex;align-items:center;justify-content:center}
.cell i{display:block;width:3px;height:17px;border-radius:2px}
.done{background:var(--positive)}.done i{background:#fff}
.grace{background:var(--accent)}.grace i{background:#fff}
.tdy{background:#fff;border:2px solid var(--accent)}.tdy i{background:var(--accent)}
.todo{background:#fff;border:1px solid var(--outline)}.todo i{background:var(--outline)}
.legend{display:flex;flex-wrap:wrap;column-gap:16px;row-gap:8px;margin-top:12px}
.legend div{display:flex;align-items:center;gap:8px;font:400 12px/16px 'Schibsted Grotesk';color:var(--muted)}
.legend b{display:block;width:13px;height:13px;border-radius:4px}
.kv{display:flex;justify-content:space-between;align-items:flex-start;padding:10px 0 0;gap:16px;margin-top:6px}
.kv span{font:400 15px/21.75px 'Schibsted Grotesk';color:var(--muted)}.kv strong{font:600 15px/21.75px 'Schibsted Grotesk'}
.money{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:16px}
.money .m{flex:1;min-height:72px;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#fff;border:1px solid var(--outline);border-radius:16px;padding:8px 12px}
.money .m b{font:600 15px/20px 'Schibsted Grotesk'}.money .m span{font:500 12px/16px 'Schibsted Grotesk';color:var(--muted);margin-top:2px}
.note{font:500 13px/18px 'Schibsted Grotesk';color:var(--muted);width:100%}
.pill{display:flex;align-items:center;gap:4px;height:36px;padding:0 12px;border-radius:999px;border:1px solid var(--accent);background:#fff;color:var(--accent);font:600 13px/18px 'Schibsted Grotesk'}
.disc{border-radius:50%;background:var(--media);display:flex;align-items:center;justify-content:center;font-weight:700;color:var(--muted);flex-shrink:0}
.step{display:flex;gap:12px;margin-bottom:12px}
.step .mk{width:24px;text-align:center;font:700 20px/25px 'Schibsted Grotesk'}
.step .b{flex:1}.step .hd{display:flex;justify-content:space-between;align-items:baseline;gap:8px}
.step .tt{font:400 16px/23.68px 'Schibsted Grotesk'}.step .vv{font:400 16px/23.68px 'Schibsted Grotesk';color:var(--accent);text-align:right}
.step .sub{font:400 15px/21.75px 'Schibsted Grotesk';color:var(--muted);margin-top:2px}
"""

def svg(inner, size=24, stroke="#211F1C", sw=2):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{stroke}" stroke-width="{sw}" '
            f'stroke-linecap="round" stroke-linejoin="round">{inner}</svg>')

SHARE = '<path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><polyline points="16 6 12 2 8 6"/><line x1="12" y1="2" x2="12" y2="15"/>'
MESSAGES = '<path d="M14 9a2 2 0 0 1-2 2H6l-4 4V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2z"/><path d="M18 9h2a2 2 0 0 1 2 2v11l-4-4h-6a2 2 0 0 1-2-2v-1"/>'
PLUS = '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>'

STATUS = ('<div class="sb"><div class="t">9:41</div><div class="isl"></div><div class="r">'
  '<svg width="18" height="12" viewBox="0 0 18 12"><rect x="0" y="8" width="3" height="4" rx="1" fill="#211F1C"/><rect x="5" y="5.5" width="3" height="6.5" rx="1" fill="#211F1C"/><rect x="10" y="3" width="3" height="9" rx="1" fill="#211F1C"/><rect x="15" y="0" width="3" height="12" rx="1" fill="#211F1C"/></svg>'
  '<svg width="17" height="12" viewBox="0 0 17 12" fill="none" stroke="#211F1C" stroke-width="1.8" stroke-linecap="round"><path d="M1.5 4.2a10 10 0 0 1 14 0"/><path d="M4 7a6.3 6.3 0 0 1 9 0"/><circle cx="8.5" cy="10" r="1" fill="#211F1C" stroke="none"/></svg>'
  '<svg width="27" height="13" viewBox="0 0 27 13"><rect x=".5" y=".5" width="22" height="12" rx="3.5" fill="none" stroke="#211F1C" opacity=".4"/><rect x="2" y="2" width="19" height="9" rx="2.2" fill="#211F1C"/><path d="M24 4.5v4c.8-.3 1.5-1.1 1.5-2s-.7-1.7-1.5-2z" fill="#211F1C" opacity=".5"/></svg>'
  '</div></div>')

def back(title=None, right=""):
    t = f'<div class="title" style="flex:1">{title}</div>' if title else '<div style="flex:1"></div>'
    return f'<div class="hdr"><div class="side"><div class="back"><i></i></div></div>{t}<div style="flex-shrink:0">{right}</div></div>'

def page(body, time="9:41", home=True):
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>{STATUS.replace('9:41', time)}'
            f'{body}{'<div class="home"></div>' if home else ''}</body></html>')

def tally(states):
    cls = {"done": "done", "grace": "grace", "today": "tdy", "todo": "todo"}
    return '<div class="tally">' + "".join(f'<div class="cell {cls[s]}"><i></i></div>' for s in states) + '</div>'

def legend(present):
    names = [("done", "Done", "done"), ("grace", "Grace", "grace"), ("today", "Today", "tdy"), ("todo", "To go", "todo")]
    return '<div class="legend">' + "".join(f'<div><b class="{c}"></b>{l}</div>' for k, l, c in names if k in present) + '</div>'

def host_row(text):
    return ('<div style="display:flex;align-items:center;gap:4px;margin:4px 0 16px">'
            '<div class="disc" style="width:20px;height:20px;font-size:8px">H</div>'
            f'<div class="bodySm muted" style="margin-top:4px">{text}</div></div>')

# ---- 1. step Hunt: app/(app)/my-hunts/[huntId].tsx + src/steps/DailyStepsTodayCard.tsx -------------
def step_screen():
    states = ["done", "done", "grace", "done", "done", "today", "todo"]
    group = f'<div class="pill">{svg(MESSAGES, 18, "#AA5820", 2.2)}<span>Group</span></div>'
    return page(f'''<div class="screen">
{back(right=group)}
<div class="displaySm" style="margin-top:8px">10k Steps Daily</div>
{host_row("Day 6 of 7 · Hosted by Huntz")}
<div class="today">
  <div class="title h">Steps today: 7,432 of 10,000</div>
  <div class="bodySm s">2,568 to go</div>
  <div class="cta dim buttonSm">Submit today's steps</div>
  <div class="olink buttonSm">Open today's steps</div>
</div>
<div class="card roomy" style="margin-bottom:16px">
  <div class="ch"><div class="ct">Your streak</div>{svg(SHARE, 18)}</div>
  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin:8px 0">
    <div class="titleSm">5 of 7 days · grace used</div><span class="badge" style="background:var(--sunken);color:var(--ink)">Due</span></div>
  {tally(states)}{legend({"done","grace","today","todo"})}
  <div class="kv" style="margin-top:12px"><span>Grace days remaining</span><strong style="color:var(--muted)">0 of 1</strong></div>
</div>
<div class="money">
  <div class="m"><b>$50</b><span>your stake</span></div>
  <div class="m"><b style="color:var(--accent)">+$18</b><span>estimated bonus</span></div>
  <div class="m"><b>$620</b><span>pool</span></div>
  <div class="note">Pool includes your stake. Bonus may change.</div>
</div>
</div>''')

# ---- 2. wake-up Hunt: my-hunts/[huntId].tsx dayStepsCard + src/ui/DayStepsList.tsx + src/evidence/dayParts.ts ----
def day_step(title, detail, state, strong, first=False):
    c = "#fff" if strong else "rgba(255,255,255,.8)"
    bt = "" if first else "border-top:.5px solid rgba(255,255,255,.8);"
    return (f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;padding:8px 0;{bt}">'
            f'<div style="flex:1"><div class="titleSm" style="color:#fff">{title}</div>'
            f'<div class="captionSm" style="color:rgba(255,255,255,.8);margin-top:2px">{detail}</div></div>'
            f'<div class="caption" style="color:{c};text-align:right;max-width:45%">{state}</div></div>')

def wake_screen():
    states = ["done", "done", "grace", "done", "done", "today", "todo"]
    group = f'<div class="pill">{svg(MESSAGES, 18, "#AA5820", 2.2)}<span>Group</span></div>'
    return page(f'''<div class="screen">
{back(right=group)}
<div class="displaySm" style="margin-top:8px">6am Club</div>
{host_row("Day 6 of 7 · Hosted by Huntz")}
<div class="today">
  <div class="title h">Today’s steps</div>
  <div style="margin-top:4px">
  {day_step("1. Wake-up check-in", "By 6:00 AM PST (in 12m)", "Up next", True, True)}
  {day_step("2. Reading reflection", "By 8:00 AM PST (in 2h)", "After your check-in", False)}
  </div>
  <div class="cta buttonSm">Take photo</div>
</div>
<div class="card roomy" style="margin-bottom:16px">
  <div class="ch"><div class="ct">Your streak</div>{svg(SHARE, 18)}</div>
  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin:8px 0">
    <div class="titleSm">5 of 7 days · grace used</div><span class="badge" style="background:var(--sunken);color:var(--ink)">Due</span></div>
  {tally(states)}{legend({"done","grace","today","todo"})}
  <div class="kv" style="margin-top:12px"><span>Grace days remaining</span><strong style="color:var(--muted)">0 of 1</strong></div>
</div>
<div class="money">
  <div class="m"><b>$50</b><span>your stake</span></div>
  <div class="m"><b style="color:var(--accent)">+$18</b><span>estimated bonus</span></div>
  <div class="m"><b>$620</b><span>pool</span></div>
  <div class="note">Pool includes your stake. Bonus may change.</div>
</div>
</div>''', "5:48")

# ---- 3. workout Hunt: app/(app)/evidence/health/[windowId].tsx (exercise check-in, before the session) ----
def workout_screen():
    return page('''<div class="screen" style="padding-left:28px;padding-right:28px">
''' + back() + '''
<div class="display" style="margin-top:16px">Exercise check-in<span class="accent">.</span></div>
<div class="body muted" style="margin:8px 0 16px">Exercise for 30 minutes, then submit your session.</div>
<div class="card">
  <div class="ch"><div class="ct">30 minutes</div></div>
  <div class="bodySm">Ready when you are.</div>
  <div style="display:flex;flex-direction:column;gap:8px;margin-top:12px">
    <div class="pbtn">Start 30-minute session</div>
    <div class="sbtn">Use a photo instead</div>
    <div class="sbtn">Use a short video instead</div>
  </div>
</div>
</div>''', home=False)

# ---- 4. reading Hunt: app/(app)/reading/[participationId]/reflect.tsx ----
REFLECTION = ("Today's chapters were about how small daily habits add up. The author's main idea is that you do not need "
              "motivation if the habit is easy to start, so she suggests a floor of two pages on the worst days. I liked "
              "the example of the baker who still shapes one loaf when he is tired. I want to try the two-page floor tomorrow.")
def reading_screen():
    n = len(REFLECTION)
    assert 120 <= n <= 1200
    return page(f'''<div class="screen">
{back()}
<div class="label accent" style="margin:4px 0 8px">Day 6 of 7 · Closes 11:59 PM PST</div>
<div class="display">Today's reflection<span class="accent">.</span></div>
<div style="border:1.5px solid var(--accent);border-radius:16px;background:#fff;padding:12px 16px;margin:16px 0 24px">
  <div style="font:700 10px/13px 'Schibsted Grotesk';letter-spacing:.8px;color:var(--accent);margin-bottom:4px">TODAY'S PROMPT</div>
  <div class="titleSm">In your own words, what was the main idea of what you read?</div></div>
<div class="label muted" style="margin-bottom:8px">What did you read?</div>
<div style="min-height:148px;border-radius:16px;background:#fff;border:1px solid var(--outline);padding:12px 16px" class="body">{html.escape(REFLECTION)}</div>
<div class="captionSm muted" style="text-align:right;margin-top:8px">{n:,} / 1,200</div>
<div style="margin-top:24px"><div class="pbtn">Submit reflection</div></div>
</div>''')

# ---- 5. group chat: app/(app)/hunt/[huntId]/chat.tsx, src/chat/CheckinCard.tsx, ChatMessageRow.tsx ----
def avatar(letter, size=28):
    return f'<div class="disc" style="width:{size}px;height:{size}px;font-size:{round(size*.4)}px">{letter}</div>'

def checkin_card(title, detail):
    return (f'<div style="margin-top:12px"><div style="background:#fff;border:1px solid var(--outline);border-radius:24px;'
            f'padding:12px 16px;display:flex;flex-direction:column;gap:4px"><div class="titleSm">{title}</div>'
            f'<div class="caption muted">{detail}</div></div></div>')

def bubble(text, mine, first, last, name=None, time=None):
    full, tight = 24, 6
    top = full if first else tight
    bot = tight if last else full
    rad = (f'border-radius:{full}px {top}px {bot}px {full}px' if mine else f'border-radius:{top}px {full}px {full}px {bot}px')
    style = ('background:var(--accent);color:#fff;' if mine else 'background:#fff;border:1px solid var(--outline);') + rad
    av = '' if mine else f'<div style="width:28px;align-self:flex-end">{avatar(name[0]) if first else ""}</div>'
    nm = f'<div class="captionSm muted" style="padding:0 8px;margin-bottom:4px">{name}</div>' if (first and not mine) else ''
    tm = f'<div class="captionSm muted" style="padding:0 8px;margin-top:4px">{time}</div>' if last else ''
    just = 'flex-end' if mine else 'flex-start'
    return (f'<div style="display:flex;gap:8px;align-items:flex-end;justify-content:{just};margin-top:{12 if first else 4}px">{av}'
            f'<div style="max-width:80%;display:flex;flex-direction:column;align-items:{"flex-end" if mine else "flex-start"}">{nm}'
            f'<div class="body" style="padding:8px 16px;{style}">{text}</div>{tm}</div></div>')

def group_screen():
    detail = lambda d, t: f"Day {d} of 7. Workout photo. {t}"
    chat = (
        '<div style="align-self:center;padding:12px 0" class="captionSm muted">Yesterday</div>'
        + checkin_card("Priya checked in", detail(5, "8:15 PM"))
        + '<div style="align-self:center;padding:12px 0" class="captionSm muted">Today</div>'
        + checkin_card("Mara checked in", detail(6, "7:12 AM"))
        + bubble("Day six done. Legs are done too.", False, True, True, "Mara", "7:13 AM")
        + checkin_card("You checked in", detail(6, "8:40 AM"))
        + bubble("Nice. One more day to go, Priya?", False, True, True, "Teo", "8:52 AM")
        + checkin_card("Priya checked in", detail(6, "9:05 AM"))
    )
    menu = '<div style="width:44px;height:44px;display:flex;align-items:center;justify-content:center;gap:3px">' + '<i style="width:4px;height:4px;border-radius:2px;background:var(--ink)"></i>' * 3 + '</div>'
    return page(f'''<div class="screen" style="padding:0">
<div style="position:absolute;left:0;right:0;top:0;padding:59px 16px 8px;background:var(--bg);border-bottom:1px solid var(--outline);display:flex;align-items:center;gap:12px;min-height:111px;z-index:3">
  <div class="back" style="box-shadow:0 6px 16px rgba(33,31,28,.12)"><i></i></div>
  <div style="flex:1"><div class="titleSm">Friends Hunt</div><div class="captionSm muted">4 people</div></div>{menu}</div>
<div style="position:absolute;left:0;right:0;top:111px;bottom:0;display:flex;flex-direction:column;justify-content:flex-end;padding:0 16px 96px">{chat}</div>
<div style="position:absolute;left:0;right:0;bottom:0;padding:8px 16px 34px;background:var(--bg)">
  <div style="display:flex;align-items:center;gap:8px;min-height:52px;border-radius:999px;border:1px solid var(--outline);background:#fff;padding:4px">
    <div style="width:36px;height:36px;display:flex;align-items:center;justify-content:center">{svg(PLUS, 16, "#211F1C", 2)}</div>
    <div class="body" style="flex:1;color:var(--muted)">Message your Hunt</div></div></div>
</div>''')

# Screens whose content ends in the upper part of the frame are cropped to the content plus a margin
# (css px height; the status bar and back button stay at the top).
CROP = {"huntz-app-workout-exercise-check-in.png": 582}

SCREENS = [
    ("huntz-app-step-hunt-today-card.png", step_screen),
    ("huntz-app-wake-up-hunt-today-card.png", wake_screen),
    ("huntz-app-workout-exercise-check-in.png", workout_screen),
    ("huntz-app-reading-reflection-composer.png", reading_screen),
    ("huntz-app-group-chat-check-in-cards.png", group_screen),
]

def render(name, fn, tmp):
    src = tmp / (name + ".html")
    src.write_text(fn())
    out = ROOT / "assets/screens" / name
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
                    f"--window-size=390,{CROP.get(name, 844)}", "--virtual-time-budget=12000", f"--screenshot={out}", f"file://{src}"],
                   check=True, capture_output=True)
    print(out.relative_to(ROOT), out.stat().st_size)

def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="huntz-mocks-"))
    for name, fn in SCREENS:
        render(name, fn, tmp)

if __name__ == "__main__":
    sys.exit(main())
