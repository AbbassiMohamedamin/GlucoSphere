"""The only differences between the app and the design template.

Each entry is ``(old, new)``, ``(old, new, count)`` or a callable taking and
returning the page body. Strings and patterns must match exactly the expected
number of times, so a changed template fails the build instead of drifting.

They do three things: put real data where the template had sample text, fill the
template's own ``[PLACEHOLDER]`` notes, and add ``<sc-slot>`` hooks where a
feature needs a React component (the guide, the risk card, the image scanner).
"""

from __future__ import annotations

import re

S = re.S


def slot(name: str) -> str:
    return f'<sc-slot name="{name}"></sc-slot>'


def wrap_if(cond: str, html: str) -> str:
    return f'<sc-if value="{{{{{cond}}}}}">{html}</sc-if>'


def between(body: str, start: str, end: str, replace) -> str:
    """Rewrite body[start ... end] (inclusive) with ``replace(chunk)``, once."""
    a = body.index(start)
    b = body.index(end, a) + len(end)
    assert body.count(start) >= 1
    return body[:a] + replace(body[a:b]) + body[b:]


def must(chunk: str, old: str, new: str, count: int = 1) -> str:
    found = chunk.count(old)
    if found != count:
        raise SystemExit(f"overlay: expected {count} x {old[:80]!r}, found {found}")
    return chunk.replace(old, new)


HEADER = (re.compile(r"<header style=.*?</header>", S), slot("header"))
BUTTON_RESET = "border: none; cursor: pointer; font: inherit; "

COMMON = {page: [HEADER] for page in (
    "Dashboard", "ProfileBot", "Assistant", "MedicalReport", "News", "Forums",
    "Quiz", "Game", "Admin")}


# --------------------------------------------------------------------------- #
def dashboard_lists(body: str) -> str:
    def loop(chunk: str, href: str, list_name: str) -> str:
        items = re.findall(rf'<a href="{href}" style="display: flex; flex-direction: '
                           rf'column; gap: 4px; padding: 14px 0.*?</a>', chunk, S)
        assert len(items) == 2, (href, len(items))
        first = re.sub(r">[^<>]+</span>\s*<span", ">{{n.title}}</span><span", items[0],
                       count=1)
        first = re.sub(r'(<span style="font-size: 14px; color: #4B5B6E">)[^<]+',
                       r"\1{{n.meta}}", first)
        first = first.replace(f'href="{href}"', 'href="{{n.href}}"')
        loop_html = f'<sc-for list="{{{{{list_name}}}}}" as="n">{first}</sc-for>'
        out = chunk.replace(items[0], loop_html).replace(items[1], "")
        return out

    body = between(body, "Latest news</h2>", "</section>",
                   lambda c: loop(c, "News.dc.html", "news"))
    return between(body, "Forum activity</h2>", "</section>",
                   lambda c: loop(c, "Forums.dc.html", "forum"))


def dashboard_chart(body: str) -> str:
    return between(body, '<svg sc-camel-view-box="0 0 660 230"', "</svg>",
                   lambda _: slot("glucoseChart"))


