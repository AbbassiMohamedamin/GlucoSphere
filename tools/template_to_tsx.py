"""Compile the design template's pages into React views.

    python tools/extract_template.py     # unpack the board file
    python tools/template_to_tsx.py      # -> frontend/src/template/*.view.tsx

Markup, inline styles, SVG and per-page CSS are converted mechanically, so the
app looks like the template because it *is* the template. The only differences
are the edits listed in ``tools/template_overlays.py`` (real data in place of
sample text). Each edit must match the template exactly the expected number of
times, so a changed template fails loudly instead of drifting.

The template dialect and what it becomes:

    {{a.b}}                        {v.a.b}, or {a.b} inside a loop over `a`
    <sc-for list="{{xs}}" as="x">  v.xs.map(x => ...)
    <sc-if value="{{f}}">          v.f ? ... : null
    <sc-raw-select>                <select>
    sc-camel-on-click              onClick
    <sc-slot name="x">             {v.x}   (ours: a place to put a component)
    href="Dashboard.dc.html"       <Link to="/dashboard">
"""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "frontend" / ".template-src"
OUT = ROOT / "frontend" / "src" / "template"
sys.path.insert(0, str(ROOT / "tools"))

PAGES = {
    "01": "Landing", "02": "SignIn", "03": "SignUp", "04": "Dashboard",
    "05": "QuestionAlert", "06": "ProfileBot", "07": "Assistant",
    "08": "MedicalReport", "09": "News", "10": "Forums", "11": "Quiz",
    "12": "Game", "13": "Admin",
}
ROUTES = {
    "Main": "/", "SignIn": "/signin", "SignUp": "/signup", "Dashboard": "/dashboard",
    "QuestionAlert": "/question", "ProfileBot": "/profile-bot",
    "Assistant": "/assistant", "MedicalReport": "/report", "News": "/news",
    "Forums": "/forums", "Quiz": "/learn", "Game": "/game", "AdminQuestions": "/admin",
}
TAGS = {"lineargradient": "linearGradient", "clippath": "clipPath",
        "radialgradient": "radialGradient", "sc-raw-select": "select"}
VOID = {"input", "img", "br"}
RENAME = {"class": "className", "for": "htmlFor", "autocomplete": "autoComplete",
          "inputmode": "inputMode", "tabindex": "tabIndex"}
NUMERIC = {"rows", "tabIndex"}
DROP = {"hint-placeholder-count", "hint-placeholder-val"}
EXPR = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")


def camel(name: str) -> str:
    return re.sub(r"-([a-z0-9])", lambda m: m.group(1).upper(), name)


class Node:
    def __init__(self, tag: str, attrs: list[tuple[str, str | None]]):
        self.tag, self.attrs, self.children = tag, attrs, []


class Tree(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", [])
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs)
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].children.append(Node(tag, attrs))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if self.stack[-1].tag != tag:
            raise SystemExit(f"unbalanced </{tag}>, open is <{self.stack[-1].tag}>")
        self.stack.pop()

    def handle_data(self, data):
        self.stack[-1].children.append(data)


