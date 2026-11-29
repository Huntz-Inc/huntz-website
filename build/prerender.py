"""Build-time render of the home page's Claude Design template.

The Claude Design export (build/source/Huntz Landing.dc.html) is a reactive
template: <sc-if>, <sc-for>, {{ expr }} bindings and style-hover/-focus/-active
attributes, evaluated in the browser by the React + dc-runtime bundle. A crawler
that does not run JavaScript reads those markers as text. This module evaluates
the template once, at build time, for the site's live state (App Store mode),
so the shipped HTML is plain, final markup with no markers and no runtime.

What stays dynamic after the render is small and handled by vanilla JS
(build/home.js, inlined by assemble.py): the Android notify form's
idle/busy/error/success states, the FAQ accordion, the challenge rail arrows
and the scroll/motion effects. The form's three states are static elements
marked data-hz="idle|sub|err" that the script shows and hides.
"""
import hashlib
import html as htmllib
import re

# Initial values of the runtime's renderVals() for the live (App Store) state.
# Keep in sync with the Component class in the source (assemble.py patches it).
def initial_state(app_store_url: str) -> dict:
    assert app_store_url, "the pre-render only supports the live App Store state"
    phrases = ["STAKE IT", "PROVE IT DAILY", "100% BACK IF YOU FINISH", "QUITTERS PAY THE FINISHERS"]
    return {
        "appStoreMode": True,
        "appStoreUrl": app_store_url,
        "appStoreLabel": "Download app",
        "ticker": phrases * 12,
        "proofCells": [{"done": d not in (12, 30), "grace": d == 12, "full": d == 30} for d in range(1, 31)],
        "phoneCells": [{"done": d <= 12 and d != 8, "grace": d == 8, "today": d == 13,
                        "ghost": 13 < d < 30, "tally": d == 30} for d in range(1, 31)],
        "notifyBtn": "NOTIFY ME",
        "interest": "", "err1": "",
        "pick0": None, "pick1": None, "pick2": None, "pick3": None, "pick4": None,
    }

# sc-if values that change in the browser: rendered once and toggled by
# build/home.js through the data-hz attribute and `hidden`.
DYNAMIC = {"heroIdle": ("idle", True), "sub1": ("sub", False), "err1": ("err", False)}
EMPTY_TEXT = {"err1": ""}

CTRL = re.compile(r"<(/?)sc-(if|for)\b([^>]*)>")
EXPR = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


def _lookup(ctx: dict, expr: str):
    negate = expr.startswith("!")
    path = expr[1:].strip() if negate else expr
    cur = ctx
    for i, part in enumerate(path.split(".")):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif i == 0 and part in ("true", "false"):
            cur = part == "true"
        else:
            raise KeyError(f"template expression {{{{ {expr} }}}} has no value in the live state")
    return (not cur) if negate else cur


def _attr(attrs: str, name: str) -> str:
    m = re.search(r'\b' + re.escape(name) + r'="([^"]*)"', attrs)
    assert m, f"<sc-*> without {name}: {attrs}"
    return m.group(1)


def _parse(src: str):
    """Tokenise into a tree of ('text', s) and ('if'|'for', attrs, children)."""
    root = []
    stack = [root]
    pos = 0
    names = []
    for m in CTRL.finditer(src):
        if m.start() > pos:
            stack[-1].append(("text", src[pos:m.start()]))
        pos = m.end()
        if m.group(1):
            assert names and names.pop() == m.group(2), "unbalanced sc-if/sc-for"
            stack.pop()
        else:
            node = (m.group(2), m.group(3), [])
            stack[-1].append(node)
            stack.append(node[2])
            names.append(m.group(2))
    assert not names, "unclosed sc-if/sc-for"
    if pos < len(src):
        root.append(("text", src[pos:]))
    return root


def _text(s: str, ctx: dict) -> str:
    def sub(m):
        v = _lookup(ctx, m.group(1))
        if v is None or v is False:
            return ""
        return htmllib.escape(str(v), quote=True)
    return EXPR.sub(sub, s)