OVERLAYS: dict[str, list] = {
    "Landing": [
        ("[YOUR ORGANISATION]", "GlucoSphere"),
        ("[CONTACT]", "A screening and education tool, not a medical device"),
    ],
    "SignIn": [
        ('<form style="', '<form sc-camel-on-submit="{{submit}}" sc-camel-no-validate '
                          'style="'),
        ('<input id="si-email"', '<input id="si-email" value="{{email}}" '
                                 'sc-camel-on-change="{{setEmail}}" required'),
        ('<input id="si-pass"', '<input id="si-pass" value="{{password}}" '
                                'sc-camel-on-change="{{setPassword}}" required'),
        ('<a href="#" style="font-size: 14px; font-weight: 600">Forgot password?</a>', ""),
        ('<input type="checkbox" style', '<input type="checkbox" checked="{{keep}}" '
                                         'sc-camel-on-change="{{setKeep}}" style'),
        ('<a href="QuestionAlert.dc.html" class="btn" style="',
         '<button type="submit" class="btn" disabled="{{busy}}" style="' + BUTTON_RESET),
        (">Sign in</a>", ">{{submitLabel}}</button>"),
        ("Log in to continue to your dashboard.</p>\n</div>",
         "Log in to continue to your dashboard.</p>\n</div>" + slot("error")),
        (re.compile(r'(New here\? <a href="SignUp.dc.html"[^>]*>Create an account</a>\s*</p>)'),
         r"\1" + slot("demo")),
    ],
    "SignUp": [
        ('<form style="', '<form sc-camel-on-submit="{{submit}}" sc-camel-no-validate '
                          'style="'),
        ('<input id="su-first"', '<input id="su-first" value="{{f.first_name}}" '
                                 'sc-camel-on-change="{{set.first_name}}" required'),
        ('<input id="su-last"', '<input id="su-last" value="{{f.last_name}}" '
                                'sc-camel-on-change="{{set.last_name}}" required'),
        ('<input id="su-email"', '<input id="su-email" value="{{f.email}}" '
                                 'sc-camel-on-change="{{set.email}}" required'),
        ('<input id="su-pass"', '<input id="su-pass" value="{{f.password}}" '
                                'sc-camel-on-change="{{set.password}}" required'),
        ('<input id="su-pass2"', '<input id="su-pass2" value="{{f.confirm}}" '
                                 'sc-camel-on-change="{{set.confirm}}" required'),
        ('<span id="su-hint" style="font-size: 14px; color: #4B5B6E">',
         '<span id="su-hint" style="font-size: 14px; color: {{hintColor}}">'),
        ('<input type="checkbox" style', '<input type="checkbox" checked="{{f.terms}}" '
                                         'sc-camel-on-change="{{set.terms}}" style'),
        ('<a href="#">terms</a>', "terms"),
        ('<a href="ProfileBot.dc.html" class="btn" style="',
         '<button type="submit" class="btn" disabled="{{busy}}" style="' + BUTTON_RESET),
        (">Create account</a>", ">{{submitLabel}}</button>"),
        ("Next, the profile bot asks a few questions.</p>\n</div>",
         "Next, the profile bot asks a few questions.</p>\n</div>" + slot("error")),
    ],
    "Dashboard": [
        ("Good afternoon, Amira", "{{greeting}}"),
        ("Your day at a glance. Figures on this screen are sample data.",
         "Your day at a glance. Not sure where to start? Follow Continue on the right."),
        (re.compile(r'(<a href="QuestionAlert\.dc\.html" class="btn".*?</a>)', S),
         lambda m: wrap_if("hasNew", m.group(1))),
        ("1 new profile question", "{{newLabel}}"),
        ('>112 <span', '>{{glucoseValue}} <span'),
        ('background: #E3F4F1; font-size: 13px; font-weight: 600; color: #0F766E">In range',
         'background: {{glucosePill.bg}}; font-size: 13px; font-weight: 600; '
         'color: {{glucosePill.fg}}">{{glucosePill.label}}'),
        ('>78%</span>', '>{{tir}}</span>'),
        ("width: 78%;", "width: {{tirWidth}};"),
        (re.compile(r'>4 (<span[^>]*>days</span>)'), r">{{streak}} \1"),
        (re.compile(r'>4 (<span[^>]*>)of 5 questions</span>'),
         r">{{answered}} \1of {{total}} questions</span>"),
        ("width: 80%;", "width: {{completeWidth}};"),
        ('\n\n<div style="display: flex; flex-wrap: wrap; gap: 24px">',
         "\n" + slot("riskCard") + '\n<div style="display: flex; flex-wrap: wrap; gap: 24px">'),
        dashboard_chart,
        ("Target range 70 to 180 mg/dL</span>\n</div>",
         "Target range 70 to 180 mg/dL</span>\n</div>" + slot("addReading")),
        (re.compile(r'(<a href="ProfileBot\.dc\.html" class="row".*?</a>)', S),
         lambda m: wrap_if("hasNew", m.group(1))),
        ("Pairing carbohydrates with fibre or protein slows how fast glucose enters "
         "your blood.", "{{tip}}"),
        dashboard_lists,
        ('<section style="flex: 1 1 300px; display: flex; flex-direction: column; gap: 4px;',
         '<section data-tour="next" style="flex: 1 1 300px; display: flex; flex-direction: column; gap: 4px;'),
    ],
    "QuestionAlert": [
        ("Do you have a family history of diabetes?", "{{question}}"),
        ('<a href="ProfileBot.dc.html" class="btn"',
         '<a href="{{answerHref}}" class="btn"'),
        ('<a href="Dashboard.dc.html" class="btn" style="',
         '<button type="button" class="btn" sc-camel-on-click="{{later}}" style="'
         "cursor: pointer; font: inherit; "),
        (">Remind me later</a>", ">Remind me later</button>"),
    ],
    "ProfileBot": [
        ("Hello Amira.", "Hello {{firstName}}."),
        ("You can change any answer later.",
         "Each answer updates your risk score. Click a saved answer on the right to "
         "change it."),
        ("Predefined questions that build your knowledge base. Select an answer.",
         "Questions that build your profile, most useful first. Select an answer."),
        (re.compile(r"(\{\{t\.a\}\}</div>\s*)</div>\s*</sc-for>", S),
         lambda m: m.group(1) + wrap_if(
             "t.note", '<div style="align-self: flex-start; max-width: 520px; padding: '
             '10px 14px; border-radius: 4px 14px 14px 14px; background: #E8F0FC; '
             'border: 1px solid #B4C9EE; font-size: 14px; line-height: 1.5; '
             'animation: rise .35s both">{{t.note}}</div>') + "</div></sc-for>"),
        (">New from the team</span>", ">{{current.badge}}</span>"),
        (re.compile(r'(<div role="group" aria-label="Answers".*?</div>)', S),
         lambda m: wrap_if("current.isChoice", m.group(1)) + slot("numberInput")),
        (">Start over</button>", ">Back to the dashboard</button>"),
        (re.compile(r'<sc-for list="\{\{thread\}\}" as="t"([^>]*)>(\s*)'
                    r'<div style="display: flex; flex-direction: column; gap: 2px; '
                    r'padding: 12px 0; border-top: 1px solid #E6EBF2; '
                    r'animation: rise \.35s both">(.*?)</div>', S),
         r'<sc-for list="{{facts}}" as="t"\1>\2<button type="button" class="row" '
         r'sc-camel-on-click="{{t.edit}}" title="Change this answer" style="display: '
         r'flex; flex-direction: column; gap: 2px; padding: 12px 0; border: none; '
         r'border-top: 1px solid #E6EBF2; background: none; font: inherit; color: '
         r'inherit; text-align: left; cursor: pointer; width: 100%; animation: rise '
         r'.35s both">\3<span style="font-size: 13px; font-weight: 600; color: '
         r'#1657C4">{{t.hint}}</span></button>'),
    ],
    "Assistant": [
        ("Ask a question or attach an image to check. Answers use your profile.",
         "Ask about living with diabetes, or press Image to check a photo of the back "
         "of your eye.</p>" + slot("controls") + "<p style=\"display: none\">"),
        lambda body: assistant_thread(body),
        ('<form style="display: flex; flex-wrap: wrap; align-items: center; gap: 8px;',
         '<form sc-camel-on-submit="{{send}}" style="display: flex; flex-wrap: wrap; '
         'align-items: center; gap: 8px;'),
        ('aria-label="Attach an image to check"',
         'aria-label="Check a photo of the back of your eye" '
         'sc-camel-on-click="{{pickImage}}" disabled="{{busy}}"'),
        ('<input id="as-q" type="text"', '<input id="as-q" type="text" value="{{draft}}" '
                                         'sc-camel-on-change="{{setDraft}}"'),
        (re.compile(r'<button type="button" class="btn"(.*?)>Send</button>', S),
         r'<button type="submit" class="btn" disabled="{{cantSend}}"\1>Send</button>'),
        lambda body: assistant_aside(body),
    ],
    "MedicalReport": [
        ("[MAX SIZE]", "12 MB"),
        ("[DEFINE WHO CAN ACCESS IT: for example only you and the platform's medical "
         "team.]", "Only you can open it in the app. Clinicians assigned to you see "
                   "your scores, not this document."),
        ('<label class="drop"', '<label class="drop" data-tour="report-drop"'),
        ('<input type="file" accept="application/pdf"',
         '<input type="file" accept="application/pdf" class="sr-only"'),
        *[(f'<input id="{field}"', f'<input id="{field}" value="{{{{f.{key}}}}}" '
                                   f'sc-camel-on-change="{{{{set.{key}}}}}"')
          for field, key in [("mr-date", "report_date"), ("mr-doc", "doctor"),
                             ("mr-year", "diagnosis_year"), ("mr-a1c", "hba1c"),
                             ("mr-fast", "fasting_glucose"), ("mr-bp", "blood_pressure"),
                             ("mr-weight", "weight_kg")]],
        ('<sc-raw-select id="mr-type"', '<sc-raw-select id="mr-type" '
                                        'value="{{f.diabetes_type}}" '
                                        'sc-camel-on-change="{{set.diabetes_type}}"'),
        ('<textarea id="mr-meds"', '<textarea id="mr-meds" value="{{f.medications}}" '
                                   'sc-camel-on-change="{{set.medications}}"'),
        ('<textarea id="mr-notes"', '<textarea id="mr-notes" value="{{f.notes}}" '
                                    'sc-camel-on-change="{{set.notes}}"'),
        (re.compile(r'(<input id="mr-weight".*?</div>\s*</div>)', S),
         lambda m: m.group(1) + slot("moreLabs")),
        (re.compile(r'(<sc-if value="\{\{formSaved\}\}"[^>]*>)'),
         slot("saveError") + r"\1"),
        ("Picked from your report and profile. Example suggestions.",
         "Picked from your report and profile."),
        (re.compile(r'(<aside style="[^"]*">)'), r"\1" + slot("clinical")),
        ("Reading a nutrition label when you count carbs</span>", "{{sug.article}}</span>"),
        ('<a href="News.dc.html" class="row"', '<a href="{{sug.articleHref}}" class="row"'),
        ("Breakfast ideas that keep you steady until noon</span>", "{{sug.topic}}</span>"),
        ('<a href="Forums.dc.html" class="row"', '<a href="{{sug.topicHref}}" class="row"'),
    ],
    "News": [
        ("Articles published by the platform team. Headlines here are template examples.",
         "Articles published by the platform team."),
        lambda body: news_cards(body),
        ("Featured · Research", "Featured · {{featured.cat}}"),
        ("What continuous glucose monitors can and cannot tell you", "{{featured.title}}"),
        ("[ARTICLE SUMMARY: two sentences written by your editorial team.]",
         "{{featured.summary}}"),
        ("[AUTHOR] · [DATE] · 6 min read", "{{featured.meta}}"),
        ("[DATE] · {{a.read}}", "{{a.date}} · {{a.read}}"),
    ],
    "Forums": [
        ("Open a topic to read the conversation and reply. Topics here are template "
         "examples.", "Open a topic to read the conversation and reply. Photos are "
                      "welcome."),
        (">New topic</button>", ">{{newTopicLabel}}</button>"),
        ('<button type="button" class="btn" style="min-height: 48px; padding: 0 22px; '
         'border-radius: 10px; background: #1657C4; color: #FFFFFF; border: none; font: '
         'inherit; font-size: 15px; font-weight: 700; cursor: pointer">{{newTopicLabel}}',
         '<button type="button" class="btn" sc-camel-on-click="{{toggleComposer}}" '
         'style="min-height: 48px; padding: 0 22px; border-radius: 10px; background: '
         '#1657C4; color: #FFFFFF; border: none; font: inherit; font-size: 15px; '
         'font-weight: 700; cursor: pointer">{{newTopicLabel}}'),
        (re.compile(r'(<sc-if value="\{\{listView\}\}"[^>]*>\s*<section[^>]*>)', S),
         r"\1" + slot("composer")),
        (re.compile(r'(<span style="font-size: 14px; color: #4B5B6E">\{\{t\.author\}\} · '
                    r'\{\{t\.cat\}\} · \{\{t\.when\}\}</span>\s*</span>)'),
         r"\1" + wrap_if("t.image", '<img src="{{t.image}}" alt="" loading="lazy" '
                         'style="width: 88px; height: 62px; object-fit: cover; '
                         'border-radius: 10px; flex-shrink: 0">')),
        ('<p style="margin: 0; font-size: 17px; line-height: 1.65">{{cur.body}}</p>',
         '<p style="margin: 0; font-size: 17px; line-height: 1.65; white-space: '
         'pre-line">{{cur.body}}</p>' + wrap_if(
             "cur.image", '<img src="{{cur.image}}" alt="Photo shared with this topic" '
             'style="width: 100%; max-height: 440px; object-fit: cover; border-radius: '
             '12px; animation: rise .5s both">')),
        ('<p style="margin: 0; font-size: 16px; line-height: 1.6">{{p.text}}</p>',
         '<p style="margin: 0; font-size: 16px; line-height: 1.6; white-space: '
         'pre-line">{{p.text}}</p>' + wrap_if(
             "p.image", '<img src="{{p.image}}" alt="Photo shared in this reply" '
             'loading="lazy" style="max-width: 100%; max-height: 320px; object-fit: '
             'cover; border-radius: 10px">')),
        ("Posting as Amira B. Share experience, not medical advice.",
         "Posting as {{me}}. Share experience, not medical advice."),
        (re.compile(r'(<textarea id="fo-reply".*?</textarea>)', S),
         r"\1" + slot("replyPhoto")),
    ],
    "Quiz": [
        ("Learn about diabetes one question at a time.", "{{subtitle}}"),
        # Hearts, combo and points under the progress bar; the topic picker
        # replaces the question card before a round starts.
        (re.compile(r'(<div aria-hidden="true" style="display: flex; gap: 6px">\s*'
                    r'<sc-for list="\{\{steps\}\}".*?</sc-for>\s*</div>)', S),
         lambda m: m.group(1) + slot("hud") + slot("lobby")),
        (re.compile(r'(<sc-if value="\{\{playing\}\}"[^>]*>\s*<section[^>]*>)'),
         lambda m: m.group(1) + slot("banner")),
        # The illustration circle also shows the question's photo.
        ('<div aria-hidden="true" style="width: 120px; height: 120px; border-radius: 50%; '
         'background: {{q.tint}}; display: flex; align-items: center; '
         'justify-content: center; flex-shrink: 0">',
         '<div aria-hidden="true" style="position: relative; width: 150px; height: 150px; '
         'border-radius: 50%; overflow: hidden; background: {{q.tint}}; display: flex; '
         'align-items: center; justify-content: center; flex-shrink: 0">'
         + slot("q.media")),
        ('<span style="font-size: 15px; line-height: 1.55; color: #24364A">{{q.why}}</span>',
         '<span style="font-size: 15px; line-height: 1.55; color: #24364A">{{q.why}}</span>'
         + slot("explain")),
        ("Come back tomorrow to keep your streak.", "{{finishNote}}"),
        (re.compile(r'(Come back tomorrow|\{\{finishNote\}\})(</p>)'),
         lambda m: m.group(1) + m.group(2) + slot("review")),
        (">Play again</button>", ">{{restartLabel}}</button>"),
    ],
    "Game": [
        (re.compile(r"(</section>\s*</div>\s*</main>)"),
         lambda m: m.group(1).replace("</div>", "</div>" + slot("leaderboard"), 1)),
    ],
    "Admin": [
        ("Create, read, update and delete. The same list and form pattern applies to "
         "every tab.", "{{intro}}"),
        (re.compile(r'<nav aria-label="Content types"(.*?)>.*?</nav>', S),
         r'<nav aria-label="Content types"\1><sc-for list="{{tabs}}" as="t">'
         r'<button type="button" class="{{t.cls}}" aria-pressed="{{t.on}}" '
         r'sc-camel-on-click="{{t.pick}}" style="background: none; border-top: none; '
         r'border-left: none; border-right: none; cursor: pointer; font: inherit">'
         r"{{t.name}}</button></sc-for></nav>"),
        (">Profile questions</h2>", ">{{tabTitle}}</h2>"),
        ("{{countLabel}} · user counts are sample data", "{{countLabel}}"),
        ('<div role="table" aria-label="Profile questions"',
         '<div role="table" aria-label="{{tabTitle}}"'),
        (">Question</span>", ">{{cols.a}}</span>"),
        (">Alert popup</span>", ">{{cols.b}}</span>"),
        (">Answered</span>", ">{{cols.c}}</span>"),
        (re.compile(r'(<button type="button" class="sm" sc-camel-on-click="\{\{r\.edit\}\}")'),
         r'<sc-if value="{{r.canEdit}}">\1'),
        (">Edit</button>", ">Edit</button></sc-if>"),
        (">Delete</button>", ">{{r.removeLabel}}</button>"),
        (re.compile(r'(<form sc-camel-on-submit="\{\{save\}\}".*?</form>)', S),
         lambda m: wrap_if("questionTab", admin_form(m.group(1))) + slot("otherForm")),
    ],
}