class Emitter:
    def __init__(self) -> None:
        self.uses_link = self.uses_fragment = False

    def ref(self, expr: str, scope: tuple[str, ...]) -> str:
        return expr if expr.split(".")[0] in scope else f"v.{expr}"

    def value(self, text: str, scope: tuple[str, ...]) -> str:
        """An attribute or style value as a JS expression."""
        whole = EXPR.fullmatch(text.strip())
        if whole:
            return self.ref(whole.group(1), scope)
        if not EXPR.search(text):
            return json.dumps(text, ensure_ascii=False)
        out, last = "", 0
        for m in EXPR.finditer(text):
            out += text[last:m.start()].replace("`", "\\`").replace("$", "\\$")
            out += "${" + self.ref(m.group(1), scope) + "}"
            last = m.end()
        return "`" + out + text[last:].replace("`", "\\`") + "`"

    def style(self, css: str, scope: tuple[str, ...]) -> str:
        parts = []
        for decl in re.split(r";(?![^(]*\))", css):
            if not decl.strip():
                continue
            key, _, val = decl.partition(":")
            key = key.strip()
            name = json.dumps(key) if key.startswith("--") else camel(key.lstrip("-"))
            if key.startswith("-webkit-"):
                name = "W" + camel(key[1:])[1:]
            parts.append(f"{name}: {self.value(val.strip(), scope)}")
        return "{ " + ", ".join(parts) + " }"

    def attributes(self, node: Node, scope: tuple[str, ...]) -> tuple[str, list[str]]:
        tag, out = TAGS.get(node.tag, node.tag), []
        for name, val in node.attrs:
            if name in DROP:
                continue
            if name.startswith("sc-camel-"):
                name = camel(name[len("sc-camel-"):])
            elif name.startswith(("aria-", "data-")):
                pass
            else:
                name = RENAME.get(name, camel(name))
            if val is None:
                out.append(name)
            elif name == "style":
                out.append(f"style={{{self.style(val, scope)} as CSSProperties}}")
            elif name == "href" and val.endswith(".dc.html"):
                tag, self.uses_link = "Link", True
                out.append(f'to="{ROUTES[val[:-len(".dc.html")]]}"')
            elif name == "href" and EXPR.search(val):
                tag, self.uses_link = "Link", True
                out.append(f"to={{{self.value(val, scope)}}}")
            elif name in NUMERIC:
                out.append(f"{name}={{{val}}}")
            elif EXPR.search(val) or '"' in val:
                out.append(f"{name}={{{self.value(val, scope)}}}")
            else:
                out.append(f'{name}="{val}"')
        return tag, out

    def children(self, node: Node, scope: tuple[str, ...], pad: str) -> str:
        return "".join(self.emit(c, scope, pad) for c in node.children)

    def emit(self, node: Node | str, scope: tuple[str, ...], pad: str) -> str:
        if isinstance(node, str):
            if not node.strip():
                return "" if "\n" in node or not node else f"{pad}{{\" \"}}\n"
            text, out, last = re.sub(r"\s+", " ", node), "", 0
            for m in EXPR.finditer(text):
                before = text[last:m.start()]
                if before:
                    out += "{" + json.dumps(before, ensure_ascii=False) + "}"
                out += "{" + self.ref(m.group(1), scope) + "}"
                last = m.end()
            if text[last:]:
                out += "{" + json.dumps(text[last:], ensure_ascii=False) + "}"
            return f"{pad}{out}\n"

        attrs = dict(node.attrs)
        inner = pad + "  "
        if node.tag == "sc-slot":
            return f"{pad}{{{self.ref(attrs['name'], scope)}}}\n"
        if node.tag == "sc-if":
            cond = self.ref(EXPR.fullmatch(attrs["value"]).group(1), scope)
            return (f"{pad}{{{cond} ? (\n{inner}<>\n"
                    f"{self.children(node, scope, inner + '  ')}{inner}</>\n{pad}) : null}}\n")
        if node.tag == "sc-for":
            self.uses_fragment = True
            items = self.ref(EXPR.fullmatch(attrs["list"]).group(1), scope)
            var = attrs["as"]
            body = self.children(node, (*scope, var), inner + "  ")
            return (f"{pad}{{({items} ?? []).map(({var}: any, index: number) => (\n"
                    f"{inner}<Fragment key={{{var}.key ?? index}}>\n{body}"
                    f"{inner}</Fragment>\n{pad}))}}\n")

        tag, props = self.attributes(node, scope)
        head = " ".join([tag, *props])
        kids = self.children(node, scope, inner)
        if not kids:
            return f"{pad}<{head} />\n"
        return f"{pad}<{head}>\n{kids}{pad}</{tag}>\n"