def _render(nodes, ctx: dict) -> str:
    out = []
    for node in nodes:
        if node[0] == "text":
            out.append(_text(node[1], ctx))
        elif node[0] == "if":
            expr = EXPR.fullmatch(_attr(node[1], "value").strip()).group(1)
            name = expr.lstrip("!").strip()
            if name in DYNAMIC and not expr.startswith("!"):
                role, initial = DYNAMIC[name]
                inner = _render(node[2], ctx).strip()
                m = re.match(r"<(\w+)", inner)
                assert m, f"dynamic sc-if {name} must hold one element"
                mark = f' data-hz="{role}"' + ("" if initial else " hidden")
                out.append(inner[:m.end()] + mark + inner[m.end():])
            elif _lookup(ctx, expr):
                out.append(_render(node[2], ctx))
        else:
            lst = _lookup(ctx, EXPR.fullmatch(_attr(node[1], "list").strip()).group(1))
            var = _attr(node[1], "as")
            for item in lst:
                out.append(_render(node[2], {**ctx, var: item}))
    return "".join(out)


def _importantify(css: str) -> str:
    decls = [d.strip() for d in css.split(";") if d.strip()]
    return ";".join(d if d.endswith("!important") else d + " !important" for d in decls)


def convert_pseudo(markup: str, rules: dict) -> str:
    """style-hover/-focus/-active="css" -> a generated class plus a stylesheet rule
    (what the runtime did at load time with an inserted rule per distinct value)."""
    def one(m):
        tag = m.group(0)
        found = re.findall(r'\sstyle-(hover|focus|active)="([^"]*)"', tag)
        if not found:
            return tag
        classes = []
        for pseudo, css in found:
            cls = "hzp-" + hashlib.sha1(f"{pseudo}|{css}".encode()).hexdigest()[:8]
            rules.setdefault(cls, f".{cls}:{pseudo}{{{_importantify(css)}}}")
            classes.append(cls)
        tag = re.sub(r'\sstyle-(hover|focus|active)="[^"]*"', "", tag)
        cm = re.search(r'\sclass="([^"]*)"', tag)
        if cm:
            tag = tag.replace(cm.group(0), f' class="{cm.group(1)} {" ".join(classes)}"')
        else:
            tag = re.sub(r"^<(\w+)", lambda t: f'<{t.group(1)} class="{" ".join(classes)}"', tag, count=1)
        return tag
    return re.sub(r"<\w+(?:[^>\"']|\"[^\"]*\"|'[^']*')*>", one, markup)


def to_static(home: str, app_store_url: str, home_js: str, extra=()):
    """Return (static_html, converted_extra). `home` is the fully assembled template page;
    `extra` are other fragments (the Hunt card template) whose style-hover is converted to
    the same shared classes so the page stylesheet covers them."""
    state = initial_state(app_store_url)
    m = re.search(r"<x-dc>\s*<helmet>(.*?)</helmet>(.*?)</x-dc>\s*<script type=\"text/x-dc\".*?</script>", home, re.S)
    assert m, "the x-dc template block was not found"
    helmet, template = m.group(1), m.group(2)
    css = re.search(r"<style>(.*?)</style>", helmet, re.S).group(1)

    template = re.sub(r'\s+hint-placeholder-(?:val|count)="[^"]*"', "", template)
    template = re.sub(r'\s+ref="\{\{ setRoot \}\}"', "", template)
    template = re.sub(r'\s+disabled="\{\{ busy1 \}\}"', "", template)
    template = re.sub(r'\sonClick="\{\{ toggle(\d) \}\}"', r' data-faq-toggle="\1"', template)
    template = re.sub(r'\sonKeyDown="\{\{ faqkey(\d) \}\}"', r' data-faq-key="\1"', template)
    template = re.sub(r'\sonSubmit="\{\{ submitHero \}\}"', " data-hz-form", template)
    template = re.sub(r'\sonClick="\{\{ chPrev \}\}"', "", template)   # wired by id (ch-prev / ch-next)
    template = re.sub(r'\sonClick="\{\{ chNext \}\}"', "", template)
    body = _render(_parse(template), state)

    rules = {}
    body = convert_pseudo(body, rules)
    extra_out = [convert_pseudo(x, rules) for x in extra]
    out = home[:m.start()] + body + "\n<script>" + home_js + "</script>" + home[m.end():]
    out = out.replace("</head>", "<style>" + css + "[data-hz][hidden]{display:none !important}\n" + "".join(rules[k] + "\n" for k in rules) + "</style>\n</head>", 1)
    return out, extra_out