# --------------------------------------------------------------------------- #
def admin_form(form: str) -> str:
    form = must(form, '<sc-raw-select id="ad-type"',
                '<sc-raw-select id="ad-type" value="{{answerType}}" '
                'sc-camel-on-change="{{setAnswerType}}"')
    form = must(form, '<input id="ad-opts" type="text"',
                '<input id="ad-opts" type="text" value="{{opts}}" '
                'sc-camel-on-change="{{setOpts}}"')
    form = must(form, "<option>Single choice</option>", '<option value="single">Single '
                "choice</option>")
    form = must(form, "<option>Multiple choice</option>", '<option value="multi">Multiple '
                "choice</option>")
    form = must(form, "<option>Number</option>", '<option value="number">Number</option>')
    form = must(form, "<option>Free text</option>", '<option value="text">Free '
                "text</option>")
    return must(form, '<a href="QuestionAlert.dc.html"', '<a href="/question?preview=1"')


def news_cards(body: str) -> str:
    def featured(chunk: str) -> str:
        chunk = must(chunk, '<a href="#" class="lift"', '<a href="{{featured.href}}" '
                     'class="lift"')
        return re.sub(r"(background: #0B1F33\">\s*)(<svg.*?</svg>)",
                      lambda m: m.group(1) + wrap_if(
                          "featured.image", '<img src="{{featured.image}}" alt="" '
                          'style="width: 100%; height: 100%; min-height: 260px; '
                          'object-fit: cover; display: block">')
                      + wrap_if("featured.noImage", m.group(2)), chunk, count=1, flags=S)

    body = between(body, '<a href="#" class="lift" style="display: flex; flex-wrap',
                   "</a>", featured)

    def card(chunk: str) -> str:
        chunk = must(chunk, '<a href="#" class="lift"', '<a href="{{a.href}}" class="lift"')
        return must(chunk, 'background: {{a.tint}}">',
                    'background: {{a.tint}}">' + wrap_if(
                        "a.image", '<img src="{{a.image}}" alt="" loading="lazy" '
                        'style="width: 100%; height: 100%; object-fit: cover">'))

    return between(body, '<sc-for list="{{articles}}"', "</sc-for>", card)