def page_source(number: str) -> tuple[str, str]:
    path = next(SRC.glob(f"{number}_*.html"))
    text = path.read_text(encoding="utf-8")
    body = text[text.index("</helmet>") + len("</helmet>"):text.index("</x-dc>")]
    css = "\n".join(
        m.group(1).strip()
        for m in re.finditer(r"<style>(.*?)</style>", text, re.S)
        if "@font-face" not in m.group(1)
    )
    return body, css


def overlay(page: str, body: str) -> str:
    from template_overlays import COMMON, OVERLAYS

    for entry in [*COMMON.get(page, []), *OVERLAYS.get(page, [])]:
        if callable(entry):
            body = entry(body)
            continue
        old, new, *count = entry
        expected = count[0] if count else 1
        if isinstance(old, re.Pattern):
            found = len(old.findall(body))
            if not callable(new) and "\\" in new:
                body = old.sub(new, body)
                new = None
            body = body if new is None else old.sub(new if callable(new) else (lambda m, n=new: n), body)
        else:
            found = body.count(old)
            body = body.replace(old, new)
        if found != expected:
            label = old.pattern if isinstance(old, re.Pattern) else old
            raise SystemExit(f"{page}: expected {expected} match(es), found {found}: "
                             f"{label[:110]!r}")
    return body


#: Pages whose template JavaScript runs unchanged (no server data involved).
VERBATIM_LOGIC = {"01": "Landing", "12": "Game"}


def export_logic(number: str, page: str) -> None:
    path = next(SRC.glob(f"{number}_*.html"))
    text = path.read_text(encoding="utf-8")
    js = re.search(r'<script type="text/x-dc"[^>]*>(.*?)</script>', text, re.S).group(1)
    js = js.strip().replace("class Component extends DCLogic", f"export class {page}Logic "
                            "extends DCLogic", 1)
    header = (
        "// GENERATED by tools/template_to_tsx.py: the template's own page logic.\n"
        "// @ts-nocheck\n/* eslint-disable */\n"
        'import { DCLogic } from "./dcLogic";\n\n'
    )
    (OUT / f"{page}.logic.js").write_text(header + js + "\n", encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sheet = []
    for number, page in PAGES.items():
        body, css = page_source(number)
        tree = Tree()
        markup = overlay(page, body).strip()
        if page in ("SignIn", "SignUp", "Assistant"):
            mobile_class = "gs-auth-layout" if page in ("SignIn", "SignUp") else "gs-assistant-layout"
            markup = markup.replace("<div style=", f'<div class="{mobile_class}" style=', 1)
        markup = re.sub(r"minmax\((\d+px), 1fr\)", r"minmax(min(100%, \1), 1fr)", markup)
        tree.feed(markup)
        tree.close()
        emitter = Emitter()
        markup = emitter.children(tree.root, (), "    ")
        react = ["type CSSProperties"]
        if emitter.uses_fragment:
            react.insert(0, "Fragment")
        lines = [
            "// GENERATED by tools/template_to_tsx.py from the design template.",
            "// Do not edit: change tools/template_overlays.py and re-run it.",
            "/* eslint-disable */",
            f'import {{ {", ".join(react)} }} from "react";',
        ]
        if emitter.uses_link:
            lines.append('import { Link } from "react-router-dom";')
        lines += ["", f"export function {page}View({{ v }}: {{ v: any }}) {{",
                  "  return (", markup.rstrip("\n"), "  );", "}", ""]
        (OUT / f"{page}.view.tsx").write_text("\n".join(lines), encoding="utf-8")
        sheet.append(f"export const {page}Css = {json.dumps(css, ensure_ascii=False)};")
        if number in VERBATIM_LOGIC:
            export_logic(number, page)
        print(f"{page:14s} {len(markup):7,d} chars")
    (OUT / "css.ts").write_text(
        "// GENERATED by tools/template_to_tsx.py: each page's own <style> block.\n\n"
        + "\n\n".join(sheet) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
