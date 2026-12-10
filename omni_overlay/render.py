"""Builds the HTML page shown in the overlay. Pure functions, no Qt."""
import html as html_lib
import itertools
import re
from html.parser import HTMLParser

HEIGHT_TITLE_PREFIX = "omni-h:"
_page_ids = itertools.count(1)


def parse_height_title(title):
    """Body height reported by the page via document.title, or None."""
    m = re.fullmatch(re.escape(HEIGHT_TITLE_PREFIX) + r"(\d+):\d+", title or "")
    return int(m.group(1)) if m else None


def _height_reporter():
    """Reports the body's height through document.title whenever it changes
    (images loading, Markdown/MathJax rendering later, ...). The page id keeps
    titles unique, so Qt's titleChanged fires even if two cards are equally tall."""
    page_id = next(_page_ids)
    return ("<script>(function(){var last=-1;function report(){"
            "var h=Math.ceil(document.body.getBoundingClientRect().height);"
            f"if(h!==last){{last=h;document.title='{HEIGHT_TITLE_PREFIX}'+h+':{page_id}';}}}}"
            "new ResizeObserver(report).observe(document.body);"
            "window.addEventListener('load',report);report();})();</script>")

_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
              "source", "track", "wbr"}


def find_answer_divider(card_html):
    """(start, end) of a top-level <hr id=answer> in rendered card HTML, or None.

    Anki's answer side is usually "{{FrontSide}}<hr id=answer>{{Back}}". Only a
    divider outside any open element can be used to split the card without
    breaking the HTML structure.
    """

    class Finder(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.depth, self.found = 0, None

        def handle_starttag(self, tag, attrs):
            if (self.found is None and tag == "hr" and self.depth == 0
                    and dict(attrs).get("id") == "answer"):
                self.found = (self.getpos(), self.get_starttag_text())
            elif tag not in _VOID_TAGS:
                self.depth += 1

        def handle_startendtag(self, tag, attrs):
            if tag == "hr":
                self.handle_starttag(tag, attrs)

        def handle_endtag(self, tag):
            if tag not in _VOID_TAGS:
                self.depth = max(0, self.depth - 1)

    finder = Finder()
    try:
        finder.feed(card_html)
        finder.close()
    except Exception:
        return None
    if not finder.found:
        return None
    (line, col), tag_text = finder.found
    start = sum(len(l) for l in card_html.splitlines(keepends=True)[:line - 1]) + col
    return start, start + len(tag_text)


def mark_front_back(card_html, is_answer):
    """Wrap the front part in .omni-front and the back part in .omni-back so
    their sizes can be set separately."""
    if not is_answer:
        return f'<div class="omni-front">{card_html}</div>'
    divider = find_answer_divider(card_html)
    if not divider:
        return f'<div class="omni-back">{card_html}</div>'
    s, e = divider
    return (f'<div class="omni-front">{card_html[:s]}</div>{card_html[s:e]}'
            f'<div class="omni-back">{card_html[e:]}</div>')


def counts_html(counts, current):
    """'new + learning + review' counter; the current card's queue is underlined."""
    parts = []
    for i, (cls, n) in enumerate(zip(("omni-new", "omni-learn", "omni-review"), counts)):
        text = str(int(n))
        if i == current:
            text = f"<u>{text}</u>"
        parts.append(f"<span class='{cls}'>{text}</span>")
    return "<div class='omni-counts'>" + " + ".join(parts) + "</div>"


def needs_mathjax(text):
    return ("\\(" in text and "\\)" in text) or ("\\[" in text and "\\]" in text)


def _css(front_pct, back_pct, opacity_pct, has_counter):
    f, b = front_pct / 100.0, back_pct / 100.0
    alpha = max(0.0, min(1.0, opacity_pct / 100.0))
    bottom = 26 if has_counter else 12
    return f"""
html {{ background: transparent !important; margin: 0; padding: 0;
       overflow-x: hidden; overflow-y: auto; scrollbar-width: none; }}
html::-webkit-scrollbar {{ display: none; }}
body.omni {{ background: rgba(18, 18, 22, {alpha}) !important; color: #f1f1f3 !important;
            margin: 0 !important; height: auto !important; min-height: 0 !important;
            padding: 12px 14px {bottom}px !important; box-sizing: border-box; position: relative;
            border: 1px solid rgba(255, 255, 255, 0.16); border-radius: 14px; overflow: hidden;
            /* dragging the card moves the window; don't select text instead */
            -webkit-user-select: none; user-select: none; }}
body.omni img {{ max-width: 100%; height: auto; }}
body.omni hr#answer {{ border: 0; border-top: 1px solid rgba(255, 255, 255, 0.18); margin: 10px 0; }}
.omni-front {{ zoom: {f}; }}
.omni-back {{ zoom: {b}; }}
/* Better Markdown draws FRONT/BACK into its own React root; scale each box
   whole so its padding grows with the text (list numbers hang into it). */
body > #root-react .mantine-Stack-root > div:first-child > .mantine-Paper-root {{ zoom: {f}; }}
body > #root-react .mantine-Stack-root > div:not(:first-child) > .mantine-Paper-root {{ zoom: {b}; }}
/* fixed: stays in view when a long card is cut off at max_height */
.omni-counts {{ position: fixed; right: 12px; bottom: 6px; pointer-events: none; z-index: 2147483647;
               text-shadow: 0 1px 2px rgba(0,0,0,.7);
               font: 12px -apple-system, "Segoe UI", Ubuntu, sans-serif; color: rgba(255,255,255,.6); }}
.omni-new {{ color: #74b9ff; }} .omni-learn {{ color: #ff8a80; }} .omni-review {{ color: #69db7c; }}
.omni-status {{ font: 600 20px -apple-system, "Segoe UI", Ubuntu, sans-serif; opacity: .55;
               text-align: center; padding: 18px 0; }}
"""


def build_page(body_html, base_url, *, card_css="", card_classes="", front_pct=100, back_pct=100,
               opacity_pct=88, counter_html=""):
    """Complete page for QWebEngineView.setHtml().

    body_html is the card as Anki renders it (already marked with
    mark_front_back). The note type's CSS and Anki's body classes (card,
    cardN, nightMode) are kept so fonts and template styles apply; the overlay
    then forces its own transparent dark box on top.
    """
    mathjax = ""
    if needs_mathjax(body_html):
        mathjax = ('<script src="/_anki/js/mathjax.js"></script>'
                   '<script src="/_anki/js/vendor/mathjax/tex-chtml-full.js"></script>')
        body_html += ("<script>if (window.MathJax && MathJax.startup) MathJax.startup.promise"
                      ".then(() => MathJax.typesetPromise()).catch(console.error);</script>")
    classes = " ".join(c for c in ("card", card_classes, "nightMode", "night_mode", "omni") if c)
    return (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"<base href='{html_lib.escape(base_url, quote=True)}'>"
        f"<style>{card_css}</style>"
        f"<style>{_css(front_pct, back_pct, opacity_pct, bool(counter_html))}</style>"
        f"{mathjax}</head><body class='{classes}'>{body_html}{counter_html}"
        f"{_height_reporter()}</body></html>"
    )


def status_page(text, base_url, opacity_pct=88):
    return build_page(f"<div class='omni-status'>{html_lib.escape(text)}</div>", base_url,
                      opacity_pct=opacity_pct)