def assistant_thread(body: str) -> str:
    """Turn the template's sample conversation into a loop over real messages."""
    start = body.index('<div style="align-self: flex-end; max-width: 460px; padding: 12px')
    end = body.index("<form style=", start)
    region = body[start:end]
    blocks = re.findall(r'<div style="align-self: flex-end; max-width: 460px; padding: '
                        r'12px 16px.*?</div>|<div style="align-self: flex-start; '
                        r'max-width: 560px; padding: 12px 16px.*?</div>|<div style="'
                        r'align-self: flex-end; max-width: 460px; display: flex.*?</div>'
                        r'|<sc-if value="\{\{detected\}\}".*?</sc-if>|<sc-if value="'
                        r'\{\{clear\}\}".*?</sc-if>', region, S)
    assert len(blocks) == 5, len(blocks)
    user, bot, image, detected, clear = blocks
    user = re.sub(r">What does the HbA1c test measure\?<", ">{{m.text}}<", user)
    bot = re.sub(r"line-height: 1.55\">.*?</div>",
                 'line-height: 1.55; white-space: pre-line">{{m.text}}'
                 + slot("m.after") + "</div>", bot, flags=S)
    image = re.sub(r"<svg.*?</svg>", '<img src="{{m.image}}" alt="The image you '
                   'sent" style="width: 100%; max-width: 220px; aspect-ratio: 1 / 1; '
                   'object-fit: cover; border-radius: 10px; background: #0B2038">',
                   image, count=1, flags=S)
    image = image.replace("Can you check this image for signs of diabetes?", "{{m.text}}")

    def result(block: str, flag: str, sample: str) -> str:
        block = block.replace(f'<sc-if value="{{{{{flag}}}}}"', f'<sc-if value="{{{{m.{flag}}}}}"')
        block = must(block, sample, "{{m.confidence}}")
        block = re.sub(r"width: \d+%; height: 100%", "width: {{m.confidence}}; height: 100%",
                       block)
        block = re.sub(r"(letter-spacing: -0\.01em; color: #[0-9A-F]{6}\">)[^<]+",
                       r"\1{{m.title}}", block)
        return block.replace("</p>\n</div>\n</sc-if>",
                             "</p>" + slot("m.scanExtra") + "\n</div>\n</sc-if>")

    detected = result(detected, "detected", "87% (sample)")
    clear = result(clear, "clear", "91% (sample)")
    loop = ('<sc-for list="{{msgs}}" as="m">'
            + wrap_if("m.isUser", user) + wrap_if("m.isImage", image)
            + wrap_if("m.isBot", bot) + detected + clear + "</sc-for>"
            + slot("typing") + slot("fileInput"))
    return body[:start] + loop + "\n\n" + body[end:]


def assistant_aside(body: str) -> str:
    def known(chunk: str) -> str:
        rows = re.findall(r'<div style="display: flex; flex-direction: column; gap: 2px; '
                          r'padding: 10px 0; border-top: 1px solid #2A4563">.*?</div>',
                          chunk, S)
        assert len(rows) == 3, len(rows)
        row = re.sub(r'(color: #B8C7D9">)[^<]+', r"\1{{k.label}}", rows[0])
        row = re.sub(r'(font-weight: 600">)[^<]+', r"\1{{k.value}}", row)
        chunk = chunk.replace(rows[0], f'<sc-for list="{{{{known}}}}" as="k">{row}</sc-for>')
        return chunk.replace(rows[1], "").replace(rows[2], "")

    body = between(body, "What the assistant knows</h2>", "Update in the profile bot", known)

    def prompts(chunk: str) -> str:
        buttons = re.findall(r'<button type="button" class="opt".*?</button>', chunk, S)
        assert len(buttons) == 3, len(buttons)
        first = buttons[0].replace('class="opt"', 'class="opt" sc-camel-on-click="{{p.ask}}"')
        first = re.sub(r">[^<>]+</button>", ">{{p.text}}</button>", first)
        chunk = chunk.replace(buttons[0], f'<sc-for list="{{{{prompts}}}}" as="p">{first}'
                                          "</sc-for>")
        return chunk.replace(buttons[1], "").replace(buttons[2], "")

    return between(body, "Try asking</h2>", "</aside>", prompts)
