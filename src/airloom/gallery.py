"""Static result artifacts regenerated after every generation:

- index.html      the gallery: self-refreshing, framework-free, opens via
                  file:// (Tufte-style: cream paper, ink, rust accent) --
                  also mirrored into docs/ (the GitHub Pages root)
- leaderboard.md  top 10 with all metrics
- convergence.png matplotlib fitness-vs-generation plot

The gallery carries a progress chart (every candidate in evaluation order,
best-so-far step line, invalid marks) and per-candidate detail blocks with an
interactive 3D viewer (vanilla canvas, drag to rotate, wheel to zoom) fed by
compact mesh blobs written at build time.
"""
from __future__ import annotations

import html
import json
import math
import time
from pathlib import Path

from .dbstore import Store
from .genome import describe_genome

SITE_URL = "https://alexisrondeau.me/airloom/"


def canonical_html(page: str = "") -> str:
    """The page's own public address, so index.html and / count as one
    page; `page` is the file name, empty for the landing page."""
    return f'<link rel="canonical" href="{SITE_URL}{page}">'


# the last line of every page: the series this project belongs to, with
# a link to its hub, so readers and search engines reach the other loops.
# Self-contained like the ribbon it travels with.
SERIES_HTML = (
    '<p id="series" style="margin:44px auto 36px;padding:0 24px;'
    "text-align:center;font:13.5px 'Palatino','Palatino Linotype',"
    "'Book Antiqua',Georgia,serif;color:#6b6a60\">"
    'One of <a href="https://alexisrondeau.me/autoresearch/" '
    'style="color:#8c2f1f">Alexis Rondeau&rsquo;s autoresearch loops</a>.'
    "</p>")

# diagonal github ribbon, pinned bottom-right over every layer (overlays
# included). Self-contained (style + anchor, literal colors) so every
# generated or static page can embed the same snippet.
GH_RIBBON_HTML = (
    "<style>#gh-ribbon{position:fixed;right:-56px;bottom:36px;z-index:80;"
    "transform:rotate(-45deg);background:#111111;color:#fffff8;"
    'font:600 11px "Palatino","Palatino Linotype","Book Antiqua",Georgia,'
    'serif;font-feature-settings:"smcp" 1;'
    "text-transform:uppercase;letter-spacing:.12em;white-space:nowrap;"
    "padding:7px 64px;text-decoration:none;border:none;"
    "outline:1px solid rgba(255,255,248,.4);outline-offset:-4px;"
    "box-shadow:0 1px 8px rgba(0,0,0,.3)}"
    "#gh-ribbon:hover{background:#8c2f1f;color:#fffff8}"
    "@media(max-width:600px){#gh-ribbon{right:-50px;bottom:24px;"
    "font-size:9px;letter-spacing:.09em;padding:5px 44px}}</style>"
    + SERIES_HTML +
    '<a id="gh-ribbon" href="https://github.com/akaalias/airloom" '
    'target="_blank" rel="noopener">view on GitHub</a>')

TUFTE_TOKENS = """
:root{
  --paper:#fffff8; --ink:#111111; --muted:#6b6a60; --faint:#9b998c;
  --rule:#d9d5c3; --rule-soft:#ece9da; --accent:#8c2f1f;
  --kept:#111111; --disc:#b9b6a6;
  --serif:"Palatino","Palatino Linotype","Book Antiqua","URW Palladio L",Georgia,serif;
  --mono:ui-monospace,"SF Mono",Menlo,monospace;
}
*{box-sizing:border-box}
html{background:var(--paper)}
body{margin:0;background:var(--paper);color:var(--ink);
  font:17px/1.55 var(--serif);font-feature-settings:"onum" 1,"liga" 1;
  -webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration:none;border-bottom:1px solid transparent}
a:hover{border-bottom-color:var(--accent)}
.smallcaps{font-feature-settings:"smcp" 1;text-transform:uppercase;
  letter-spacing:.06em;color:var(--muted)}
"""

NAV_CSS = """
.topnav{display:flex;flex-wrap:wrap;gap:10px 28px;justify-content:center;
  align-items:baseline;border-bottom:1px solid var(--rule);padding:0 0 12px;
  margin:0 0 34px}
@media(max-width:600px){.topnav{gap:8px 16px}}
.topnav .brand{font:italic 14px var(--serif);color:var(--faint)}
.topnav a{font:600 12px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.09em;color:var(--muted);
  border-bottom:2px solid transparent;padding-bottom:3px}
.topnav a:hover{color:var(--ink);border-bottom-color:transparent}
.topnav a.on{color:var(--ink);border-bottom-color:var(--ink)}
"""

_NAV_PAGES = [("index.html", "the result"),
              ("log.html", "research log"),
              ("lineage.html", "family tree"),
              ("glossary.html", "glossary"),
              ("lab-notebook.html", "lab notebook")]


def nav_html(active: str) -> str:
    """Shared top navigation between the three result pages; `active` is
    the label of the current page."""
    links = "".join(
        f'<a href="{href}"{" class=\"on\"" if label == active else ""}>'
        f"{label}</a>" for href, label in _NAV_PAGES)
    return f'<nav class="topnav"><span class="brand">Airloom</span>{links}</nav>'



# viewport-driven image loading: stills ship as data-src and only those
# near the viewport get fetched (1600px lookahead keeps scrolling
# seamless). Native loading=lazy proved unreliable -- Chrome fetches
# the whole page in hidden tabs -- hence the explicit observer. Any
# page embedding candidate cards includes this snippet.
LAZY_IMG_JS = (
    "<script>(function(){"
    'var all=document.querySelectorAll("img[data-src]");'
    "function loadNow(im){im.src=im.dataset.src;"
    'im.removeAttribute("data-src")}'
    'if(!("IntersectionObserver" in window)){'
    "all.forEach(loadNow);return}"
    "var ob=new IntersectionObserver(function(es){"
    "es.forEach(function(en){if(!en.isIntersecting)return;"
    "loadNow(en.target);ob.unobserve(en.target)})},"
    '{rootMargin:"1600px"});'
    "all.forEach(function(im){ob.observe(im)});"
    "})()</script>")

# candidate detail card: the shared component's styles, used
# by the research log (every card) and the landing (champion)
CARD_CSS = """
.num{font-variant-numeric:lining-nums tabular-nums}
img.peek.busy{opacity:.5;cursor:progress} /* mesh payloads loading */
/* generic lazy-load states: any element that fetches its own mesh/
   telemetry off a scroll observer gets one of these -- a spinner while
   in flight, a plain fallback note if a context genuinely can't be had
   (WebGL contexts are a capped, scarce resource on mobile). Self-
   contained (sets its own position:relative), so callers just toggle
   the class on whatever wrapper element makes sense for them. */
@keyframes al-spin{to{transform:rotate(360deg)}}
.al-loading{position:relative}
.al-loading::after{content:"";position:absolute;top:50%;left:50%;
  width:26px;height:26px;margin:-13px 0 0 -13px;
  border:2px solid var(--rule);border-top-color:var(--muted);
  border-radius:50%;animation:al-spin .8s linear infinite;z-index:5}
.al-failed{position:relative}
.al-failed::after{content:"3D unavailable";position:absolute;top:50%;
  left:50%;transform:translate(-50%,-50%);font:11px var(--mono);
  color:var(--faint);white-space:nowrap;z-index:5}
/* detail-card viewer buttons: open the evolution / performance overlays */
.vbtns{display:flex;flex-direction:column;gap:8px;margin-top:10px}
.vbtns button{font:600 11px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.07em;color:var(--muted);
  background:none;border:1px solid var(--rule);border-radius:2px;
  padding:6px 10px;cursor:pointer}
.vbtns button:hover:not(:disabled){color:var(--ink);border-color:var(--ink)}
.vbtns button:disabled{opacity:.35;cursor:default}
/* the full-screen overlay (drag-to-orbit split panes, tab switching)
   isn't a good mobile experience, and opening it can add up to 8 more
   WebGL contexts on top of whatever's already live on the page -- real
   pressure on a small mobile GPU budget. Most of what it offers is
   already on the page as live tiles, so just don't offer the door in. */
@media(max-width:600px){.vbtns{display:none}}
.detail.setter .vbtns button{color:var(--disc);border-color:#3a382f}
.detail.setter .vbtns button:hover:not(:disabled){color:var(--paper);
  border-color:var(--paper)}
.detail.claude:not(.setter){border-top:2px solid #6a4a8a}
.detail.setter.claude{background:#3b2a52;border-top-color:#3b2a52}
.detail.setter.claude table.dt td{border-bottom-color:#54406e}
.detail.setter.claude .dmeta .tlab{border-top-color:#54406e}
.detail.setter.claude .dhead .hash,.detail.setter.claude .parents .lab,
.detail.setter.claude .parents figcaption,.detail.setter.claude table.dt th,
.detail.setter.claude .note .nlab,.detail.setter.claude .viewer .hint,
.detail.setter.claude .nmodel,.detail.setter.claude .lgd{color:#c9b9de}
.detail .chip.claude{background:#6a4a8a;color:var(--paper)}
.detail.setter.claude .chip{background:var(--paper);color:#3b2a52}
.detail.setter.claude .chip.claude{background:#c9b9de;color:#3b2a52}
/* chart legend, same visual language as the lineage page's */
.lgd{display:flex;flex-wrap:wrap;gap:7px 20px;justify-content:center;
  align-items:center;font-size:13.5px;color:var(--muted);
  max-width:1080px;margin:0 auto}
.lgd+.lgd{margin-top:6px}
.lg{position:relative;display:inline-flex;align-items:center;gap:7px;padding:2px 0}
.lg:has(.tip){cursor:help}
.lg:hover{color:var(--ink)}
.lg .sw{display:inline-flex;align-items:center}
.lg .dot{width:9px;height:9px;border-radius:50%;display:inline-block}
.lg .tip{display:none;position:absolute;left:calc(100% + 12px);top:50%;
  transform:translateY(-50%);width:300px;z-index:30;background:var(--paper);
  border:1px solid var(--ink);padding:10px 13px;font-size:13.5px;
  line-height:1.5;color:var(--ink);box-shadow:6px 6px 0 rgba(17,17,17,.07)}
.lg:hover .tip{display:block}
.lg:nth-last-child(-n+2) .tip{left:auto;right:calc(100% + 12px)}
.lg .tip b{font-feature-settings:"smcp" 1;text-transform:uppercase;
  letter-spacing:.05em;font-size:11.5px;color:var(--muted)}
.lg.gl{color:var(--ink);font-weight:700}
/* lazy-loaded stills reserve their box up front (top views are 4:3,
   detail bottom views square) so scrolling and #d- anchor jumps never
   land on a page that is still reflowing; until the observer fills in
   src, the empty img stays invisible instead of a broken-image glyph */
img[data-src]{visibility:hidden}
.detail{border-top:1px solid var(--rule);padding:22px 0 26px;margin:16px 0 0}
.detail .dhead{font:400 21px var(--serif);margin:0 0 14px}
.detail .dhead .hash{font:17px var(--mono);color:var(--muted)}
.detail .dcols{display:flex;gap:26px}
.viewer{width:42%;min-width:300px;position:relative}
.viewer canvas,.viewer img{width:100%;aspect-ratio:4/3;display:block;
  cursor:grab;touch-action:none}
/* static fallback renders are 360px wide: never upscale them past
   natural size or they pixelate */
.viewer img{object-fit:contain;width:100%;aspect-ratio:1/1;cursor:default;
  border-radius:6px}
.viewer .vr{position:relative}
.viewer .hint{position:absolute;left:2px;bottom:2px;font:italic 11.5px var(--serif);
  color:var(--faint);pointer-events:none}
.viewer .lgd{margin-top:10px;font-size:12.5px;gap:4px 14px}
.detail.setter .lgd{color:var(--disc)}
.detail.setter .lg:hover,.detail.setter .lg.gl{color:var(--paper)}
.dmeta{flex:1;min-width:280px}
.dmeta .headline{font-size:17px;margin:4px 0 10px}
.dmeta .headline b{font-size:21px}
.dmeta .tables{display:flex;gap:34px;flex-wrap:wrap;align-items:flex-start}
.dmeta .tables table.dt{width:100%;table-layout:fixed}
/* explicit, matching column widths so "max tilt" (scenario table, col 4)
   and "value" (gene table, col 2) start at the same x: scenario's first
   three columns together equal gene's first column. */
.dmeta .tables table.sc-tbl th:nth-child(1),.dmeta .tables table.sc-tbl td:nth-child(1){width:25%}
.dmeta .tables table.sc-tbl th:nth-child(2),.dmeta .tables table.sc-tbl td:nth-child(2){width:13%}
.dmeta .tables table.sc-tbl th:nth-child(3),.dmeta .tables table.sc-tbl td:nth-child(3){width:21%}
.dmeta .tables table.sc-tbl th:nth-child(4),.dmeta .tables table.sc-tbl td:nth-child(4){width:16%}
.dmeta .tables table.gene-tbl th:nth-child(1),.dmeta .tables table.gene-tbl td:nth-child(1){width:59%}
.dmeta .tables table.gene-tbl th:nth-child(2),.dmeta .tables table.gene-tbl td:nth-child(2){width:16%}
table.dt{border-collapse:collapse;font-size:14px;margin-top:2px}
table.dt td,table.dt th{text-align:left;padding:3px 18px 3px 0;border-bottom:1px solid var(--rule-soft)}
table.dt th{font:600 11px/1.2 var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.06em;color:var(--muted);
  border-bottom:1.5px solid var(--ink)}
table.dt td:nth-child(n+2){font-variant-numeric:lining-nums tabular-nums}
.parents{width:170px;flex-shrink:0}
.parents .lab{font:600 11px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.06em;color:var(--faint);margin-bottom:6px}
.parents figure{margin:0 0 10px}
.parents img{width:100%;mix-blend-mode:multiply;border-radius:6px;
  aspect-ratio:4/3;object-fit:contain}
.parents figcaption{font:12px var(--mono);color:var(--faint)}
/* mobile: the viewer/dmeta/parents row's min-widths (300+280+170px, plus
   gaps) far exceed a phone's viewport and force horizontal scrolling of
   the whole page -- stack them instead, full width, same as .genrow and
   .dcols2 already do at their own breakpoints */
@media(max-width:820px){
  .detail .dcols{flex-direction:column;gap:18px}
  .viewer{width:100%;min-width:0}
  .dmeta{min-width:0}
  .parents{width:100%;display:flex;gap:14px;flex-wrap:wrap}
  .parents figure{flex:1;min-width:140px;margin:0}
}
/* live in-card 3D: the canvas sits exactly over the still and takes
   over interaction; the hint stays readable on top */
.vr .cv3d{position:absolute;inset:0;width:100%;height:100%;z-index:1;
  cursor:grab;touch-action:none;border-radius:6px}
.viewer .hint{z-index:2}
.chip{display:inline-block;font:600 10.5px var(--serif);
  font-feature-settings:"smcp" 1;text-transform:uppercase;
  letter-spacing:.07em;background:var(--ink);color:var(--paper);
  padding:3px 9px;margin-left:10px;vertical-align:2px}
.chip.champ{background:var(--accent)}
table.dt.hd{margin:10px 0 4px}
table.dt.hd b{font-size:17px}
.headline .lab,.note .nlab{font:600 11px var(--serif);
  font-feature-settings:"smcp" 1;text-transform:uppercase;
  letter-spacing:.06em;color:var(--muted)}
.headline .fail{color:var(--accent);font-style:italic}
.note{max-width:660px;font-size:14.5px;line-height:1.55;margin:12px 0}
.note .nlab{display:block;margin-bottom:2px}
.note.res .nlab{color:var(--accent)}
.nmodel{font:italic 12px var(--serif);color:var(--faint);margin-top:8px}
.detail.setter .nmodel{color:var(--disc)}
.dmeta .tlab{font:600 14px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.09em;color:var(--ink);
  margin:24px 0 8px;padding-top:16px;border-top:1px solid var(--rule-soft)}
/* invalid candidates: red diagonal cross over the render */
.card.invalid>a{position:relative;display:block}
.xed{position:relative;display:inline-block;max-width:100%}
.card.invalid>a::after,.xed::after{content:"";position:absolute;inset:0;
  pointer-events:none;background:
  linear-gradient(to top right,transparent calc(50% - 1px),
    rgba(140,47,31,.65) calc(50% - 1px),rgba(140,47,31,.65) calc(50% + 1px),
    transparent calc(50% + 1px)),
  linear-gradient(to bottom right,transparent calc(50% - 1px),
    rgba(140,47,31,.65) calc(50% - 1px),rgba(140,47,31,.65) calc(50% + 1px),
    transparent calc(50% + 1px))}
/* improvement-setter / champion detail rows: inverted, like the grid cards */
.detail.setter{background:var(--ink);color:var(--paper);border-top-color:var(--ink);
  margin:16px -26px 0;padding-left:26px;padding-right:26px;
  border-radius:10px}
.detail.champion{outline:2px solid var(--accent);outline-offset:-1px}
.detail.setter .viewer img,.detail.setter .parents img{mix-blend-mode:normal}
.detail.setter .dhead .hash,.detail.setter .parents .lab,
.detail.setter .parents figcaption,.detail.setter table.dt th,
.detail.setter .note .nlab,
.detail.setter .viewer .hint{color:var(--disc)}
.detail.setter .dmeta .tlab{color:var(--paper)}
.detail.setter table.dt td{border-bottom-color:#3a382f}
.detail.setter table.dt th{border-bottom-color:var(--paper)}
.detail.setter .dmeta .tlab{border-top-color:#3a382f}
.detail.setter .note.res .nlab{color:#d0765b}
.detail.setter .chip{background:var(--paper);color:var(--ink)}
.detail.setter .chip.champ{background:var(--accent);color:var(--paper)}
"""


# the full-screen 3D overlay (all tabs + the flight replay): shared
# between the research log and the landing page
OVERLAY_CSS = """
/* flight tab: HUD over the canvas, screen-space weather streaks, scrub */
.fl-hud{position:absolute;left:26px;top:46px;z-index:4;pointer-events:none;
  font:12px/1.75 var(--mono);color:var(--muted);white-space:pre}
.fl-hud b{color:var(--ink);font-weight:600}
.fl-hud .warn{color:var(--accent);font-weight:700}
.fl-bar{align-items:center;gap:10px}
.fl-bar #fl-speed{width:44px}
#fl-scrub{flex:1;-webkit-appearance:none;appearance:none;height:2px;
  background:var(--rule);outline:none;margin:0;align-self:center}
#fl-scrub::-webkit-slider-thumb{-webkit-appearance:none;width:11px;
  height:11px;border-radius:50%;background:var(--ink);cursor:pointer}
.fl-time{font:11px var(--mono);color:var(--faint);flex:0 0 auto;
  min-width:100px;text-align:right;align-self:center}
/* flight tab: the ancestor split view slides a second synced replay in
   from the right (flex-basis driven per-frame from JS, so the canvases
   resize in lockstep); specificity beats the generic .pane+.pane divider */
.ovl-body .pane+.pane.fl-b{flex:0 0 0%;overflow:hidden;border-left:none}
.ovl-body.fl-split .pane+.pane.fl-b{flex-basis:50%;
  border-left:1px solid var(--rule)}
.fl-b .cap{white-space:nowrap}
#fl-split-btn{margin-left:auto}
/* 3d overlay bar inherits the claude tint */
#ovl.claude .ovl-bar,#ovl.claude .ovl-lgd{background:rgba(106,74,138,.08)}
#ovl.claude.inv .ovl-bar,#ovl.claude.inv .ovl-lgd{background:#3b2a52;
  border-bottom-color:#54406e}
#ovl.claude.inv .ovl-bar .hash .h,#ovl.claude.inv .ovl-tabs button,
#ovl.claude.inv #ovl-close,#ovl.claude.inv .ovl-lgd .lgd{color:#c9b9de}
#ovl.claude.inv .ovl-tabs button:hover:not(:disabled),
#ovl.claude.inv .ovl-tabs button.on{color:var(--paper)}
#ovl.claude.inv .ovl-tabs button.on{border-bottom-color:var(--paper)}
#ovl{position:fixed;inset:0;background:var(--paper);z-index:60;display:none;
  flex-direction:column}
#ovl.open{display:flex}
.ovl-bar{display:flex;align-items:baseline;gap:30px;padding:11px 26px 9px;
  border-bottom:1px solid var(--rule)}
.ovl-bar .hash{font:16px var(--serif);color:var(--ink);white-space:nowrap}
.ovl-bar .hash .h{font:14px var(--mono);color:var(--muted)}
.ovl-bar .hash .num{font-weight:700}
.ovl-tabs{display:flex;gap:22px}
.ovl-tabs button{font:600 12px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.07em;color:var(--muted);
  background:none;border:none;border-bottom:2px solid transparent;
  padding:2px 0 4px;cursor:pointer;white-space:nowrap}
.ovl-tabs button:hover:not(:disabled){color:var(--ink)}
.ovl-tabs button.on{color:var(--ink);border-bottom-color:var(--ink)}
.ovl-tabs button:disabled{opacity:.3;cursor:default}
/* the performance overlay swaps the model tabs for weather-scenario tabs */
#perf-tabs{display:none}
#ovl.perf #perf-tabs{display:flex}
#ovl.perf #evo-tabs{display:none}
/* ...and swaps the part-color legend for the mono two-tone one */
.ovl-lgd .mono-lgd{display:none}
#ovl.perf .ovl-lgd .lgd:not(.mono-lgd){display:none}
#ovl.perf .ovl-lgd .mono-lgd{display:flex}
#ovl-close{margin-left:auto;font:26px/1 var(--serif);background:none;
  border:none;color:var(--muted);cursor:pointer;padding:0 6px}
#ovl-close:hover{color:var(--ink)}
.ovl-lgd{border-bottom:1px solid var(--rule);padding:5px 16px;flex-shrink:0}
.ovl-lgd .lgd{font-size:12.5px}
/* improvement setters / the champion keep their inverted bar in the overlay */
#ovl.inv .ovl-bar,#ovl.inv .ovl-lgd{background:var(--ink);
  border-bottom-color:#3a382f}
#ovl.inv .ovl-bar .hash{color:var(--paper)}
#ovl.inv .ovl-bar .hash .h{color:var(--disc)}
#ovl.inv .ovl-tabs button{color:var(--disc)}
#ovl.inv .ovl-tabs button:hover:not(:disabled){color:var(--paper)}
#ovl.inv .ovl-tabs button.on{color:var(--paper);
  border-bottom-color:var(--paper)}
#ovl.inv #ovl-close{color:var(--disc)}
#ovl.inv #ovl-close:hover{color:var(--paper)}
#ovl.inv .ovl-lgd .lgd{color:var(--disc)}
#ovl.inv .ovl-lgd .lg:hover,#ovl.inv .ovl-lgd .lg.gl{color:var(--paper)}
/* failed/rejected designs: the bar goes rust so a dead branch can never be
   mistaken for a flyer (declared after the claude tint so it wins) */
#ovl.failed .ovl-bar,#ovl.failed .ovl-lgd,
#ovl.claude.failed .ovl-bar,#ovl.claude.failed .ovl-lgd{
  background:var(--accent);border-bottom-color:#6d2418}
#ovl.failed .ovl-bar .hash,#ovl.claude.failed .ovl-bar .hash{color:var(--paper)}
#ovl.failed .ovl-bar .hash .h,#ovl.failed .ovl-tabs button,
#ovl.failed #ovl-close,#ovl.failed .ovl-lgd .lgd,
#ovl.claude.failed .ovl-bar .hash .h,#ovl.claude.failed .ovl-tabs button,
#ovl.claude.failed #ovl-close,#ovl.claude.failed .ovl-lgd .lgd{color:#e8c3b8}
#ovl.failed .ovl-tabs button:hover:not(:disabled),
#ovl.failed .ovl-tabs button.on,#ovl.failed #ovl-close:hover,
#ovl.claude.failed .ovl-tabs button:hover:not(:disabled),
#ovl.claude.failed .ovl-tabs button.on,#ovl.claude.failed #ovl-close:hover{
  color:var(--paper)}
#ovl.failed .ovl-tabs button.on,#ovl.claude.failed .ovl-tabs button.on{
  border-bottom-color:var(--paper)}
#ovl.failed .ovl-lgd .lg:hover,#ovl.failed .ovl-lgd .lg.gl{color:var(--paper)}
.ovl-views{position:absolute;left:26px;bottom:12px;display:flex;gap:2px;z-index:5}
.ovl-views button{font:600 10.5px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.06em;color:var(--muted);
  background:var(--paper);border:1px solid var(--rule);padding:4px 10px;
  cursor:pointer}
.ovl-views button:hover{color:var(--ink);border-color:var(--ink)}
.ovl-body{flex:1;display:none;min-height:0}
.ovl-body.on{display:flex}
.ovl-body .pane{flex:1;display:flex;flex-direction:column;min-width:0}
.ovl-body .pane+.pane{border-left:1px solid var(--rule)}
.ovl-body .pane .cap{font:600 11px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.07em;color:var(--muted);
  padding:10px 18px 0;display:flex;gap:14px;align-items:baseline}
.ovl-body .pane .cap .hash{font:12px var(--mono);color:var(--faint)}
/* lineage-walkthrough stepper */
.ovl-body .cap .wbtn{font:600 10.5px var(--serif);
  font-feature-settings:"smcp" 1;text-transform:uppercase;
  letter-spacing:.06em;color:var(--muted);background:var(--paper);
  border:1px solid var(--rule);padding:3px 12px;cursor:pointer}
.ovl-body .cap .wbtn:hover:not(:disabled){color:var(--ink);
  border-color:var(--ink)}
.ovl-body .cap .wbtn:disabled{opacity:.35;cursor:default}
/* replay timeline: one thumbnail per lineage step, docked above the
   view controls; click to morph there, the play button auto-steps */
.wtl{display:flex;gap:8px;align-items:stretch;flex-shrink:0;
  padding:8px 26px 6px;margin-bottom:44px;border-top:1px solid var(--rule);
  overflow-x:auto}
.wtl .wplay{font:15px/1 var(--serif);width:36px;flex:0 0 auto;
  background:var(--paper);border:1px solid var(--rule);color:var(--muted);
  cursor:pointer}
.wtl .wplay:hover{color:var(--ink);border-color:var(--ink)}
.wthumb{display:block;background:none;border:1px solid var(--rule);
  padding:2px;cursor:pointer;flex:0 0 auto;width:66px}
.wthumb.off{opacity:.4;cursor:default}
.wthumb.off:hover{border-color:var(--rule)}
.wthumb img{width:100%;display:block;mix-blend-mode:multiply;
  border-radius:4px}
.wthumb span{display:block;font:10.5px var(--mono);color:var(--faint);
  text-align:center;margin-top:1px}
.wthumb:hover{border-color:var(--muted)}
.wthumb.on{border:2px solid var(--ink);padding:1px}
.wthumb.on span{color:var(--ink);font-weight:700}
.ovl-body canvas{flex:1;width:100%;min-height:0;cursor:grab;touch-action:none}
.ovl-hint{position:absolute;right:26px;bottom:12px;font:italic 12px var(--serif);
  color:var(--faint);pointer-events:none}
"""

CSS = TUFTE_TOKENS + NAV_CSS + CARD_CSS + OVERLAY_CSS + """
.wrap{max-width:97vw;margin:0 auto;padding:40px 0 96px}
@media(max-width:1100px){.wrap{max-width:none;padding-left:28px;padding-right:28px}}
h1{font-weight:400;font-size:34px;line-height:1.12;letter-spacing:-.01em;
  margin:0 0 6px;text-align:center}
h1 code{font:400 26px var(--mono);color:var(--muted)}
.sub{font-size:15px;color:var(--muted);margin:0 auto 4px;text-align:center}
.sub .updated{color:var(--faint);font-style:italic}
.sub.intro{max-width:820px;margin:12px auto 16px;line-height:1.55}
.inspiration{max-width:820px;margin:14px auto 4px;font-size:14.5px;
  color:var(--muted)}
.inspiration summary{cursor:pointer;text-align:center;list-style:none}
.inspiration summary::-webkit-details-marker{display:none}
.inspiration summary b{font:600 12px var(--serif);
  font-feature-settings:"smcp" 1;text-transform:uppercase;
  letter-spacing:.08em}
.inspiration summary code{font:12.5px var(--mono);color:var(--faint)}
.inspiration pre{white-space:pre-wrap;font:13.5px/1.55 var(--serif);
  border-left:2px solid var(--rule);padding:2px 0 2px 16px;
  margin:10px 0 0;text-align:left}
/* per-generation two-column layout: inputs (left) -> candidates (right) */
.genrow{display:flex;gap:26px;align-items:flex-start}
.genin{flex:0 0 264px;position:sticky;top:12px;font-size:13.5px;
  color:var(--muted);border-right:1px solid var(--rule);
  padding-right:22px;min-width:0}
.genrow .row{flex:1;min-width:0}
@media(max-width:1100px){.genrow{flex-direction:column}
  .genin{position:static;flex:none;border-right:none;padding-right:0;
  border-bottom:1px solid var(--rule);padding-bottom:14px;width:100%}}
.ginlab{font:600 11px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.08em;color:var(--faint);
  margin-bottom:8px}
.badge{display:inline-block;font:600 10.5px var(--serif);
  font-feature-settings:"smcp" 1;text-transform:uppercase;
  letter-spacing:.06em;padding:3px 8px;border:1px solid var(--rule);
  border-radius:2px;color:var(--muted);margin:0 6px 8px 0;line-height:1.5}
.badge.pivot{color:#2e6e63;border-color:#2e6e63}
.badge.claude{color:#6a4a8a;border-color:#b9a6cf}
.board{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));
  gap:4px 40px;margin:2px 0 8px}
.board h3{font:600 11px/1.2 var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.08em;color:var(--faint);
  margin:14px 0 2px}
.board p.note{font-size:12.5px;font-style:italic;line-height:1.65;
  color:var(--faint);margin:6px 0 0}
.board ul{margin:4px 0 0;padding-left:16px}
.board li{font-size:12.5px;line-height:1.6;color:var(--muted)}
.knobs{border-collapse:collapse;width:100%;margin:6px 0 10px}
.knobs td{padding:2.5px 0;border-bottom:1px solid var(--rule);
  font-size:13px}
.knobs td.num{text-align:right;font-feature-settings:"tnum" 1}
.kline{font-size:12.5px;font-style:italic;line-height:1.65;
  color:var(--faint);margin:0 0 12px}
.dround-open{display:block;text-align:left;cursor:pointer;background:none;
  border:none;border-top:1px solid var(--rule);padding:10px 0 0;margin:2px 0 0;
  font:600 11px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.07em;color:#6a4a8a;width:100%}
.dround-open::before{content:"▸ "}
.dround-open:hover{color:#3b2a52}
/* designer-round overlay: prompt (left) | proposals (right) */
.dovl{position:fixed;inset:0;background:rgba(24,18,32,.45);z-index:70;
  display:none;align-items:center;justify-content:center;padding:28px}
.dovl.open{display:flex}
.dbox{background:var(--paper);width:min(1180px,94vw);height:min(780px,90vh);
  display:flex;flex-direction:column;border:1px solid #6a4a8a;
  box-shadow:0 14px 44px rgba(24,18,32,.35)}
.dbar{display:flex;align-items:center;gap:16px;padding:12px 22px;
  border-bottom:1px solid var(--rule);background:rgba(106,74,138,.08);
  flex-shrink:0}
.dbar .t{font:600 12px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.07em;color:#6a4a8a}
.dclose{margin-left:auto;font:24px/1 var(--serif);background:none;
  border:none;color:var(--muted);cursor:pointer;padding:0 4px}
.dclose:hover{color:var(--ink)}
.dcols2{flex:1;display:flex;min-height:0}
.dcols2 section{flex:1;min-width:0;display:flex;flex-direction:column;
  padding:16px 22px 20px}
.dcols2 section+section{border-left:1px solid var(--rule)}
.dcols2 h3{font:600 11px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.08em;color:#6a4a8a;
  margin:0 0 12px}
.dprompt pre{flex:1;overflow-y:auto;white-space:pre-wrap;
  font:12px/1.6 var(--mono);margin:0;border-left:2px solid #b9a6cf;
  padding:2px 0 2px 14px;color:var(--muted)}
.dprops ul{flex:1;overflow-y:auto;margin:0;padding:0;list-style:none;
  font-size:14.5px;line-height:1.55;color:var(--muted)}
.dprops li{margin-bottom:16px;display:flex;gap:14px;align-items:flex-start}
.dprops li.rej{color:#8c2f1f;opacity:.85}
.dprops .pbody{min-width:0}
.dprops .pthumbw{position:relative;flex:none;display:block;width:104px;
  border:1px solid var(--rule);border-radius:4px;background:var(--paper)}
.dprops .pthumb{display:block;width:100%;aspect-ratio:4/3;
  object-fit:contain;mix-blend-mode:multiply;border-radius:4px}
.dprops li.rej .pthumb{opacity:.75}
.dprops li.none{font-style:italic;color:var(--faint)}
.dprops .fate{display:block;font-size:12.5px;font-style:italic;
  color:var(--faint);margin-top:2px}
.dprops .fate.bad{color:#8c2f1f}
@media(max-width:900px){.dcols2{flex-direction:column;overflow-y:auto}
  .dcols2 section{flex:none}.dcols2 section+section{border-left:none;
  border-top:1px solid var(--rule)}.dprompt pre{max-height:300px}}
/* claude-infused generations & candidates: the purple language */
.genrow.claude{background:rgba(106,74,138,.05);border:1px solid
  rgba(106,74,138,.18);padding:16px 18px;margin:0 -19px}
.card.claude{border:1.5px solid #6a4a8a}
.card.setter.claude{background:#3b2a52;border-color:#3b2a52}
.card.setter.claude .hash,.card.setter.claude .agg .unit,
.card.setter.claude table.sc td{color:#c9b9de}
.card.setter.claude table.sc td:last-child{color:var(--paper)}
h2{font:600 13px/1.2 var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.08em;color:var(--muted);
  border-bottom:1px solid var(--rule);padding-bottom:6px;margin:44px 0 14px}
.chart-card{border-top:1px solid var(--rule);padding:14px 0 0;margin-top:14px}
.chart-card svg{width:100%;height:auto;display:block}
.row{display:flex;flex-wrap:wrap;gap:14px}
.card{border:1px solid var(--rule);padding:10px 12px;width:190px;background:var(--paper)}
.card.best{border:1.5px solid var(--ink)}
.card.invalid{color:var(--muted)}
.card.invalid img{opacity:.55}
.card img{width:100%;height:auto;display:block;mix-blend-mode:multiply;
  border-radius:6px;aspect-ratio:4/3;object-fit:contain}
.card .hash{font:12px var(--mono);color:var(--faint);margin-top:4px}
.card .agg{font-size:19px;font-weight:700;margin-top:2px}
.card .agg .unit{font:600 10.5px var(--serif);font-feature-settings:"smcp" 1;
  text-transform:uppercase;letter-spacing:.06em;color:var(--faint)}
.card .fail{color:var(--accent);font-size:13px;font-style:italic;line-height:1.35;margin-top:4px}
table.sc{width:100%;border-collapse:collapse;font-size:12.5px;margin-top:6px}
table.sc td{padding:1px 0;color:var(--muted);border:none}
table.sc td:last-child{text-align:right;color:var(--ink)}
.chart-card svg [data-h]{cursor:pointer}
.chart-card svg circle[data-h]:hover{stroke:#111111;stroke-width:2.5}
.chart-card svg text[data-h]:hover{font-size:16px}
.card.setter{background:var(--ink);border-color:var(--ink);color:var(--paper)}
.card.setter .hash{color:#b9b6a6}
.card.setter .agg .unit{color:#b9b6a6}
.card.setter table.sc td{color:#b9b6a6}
.card.setter table.sc td:last-child{color:var(--paper)}
.card.setter img{mix-blend-mode:normal}
.card.champion{outline:2px solid var(--accent);outline-offset:-1px}
"""

DOVL_JS = r"""
// the overlays are authored inside each generation's sticky sidebar, whose
// stacking context traps their z-index UNDER later sections (thumbnails
// and invalid cross-outs bled through) -- reparent them to <body>
document.querySelectorAll(".dovl").forEach(function(d){
  document.body.appendChild(d)});
function dovlOpen(id){var d=document.getElementById(id);
  if(d){d.classList.add("open");document.body.style.overflow="hidden"}}
function dovlClose(el){
  var d=el.classList&&el.classList.contains("dovl")?el:el.closest(".dovl");
  if(d){d.classList.remove("open");document.body.style.overflow=""}}
document.addEventListener("keydown",function(e){
  if(e.key!=="Escape")return;
  document.querySelectorAll(".dovl.open").forEach(function(d){
    d.classList.remove("open");document.body.style.overflow=""});
});
"""

ENGINE_JS = r"""
(function(){
"use strict";
function b64bytes(s){var b=atob(s),a=new Uint8Array(b.length);
  for(var i=0;i<b.length;i++)a[i]=b.charCodeAt(i);return a}
var VS="attribute vec3 aP;attribute vec3 aN;attribute vec4 aC;"+
  "uniform mat3 uR;uniform vec3 uT;uniform float uS;uniform vec2 uA;"+
  "uniform vec2 uPn;"+
  "varying vec3 vN;varying vec4 vC;"+
  "void main(){vec3 p=uR*(aP-uT);"+
  "gl_Position=vec4(p.x*uS*uA.x+uPn.x,p.y*uS*uA.y+uPn.y,-p.z*0.25,1.0);"+
  "vN=uR*aN;vC=aC;}";
var FS="precision mediump float;varying vec3 vN;varying vec4 vC;"+
  "uniform float uF;"+ // per-model fade for cross-fade transitions
  "void main(){vec3 L=normalize(vec3(0.35,0.48,0.85));"+
  "float d=abs(dot(normalize(vN),L));float s=0.45+0.55*d;"+
  "gl_FragColor=vec4(vC.rgb*s+0.07,vC.a*uF);}";
// CFD streamline ribbons: WebGL clamps line width to 1px, so each
// segment is expanded to a screen-space quad in the shader; the
// traveling ripple is computed here too, so animation costs no
// per-frame uploads at all (phase is a uniform)
var FLOW_VS="attribute vec3 aP;attribute vec3 aQ;attribute vec2 aE;"+
  "attribute vec3 aF;attribute vec3 aC2;"+ // aF=(arc len,line len,speed
                                           // factor); aC2=local-speed color
  "uniform mat3 uR;uniform vec3 uT;uniform float uS;uniform vec2 uA;"+
  "uniform vec2 uPn;uniform vec2 uVP;uniform float uW;"+
  "uniform float uPh;uniform float uAl;uniform float uPer;"+
  "varying float vA;varying float vW;varying vec3 vCol2;"+
  "void main(){"+
  "vec3 p=uR*(aP-uT);vec3 q=uR*(aQ-uT);"+
  "vec2 sp=vec2(p.x*uS*uA.x+uPn.x,p.y*uS*uA.y+uPn.y);"+
  "vec2 sq=vec2(q.x*uS*uA.x+uPn.x,q.y*uS*uA.y+uPn.y);"+
  "vec2 d=(sq-sp)*uVP;float L=max(length(d),0.0001);"+
  "vec2 n=vec2(-d.y,d.x)/L;"+
  "vec2 base=mix(sp,sq,aE.x);float z=mix(p.z,q.z,aE.x);"+
  "vec2 off=n*aE.y*uW*2.0/uVP;"+
  "gl_Position=vec4(base+off,-z*0.25,1.0);"+
  "float ph=fract(aF.x/uPer-uPh);"+
  "vW=0.5+0.5*cos(ph*6.2832);"+
  "float t=aF.x/aF.y;"+
  "float env=clamp(min(t/0.12,(1.0-t)/0.12),0.0,1.0);"+
  "vA=uAl*env*aF.z;vCol2=aC2;}";
var FLOW_FS="precision mediump float;"+
  "varying float vA;varying float vW;varying vec3 vCol2;"+
  // base hue is the LOCAL velocity magnitude (sequential viridis,
  // dark purple slow -> yellow fast, baked per-vertex in buildRibbon);
  // the traveling shimmer modulates brightness on top of that, instead
  // of replacing it with a fixed light/dark pair
  "void main(){gl_FragColor=vec4(vCol2*(0.65+0.35*vW),vA);}";

// default camera: nose-side three-quarter view (the FPV camera faces the
// viewer); the pre-flip back view was DEF_YAW=-0.9
var DEF_YAW=Math.PI-0.9,DEF_PITCH=0.8;
// hover parallax: until the user's first real drag, a hovered canvas
// leans a few degrees toward the cursor -- a wordless hint that the
// view is live 3D. One drag anywhere retires the effect for the page.
var PARALLAX=!(window.matchMedia&&
  matchMedia("(prefers-reduced-motion: reduce)").matches);
var blobCache={};
// ---- on-demand mesh loading: payloads live in per-candidate
// frames/gen_XXXX/<hash>.mesh.js files (JSONP-style: they call
// airloomBlob(id, data)). <script src> injection works over BOTH file://
// (where fetch() is CORS-blocked) and GitHub Pages, so index.html stays
// small no matter how long the run gets.
var BLOBS={},BLOB_PENDING={};
var bsEl=document.getElementById("blob-src");
var BLOB_SRC=bsEl?JSON.parse(bsEl.textContent):{};
window.airloomBlob=function(id,data){
  BLOBS[id]=data;
  (BLOB_PENDING[id]||[]).forEach(function(r){r()});
  delete BLOB_PENDING[id];
};
function blobAvailable(id){ // known payload: loaded, lazy-loadable or inline
  return !!(id&&(BLOBS[id]||BLOB_SRC[id]||document.getElementById(id)));
}
function ensureBlobs(ids){ // resolve when every needed payload has arrived
  var need=[];
  ids.forEach(function(id){
    if(!id||BLOBS[id]||document.getElementById(id)||!BLOB_SRC[id])return;
    if(need.indexOf(id)<0)need.push(id);
  });
  return Promise.all(need.map(function(id){
    return new Promise(function(res){
      if(BLOB_PENDING[id]){BLOB_PENDING[id].push(res);return}
      BLOB_PENDING[id]=[res];
      var s=document.createElement("script");
      s.src=BLOB_SRC[id];
      s.onerror=function(){ // missing file: resolve anyway, viewer shows
        (BLOB_PENDING[id]||[]).forEach(function(r){r()}); // what it has
        delete BLOB_PENDING[id];
      };
      document.head.appendChild(s);
    });
  }));
}
// ---- flight telemetry loading: same JSONP pattern as the mesh payloads
var FLIGHTS={},FLIGHT_PENDING={};
var fsEl=document.getElementById("flight-src");
var FLIGHT_SRC=fsEl?JSON.parse(fsEl.textContent):{};
window.airloomFlight=function(h,scen,data){
  var k=h+"|"+scen;
  FLIGHTS[k]=data;
  (FLIGHT_PENDING[k]||[]).forEach(function(r){r()});
  delete FLIGHT_PENDING[k];
};
function ensureFlight(h,scen){
  var k=h+"|"+scen,src=(FLIGHT_SRC[h]||{})[scen];
  if(FLIGHTS[k]||!src)return Promise.resolve();
  return new Promise(function(res){
    if(FLIGHT_PENDING[k]){FLIGHT_PENDING[k].push(res);return}
    FLIGHT_PENDING[k]=[res];
    var s=document.createElement("script");
    s.src=src;
    s.onerror=function(){
      (FLIGHT_PENDING[k]||[]).forEach(function(r){r()});
      delete FLIGHT_PENDING[k];
    };
    document.head.appendChild(s);
  });
}
// ---- CFD streamline payloads: same JSONP pattern as the flights.
// <hash>.<scen>.flow.js carries real OpenFOAM RANS streamlines in BODY
// coordinates; where none exists the viewer falls back to its analytic
// field.
var FLOWS={},FLOW_PENDING={};
var flsEl=document.getElementById("flow-src");
var FLOWLINE_SRC=flsEl?JSON.parse(flsEl.textContent):{};
window.airloomFlow=function(h,scen,data){
  var k=h+"|"+scen;
  FLOWS[k]=data;
  (FLOW_PENDING[k]||[]).forEach(function(r){r()});
  delete FLOW_PENDING[k];
};
function ensureFlowLines(h,scen){ // resolves with the payload or null
  var k=h+"|"+scen,src=(FLOWLINE_SRC[h]||{})[scen];
  if(FLOWS[k]||!src)return Promise.resolve(FLOWS[k]||null);
  return new Promise(function(res){
    var done=function(){res(FLOWS[k]||null)};
    if(FLOW_PENDING[k]){FLOW_PENDING[k].push(done);return}
    FLOW_PENDING[k]=[done];
    var s=document.createElement("script");
    s.src=src;
    s.onerror=function(){
      (FLOW_PENDING[k]||[]).forEach(function(r){r()});
      delete FLOW_PENDING[k];
    };
    document.head.appendChild(s);
  });
}
// ---- surface-pressure (Pa) payloads: same JSONP pattern as the flow
// lines, but kept in a fully separate namespace/data-attribute so the
// pressure tiles never share state with the streamline viewer instances
var PRESSURES={},PRESSURE_PENDING={};
var psEl=document.getElementById("pressure-src");
var PRESSURE_SRC=psEl?JSON.parse(psEl.textContent):{};
window.airloomPressure=function(h,scen,data){
  var k=h+"|"+scen;
  PRESSURES[k]=data;
  (PRESSURE_PENDING[k]||[]).forEach(function(r){r()});
  delete PRESSURE_PENDING[k];
};
function ensurePressure(h,scen){ // resolves with the payload or null
  var k=h+"|"+scen,src=(PRESSURE_SRC[h]||{})[scen];
  if(PRESSURES[k]||!src)return Promise.resolve(PRESSURES[k]||null);
  return new Promise(function(res){
    var done=function(){res(PRESSURES[k]||null)};
    if(PRESSURE_PENDING[k]){PRESSURE_PENDING[k].push(done);return}
    PRESSURE_PENDING[k]=[done];
    var s=document.createElement("script");
    s.src=src;
    s.onerror=function(){
      (PRESSURE_PENDING[k]||[]).forEach(function(r){r()});
      delete PRESSURE_PENDING[k];
    };
    document.head.appendChild(s);
  });
}
// diverging pressure colormap (deep blue = suction/low pressure, near-white =
// freestream, deep red = stagnation/high pressure) -- the common CFD
// pressure-plot convention
function cpColor(t){
  t=Math.max(0,Math.min(1,t));
  var c0=[0.10,0.25,0.65],c1=[0.95,0.95,0.92],c2=[0.75,0.08,0.08];
  var a=t<0.5?c0:c1,b=t<0.5?c1:c2,f=t<0.5?t/0.5:(t-0.5)/0.5;
  return [a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f,a[2]+(b[2]-a[2])*f];
}
// sequential viridis-style colormap for velocity magnitude -- unlike
// pressure, speed has no meaningful zero-crossing to diverge around (it's
// always >= 0), so a perceptually-uniform sequential map is the standard
// CFD convention here rather than the diverging blue-white-red scheme
// pressure uses (5-stop approximation of matplotlib's viridis)
function speedColor(t){
  t=Math.max(0,Math.min(1,t));
  var stops=[[0.267,0.005,0.329],[0.253,0.265,0.530],
            [0.164,0.471,0.558],[0.135,0.659,0.518],
            [0.993,0.906,0.144]];
  var n=stops.length-1,f=t*n,i=Math.min(n-1,Math.floor(f)),frac=f-i;
  var a=stops[i],b=stops[i+1];
  return [a[0]+(b[0]-a[0])*frac,a[1]+(b[1]-a[1])*frac,
         a[2]+(b[2]-a[2])*frac];
}
// per-vertex color buffer from a face-order-aligned pressure array: d2.list
// maps each opacity-sorted draw slot k back to its ORIGINAL face index
// (the same order cfd.py's _mesh_face_centroids/extract_pressure_sweep
// used), since decodeBlob re-sorts faces by opacity for the draw call
function cpColorBuffer(d2,cpArr,lo,hi){
  var nf=d2.nf,list=d2.list,C=new Float32Array(nf*12),span=(hi-lo)||1;
  for(var k=0;k<nf;k++){
    var of=list[k],col=cpColor((cpArr[of]-lo)/span);
    for(var vtx=0;vtx<3;vtx++){
      var co=12*k+4*vtx;
      C[co]=col[0];C[co+1]=col[1];C[co+2]=col[2];C[co+3]=1.0;
    }
  }
  return C;
}
function decodeBlob(id){
  if(blobCache[id])return blobCache[id];
  var d=BLOBS[id];
  if(!d){ // inline <script type=application/json> fallback (old pages)
    var el=document.getElementById(id);
    if(!el)return null;
    d=JSON.parse(el.textContent);
  }
  var V=new Float32Array(b64bytes(d.v).buffer);
  var F=d.i==="u16"?new Uint16Array(b64bytes(d.f).buffer)
                   :new Uint32Array(b64bytes(d.f).buffer);
  var nf=F.length/3;
  var FC=d.fc?new Uint8Array(b64bytes(d.fc)):new Uint8Array(nf);
  var PAL=d.p&&d.p.length?d.p:[[138,151,168,1]];
  var opaque=[],trans=[];
  for(var f=0;f<nf;f++)((PAL[FC[f]]||PAL[0])[3]<0.999?trans:opaque).push(f);
  var list=opaque.concat(trans),nOpq=opaque.length;
  var P=new Float32Array(nf*9),N=new Float32Array(nf*9),C=new Float32Array(nf*12);
  // two-tone mono companion (the wind-tunnel look): evolved parts a
  // shade darker than the fixed kit, translucency preserved
  var M=d.pn?new Float32Array(nf*12):null;
  for(var k=0;k<nf;k++){
    var f2=list[k],a=F[3*f2],b=F[3*f2+1],c=F[3*f2+2];
    var pc=PAL[FC[f2]]||PAL[0];
    var evPart=d.pn&&(d.pn[FC[f2]]==="deck"||d.pn[FC[f2]]==="arms");
    var e1x=V[3*b]-V[3*a],e1y=V[3*b+1]-V[3*a+1],e1z=V[3*b+2]-V[3*a+2];
    var e2x=V[3*c]-V[3*a],e2y=V[3*c+1]-V[3*a+1],e2z=V[3*c+2]-V[3*a+2];
    var nx=e1y*e2z-e1z*e2y,ny=e1z*e2x-e1x*e2z,nz=e1x*e2y-e1y*e2x;
    var idx=[a,b,c];
    for(var v=0;v<3;v++){
      var o=9*k+3*v,vi=idx[v];
      P[o]=V[3*vi];P[o+1]=V[3*vi+1];P[o+2]=V[3*vi+2];
      N[o]=nx;N[o+1]=ny;N[o+2]=nz;
      var co=12*k+4*v;
      C[co]=pc[0]/255;C[co+1]=pc[1]/255;C[co+2]=pc[2]/255;C[co+3]=pc[3];
      if(M){
        M[co]=evPart?0.40:0.74;M[co+1]=evPart?0.39:0.73;
        M[co+2]=evPart?0.36:0.70;M[co+3]=pc[3];
      }
    }
  }
  var entry={P:P,N:N,C:C,M:M,nf:nf,nOpq:nOpq,c:d.c,r:d.r||0.3,ev:null,
             list:list};
  // projected extents at the default yaw (pitch folded in at draw time)
  // -> lets each viewer start zoomed to fit regardless of model size
  var cyw=Math.cos(DEF_YAW),syw=Math.sin(DEF_YAW),mx=0,my=0,mz=0;
  for(var vi=0;vi<V.length;vi+=3){
    var X=V[vi]-d.c[0],Y=V[vi+1]-d.c[1],Z=V[vi+2]-d.c[2];
    var qx=Math.abs(cyw*X+syw*Y),qy=Math.abs(cyw*Y-syw*X),qz=Math.abs(Z);
    if(qx>mx)mx=qx;if(qy>my)my=qy;if(qz>mz)mz=qz;
  }
  entry.mx=mx;entry.my=my;entry.mz=mz;
  if(d.pn){ // evolved-parts subset (deck + arms) for the diff view
    var evIdx={};
    d.pn.forEach(function(nm,i){if(nm==="deck"||nm==="arms")evIdx[i]=1});
    var keep=[];
    for(var f4=0;f4<nf;f4++)if(evIdx[FC[f4]])keep.push(f4);
    if(keep.length){
      var Pe=new Float32Array(keep.length*9),Ne=new Float32Array(keep.length*9),
          Ce=new Float32Array(keep.length*12),Cg=new Float32Array(keep.length*12);
      for(var k2=0;k2<keep.length;k2++){
        var ff=keep[k2],aa=F[3*ff],bb=F[3*ff+1],cc=F[3*ff+2];
        var pc2=PAL[FC[ff]]||PAL[0];
        var g1x=V[3*bb]-V[3*aa],g1y=V[3*bb+1]-V[3*aa+1],g1z=V[3*bb+2]-V[3*aa+2];
        var g2x=V[3*cc]-V[3*aa],g2y=V[3*cc+1]-V[3*aa+1],g2z=V[3*cc+2]-V[3*aa+2];
        var mx=g1y*g2z-g1z*g2y,my=g1z*g2x-g1x*g2z,mz=g1x*g2y-g1y*g2x;
        var ind=[aa,bb,cc];
        for(var v2=0;v2<3;v2++){
          var o2=9*k2+3*v2,vj=ind[v2];
          Pe[o2]=V[3*vj];Pe[o2+1]=V[3*vj+1];Pe[o2+2]=V[3*vj+2];
          Ne[o2]=mx;Ne[o2+1]=my;Ne[o2+2]=mz;
          var co2=12*k2+4*v2;
          Ce[co2]=pc2[0]/255;Ce[co2+1]=pc2[1]/255;Ce[co2+2]=pc2[2]/255;Ce[co2+3]=1.0;
          Cg[co2]=0.44;Cg[co2+1]=0.43;Cg[co2+2]=0.40;Cg[co2+3]=0.40;
        }
      }
      entry.ev={P:Pe,N:Ne,Ce:Ce,Cg:Cg,nf:keep.length};
      // subset extents -> the diff view fits to deck+arms, not the props
      var ex2=0,ey2=0,ez2=0;
      for(var pi=0;pi<Pe.length;pi+=3){
        var X2=Pe[pi]-d.c[0],Y2=Pe[pi+1]-d.c[1],Z2=Pe[pi+2]-d.c[2];
        var ax=Math.abs(cyw*X2+syw*Y2),ay=Math.abs(cyw*Y2-syw*X2),
            az=Math.abs(Z2);
        if(ax>ex2)ex2=ax;if(ay>ey2)ey2=ay;if(az>ez2)ez2=az;
      }
      entry.ev.mx=ex2;entry.ev.my=ey2;entry.ev.mz=ez2;
    }
  }
  blobCache[id]=entry;
  return entry;
}

// one GL viewer per canvas, created once; loadBlob swaps model data;
// several viewers may share one state -> they rotate/zoom in sync
// zoom is relative to a per-viewer fit factor, so 1.0 = model fills the
// canvas (with a small margin) at the state's base pitch
function makeState(basePitch){
  var bp=(basePitch===undefined?DEF_PITCH:basePitch);
  var st={yaw:DEF_YAW,pitch:bp,zoom:1.0,panX:0,panY:0,basePitch:bp,viewers:[]};
  st.redraw=function(){st.viewers.forEach(function(v){v.draw()})};
  st.reset=function(){st.yaw=DEF_YAW;st.pitch=st.basePitch;st.zoom=1.0;
    st.panX=0;st.panY=0;st.redraw()};
  return st;
}
function makeViewer(canvas,state,opts){
  opts=opts||{};
  // antialiasing roughly doubles a context's GPU memory footprint; on a
  // page that can have a dozen small tiles live at once, that's real
  // budget on a constrained mobile GPU for a difference invisible at
  // tile size. Callers with many simultaneous small viewers turn it off.
  var aa=opts.antialias!==false;
  var gl=canvas.getContext("webgl",{antialias:aa,alpha:false})
       ||canvas.getContext("experimental-webgl",{antialias:aa,alpha:false});
  if(!gl)return null;
  // a context can be silently evicted by the OS/driver well AFTER
  // creation (GPU memory pressure, backgrounding, another context
  // stealing the budget) -- without this listener the browser's default
  // behavior on some mobile builds is to paint the canvas as a broken-
  // resource glyph instead of just going blank. preventDefault() opts
  // into recovery semantics; onLost lets the caller show its own
  // fallback and stop touching this (now-dead) view.
  var contextLost=false;
  canvas.addEventListener("webglcontextlost",function(ev){
    ev.preventDefault();
    contextLost=true;
    if(opts.onLost)opts.onLost();
  },false);
  function shader(type,src){var sh=gl.createShader(type);
    gl.shaderSource(sh,src);gl.compileShader(sh);return sh}
  var prog=gl.createProgram();
  gl.attachShader(prog,shader(gl.VERTEX_SHADER,VS));
  gl.attachShader(prog,shader(gl.FRAGMENT_SHADER,FS));
  gl.linkProgram(prog);gl.useProgram(prog);
  // second program: the CFD streamline ribbons
  var prog2=gl.createProgram();
  gl.attachShader(prog2,shader(gl.VERTEX_SHADER,FLOW_VS));
  gl.attachShader(prog2,shader(gl.FRAGMENT_SHADER,FLOW_FS));
  gl.linkProgram(prog2);
  var f2={};
  ["uR","uT","uS","uA","uPn","uVP","uW","uPh","uAl","uPer"]
    .forEach(function(u){f2[u]=gl.getUniformLocation(prog2,u)});
  var f2loc={};
  ["aP","aQ","aE","aF","aC2"].forEach(function(a){
    f2loc[a]=gl.getAttribLocation(prog2,a)});
  function bind2(buf,attr,size){
    gl.bindBuffer(gl.ARRAY_BUFFER,buf);
    gl.enableVertexAttribArray(f2loc[attr]);
    gl.vertexAttribPointer(f2loc[attr],size,gl.FLOAT,false,0,0);
  }
  function bindBuf(buf,attr,size){
    gl.bindBuffer(gl.ARRAY_BUFFER,buf);
    var loc=gl.getAttribLocation(prog,attr);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc,size,gl.FLOAT,false,0,0);
  }
  function upload(P,N,C){
    var b={aP:gl.createBuffer(),aN:gl.createBuffer(),aC:gl.createBuffer()};
    gl.bindBuffer(gl.ARRAY_BUFFER,b.aP);gl.bufferData(gl.ARRAY_BUFFER,P,gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER,b.aN);gl.bufferData(gl.ARRAY_BUFFER,N,gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER,b.aC);gl.bufferData(gl.ARRAY_BUFFER,C,gl.STATIC_DRAW);
    return b;
  }
  var uR=gl.getUniformLocation(prog,"uR"),uT=gl.getUniformLocation(prog,"uT"),
      uS=gl.getUniformLocation(prog,"uS"),uA=gl.getUniformLocation(prog,"uA"),
      uPn=gl.getUniformLocation(prog,"uPn"),uF=gl.getUniformLocation(prog,"uF");
  gl.enable(gl.DEPTH_TEST);
  gl.clearColor(1.0,1.0,0.973,1.0);
  var models=[]; // [{bufs, nf, nOpq}], shared center/scale from first
  var frame={c:[0,0,0],r:0.3};
  // ---- wind-channel layer: analytic streamlines of the relative wind
  // past the airframe. Free stream = the telemetry wind vector;
  // deflection = potential flow around a virtual sphere at the model's
  // center, so the air visibly parts around the body and rejoins
  // behind it. Geometry lives in WORLD space inside the GL scene --
  // depth-tested against the model (air passes BEHIND the frame where
  // it should) and orbiting needs no rebuild. The moving dash trains
  // advance at the real wind speed.
  var FLN=opts.flowLines||34,FST=52;
  var flow={on:false,phase:0,n:0,bufs:null,
    P:new Float32Array(FLN*FST*6),Nb:new Float32Array(FLN*FST*6),
    Cb:new Float32Array(FLN*FST*8),seeds:[]};
  // surface-pressure overlay state -- deliberately separate from `flow`
  var press={sw:null,alpha:0,data:null};
  // stable seed pattern on the upwind disc, biased INTO the craft: most
  // lines start inside the body's shadow so they bow visibly around it;
  // only a few ride the outer tube (and those render fainter)
  for(var fs=0;fs<FLN;fs++){
    var rf=[0.14,0.26,0.38,0.52,0.68][fs%5]*(0.92+0.16*Math.random());
    flow.seeds.push({r:rf,th:fs*2.39996+Math.random()*0.5});
  }
  function flowRebuild(w,m){
    var R=frame.r,C=frame.c,a=0.5*R,ds=0.07*R,per=0.7*R;
    var ux=w[0]/m,uy=w[1]/m,uz=w[2]/m;
    // orthonormal frame around the stream direction (u x z-axis, with
    // an x-axis fallback when the wind is vertical)
    var e1x=uy,e1y=-ux,e1z=0;
    var e1m=Math.hypot(e1x,e1y,e1z);
    if(e1m<1e-4){e1x=1;e1y=0;e1z=0;e1m=1}
    e1x/=e1m;e1y/=e1m;e1z/=e1m;
    var e2x=uy*e1z-uz*e1y,e2y=uz*e1x-ux*e1z,e2z=ux*e1y-uy*e1x;
    var alpha=0.45+0.35*Math.min(1,m/12);
    var o=0,co=0,n=0;
    for(var li=0;li<FLN;li++){
      var sd=flow.seeds[li],rad=sd.r*R,c1=Math.cos(sd.th),s1=Math.sin(sd.th);
      // inner lines carry the story; the outer tube stays quiet
      var ringA=1.15-0.85*sd.r;
      var px=C[0]-ux*1.5*R+e1x*rad*c1+e2x*rad*s1,
          py=C[1]-uy*1.5*R+e1y*rad*c1+e2y*rad*s1,
          pz=C[2]-uz*1.5*R+e1z*rad*c1+e2z*rad*s1;
      var s=0;
      for(var st=0;st<FST;st++){
        // potential-flow velocity direction at p
        var rx=px-C[0],ry=py-C[1],rz=pz-C[2];
        var rr=Math.hypot(rx,ry,rz)||1e-6;
        var k=(a*a*a)/(2*rr*rr*rr);
        var dt2=(ux*rx+uy*ry+uz*rz)/rr;
        var vx=ux*(1+k)-(rx/rr)*3*k*dt2,
            vy=uy*(1+k)-(ry/rr)*3*k*dt2,
            vz=uz*(1+k)-(rz/rr)*3*k*dt2;
        var vm=Math.hypot(vx,vy,vz)||1e-6;
        vx/=vm;vy/=vm;vz/=vm;
        var qx=px+vx*ds,qy=py+vy*ds,qz=pz+vz*ds;
        // continuous streamline; flow reads from a smooth brightness
        // ripple traveling downstream (no gaps)
        var ph=((s/per-flow.phase)%1+1)%1;
        {
          var wave=0.62+0.38*Math.cos(ph*6.2832);
          var t=st/FST,env=Math.min(1,t/0.14,(1-t)/0.14);
          var aa=alpha*env*ringA*wave;
          flow.P[o]=px;flow.P[o+1]=py;flow.P[o+2]=pz;
          flow.P[o+3]=qx;flow.P[o+4]=qy;flow.P[o+5]=qz;
          for(var v6=0;v6<2;v6++){
            // normals face the shader's light: full brightness, no
            // per-segment lighting shimmer
            flow.Nb[o+3*v6]=0.35;flow.Nb[o+3*v6+1]=0.48;
            flow.Nb[o+3*v6+2]=0.85;
            flow.Cb[co+4*v6]=0.13;flow.Cb[co+4*v6+1]=0.36;
            flow.Cb[co+4*v6+2]=0.40;flow.Cb[co+4*v6+3]=aa;
          }
          o+=6;co+=8;n+=2;
        }
        px=qx;py=qy;pz=qz;s+=ds;
      }
    }
    flow.n=n;
    if(!flow.bufs)flow.bufs={aP:gl.createBuffer(),aN:gl.createBuffer(),
                             aC:gl.createBuffer()};
    gl.bindBuffer(gl.ARRAY_BUFFER,flow.bufs.aP);
    gl.bufferData(gl.ARRAY_BUFFER,flow.P.subarray(0,o),gl.DYNAMIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER,flow.bufs.aN);
    gl.bufferData(gl.ARRAY_BUFFER,flow.Nb.subarray(0,o),gl.DYNAMIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER,flow.bufs.aC);
    gl.bufferData(gl.ARRAY_BUFFER,flow.Cb.subarray(0,co),gl.DYNAMIC_DRAW);
  }
  // build the ribbon-quad buffers for one set of streamlines. spdLo/
  // spdHi (m/s, shared across every scenario tile -- see
  // normalize_flow_speed_range's pointSpeedRange) set the sequential
  // viridis colormap range baked per-vertex, so local flow acceleration
  // reads as real velocity magnitude, comparable tile to tile, the way
  // CFD postprocessing tools usually color streamlines
  function buildRibbon(lines,umag,spdLo,spdHi){
    var segs=0;
    lines.forEach(function(l){segs+=l.p.length/3-1});
    var V=segs*6; // 6 verts per segment: two triangles of the ribbon
    var P=new Float32Array(V*3),Q=new Float32Array(V*3),
        E=new Float32Array(V*2),F=new Float32Array(V*3),
        C2=new Float32Array(V*3);
    var CORNERS=[[0,-1],[0,1],[1,1],[0,-1],[1,1],[1,-1]];
    var vi=0,lo=(spdLo!==undefined?spdLo:0.5*umag),
        hi=(spdHi!==undefined?spdHi:1.3*umag),span=(hi-lo)||1;
    lines.forEach(function(l){
      var n=l.p.length/3,total=0,acc=[0];
      for(var i=1;i<n;i++){
        total+=Math.hypot(l.p[3*i]-l.p[3*i-3],l.p[3*i+1]-l.p[3*i-2],
                          l.p[3*i+2]-l.p[3*i-1]);
        acc.push(total);
      }
      total=total||1;
      for(var i2=1;i2<n;i2++){
        var fA=0.45+0.55*Math.min(1.4,(l.s[i2-1]||0)/umag);
        var fB=0.45+0.55*Math.min(1.4,(l.s[i2]||0)/umag);
        var colA=speedColor(((l.s[i2-1]||0)-lo)/span);
        var colB=speedColor(((l.s[i2]||0)-lo)/span);
        for(var c9=0;c9<6;c9++){
          var e=CORNERS[c9];
          for(var q=0;q<3;q++){
            P[3*vi+q]=l.p[3*(i2-1)+q];
            Q[3*vi+q]=l.p[3*i2+q];
          }
          E[2*vi]=e[0];E[2*vi+1]=e[1];
          F[3*vi]=e[0]?acc[i2]:acc[i2-1];
          F[3*vi+1]=total;
          F[3*vi+2]=e[0]?fB:fA;
          var col=e[0]?colB:colA;
          C2[3*vi]=col[0];C2[3*vi+1]=col[1];C2[3*vi+2]=col[2];
          vi++;
        }
      }
    });
    var bufs={aP:gl.createBuffer(),aQ:gl.createBuffer(),
              aE:gl.createBuffer(),aF:gl.createBuffer(),
              aC2:gl.createBuffer()};
    [[bufs.aP,P],[bufs.aQ,Q],[bufs.aE,E],[bufs.aF,F],[bufs.aC2,C2]]
      .forEach(function(b){
        gl.bindBuffer(gl.ARRAY_BUFFER,b[0]);
        gl.bufferData(gl.ARRAY_BUFFER,b[1],gl.STATIC_DRAW);
      });
    return {nv:V,bufs:bufs};
  }
  var view={
    canvas:canvas,
    loadBlob:function(id){view.load([{id:id}])},
    setPropAngle:function(theta){ // spin prop clusters; CW/CCW by diagonal
      for(var m3=0;m3<models.length;m3++){
        var pr=models[m3].prop;
        if(!pr)continue;
        var cs=[Math.cos(theta),Math.cos(-theta)],
            sn=[Math.sin(theta),Math.sin(-theta)];
        for(var v4=0;v4<pr.base.length;v4+=3){
          var q4=pr.cl[v4/3],dir=pr.spin[q4]>0?0:1;
          var dx4=pr.base[v4]-pr.cc[q4][0],dy4=pr.base[v4+1]-pr.cc[q4][1];
          pr.scr[v4]=pr.cc[q4][0]+cs[dir]*dx4-sn[dir]*dy4;
          pr.scr[v4+1]=pr.cc[q4][1]+sn[dir]*dx4+cs[dir]*dy4;
          pr.scr[v4+2]=pr.base[v4+2];
        }
        gl.bindBuffer(gl.ARRAY_BUFFER,models[m3].bufs.aP);
        gl.bufferData(gl.ARRAY_BUFFER,pr.scr,gl.DYNAMIC_DRAW);
      }
    },
    // fixedFrame: an optional pre-computed {c,r,mx,my,mz} shared across
    // several loads so swapping models never re-centers or re-fits the
    // camera (the walkthrough uses one frame for its whole chain)
    load:function(specs,fixedFrame){
      // mono: the wind-tunnel look -- every part one neutral gray
      // (alpha preserved, so prop disks stay sheer); part colors are
      // for the evolution views where they carry meaning
      function monoC(C){
        var M=new Float32Array(C.length);
        for(var mi=0;mi<C.length;mi+=4){
          M[mi]=0.62;M[mi+1]=0.61;M[mi+2]=0.58;M[mi+3]=C[mi+3];
        }
        return M;
      }
      models=[];
      for(var i2=0;i2<specs.length;i2++){
        var sp=specs[i2],d2=decodeBlob(sp.id);
        if(!d2)continue;
        var CC=sp.mono?(d2.M||monoC(d2.C)):d2.C;
        if(sp.evolved){
          if(!d2.ev)continue;
          models.push({bufs:upload(d2.ev.P,d2.ev.N,sp.ghost?d2.ev.Cg:d2.ev.Ce),
                       nf:d2.ev.nf,nOpq:sp.ghost?0:d2.ev.nf,
                       fade:sp.fade==null?1:sp.fade});
        }else if(sp.propSpin&&d2.nf>d2.nOpq){
          // flight tab: props are the (only) translucent tail of the
          // buffers -- split them into a dynamic model so setPropAngle can
          // spin each rotor about its own axis, diagonal pairs opposed
          models.push({bufs:upload(d2.P,d2.N,CC),nf:d2.nOpq,nOpq:d2.nOpq,
                       fade:sp.fade==null?1:sp.fade,d2:d2});
          var off=d2.nOpq*9,pP=d2.P.slice(off),pN=d2.N.slice(off),
              pC=CC.slice(d2.nOpq*12),np=pP.length/3;
          // assign blades to their 4 rotors: farthest-point seeding +
          // Lloyd iterations on (x,y) -- robust to any arm sweep, where a
          // naive quadrant split misassigns blades near the boundaries
          var seeds=[[pP[0],pP[1]]],v3,q3,s3;
          while(seeds.length<4){
            var bi=0,bd=-1;
            for(v3=0;v3<pP.length;v3+=3){
              var dmin=1e9;
              for(s3=0;s3<seeds.length;s3++){
                var ddx=pP[v3]-seeds[s3][0],ddy=pP[v3+1]-seeds[s3][1];
                var dd=ddx*ddx+ddy*ddy;
                if(dd<dmin)dmin=dd;
              }
              if(dmin>bd){bd=dmin;bi=v3}
            }
            seeds.push([pP[bi],pP[bi+1]]);
          }
          var cl=new Uint8Array(np),cc;
          for(var it=0;it<3;it++){
            cc=[[0,0,0],[0,0,0],[0,0,0],[0,0,0]];
            for(v3=0;v3<pP.length;v3+=3){
              var qb=0,qd=1e9;
              for(s3=0;s3<4;s3++){
                var qx=pP[v3]-seeds[s3][0],qy=pP[v3+1]-seeds[s3][1];
                var qq=qx*qx+qy*qy;
                if(qq<qd){qd=qq;qb=s3}
              }
              cl[v3/3]=qb;
              cc[qb][0]+=pP[v3];cc[qb][1]+=pP[v3+1];cc[qb][2]++;
            }
            for(s3=0;s3<4;s3++)if(cc[s3][2])
              seeds[s3]=[cc[s3][0]/cc[s3][2],cc[s3][1]/cc[s3][2]];
          }
          cc=seeds.map(function(s6){return [s6[0],s6[1]]});
          // counter-rotation by diagonal: sign from the quadrant of each
          // CLUSTER CENTER (not the vertex), so pairs stay consistent
          var spin=new Int8Array(4);
          for(s3=0;s3<4;s3++)
            spin[s3]=((cc[s3][0]>=0)===(cc[s3][1]>=0))?1:-1;
          // re-center each cluster on its HUB: the raw vertex centroid of
          // a decimated 3-blade prop sits off-axis (visible wobble); the
          // innermost blade-root vertices are symmetric about the shaft
          var rr=[0,0,0,0];
          for(v3=0;v3<pP.length;v3+=3){
            var qc=cl[v3/3];
            var rdx=pP[v3]-cc[qc][0],rdy=pP[v3+1]-cc[qc][1];
            var rd2=rdx*rdx+rdy*rdy;
            if(rd2>rr[qc])rr[qc]=rd2;
          }
          for(s3=0;s3<4;s3++){
            var rmax=Math.sqrt(rr[s3])||1,hx8=0,hy8=0,hn8=0;
            for(v3=0;v3<pP.length;v3+=3){
              if(cl[v3/3]!==s3)continue;
              var ex8=pP[v3]-cc[s3][0],ey8=pP[v3+1]-cc[s3][1];
              if(Math.sqrt(ex8*ex8+ey8*ey8)<rmax*0.3){
                hx8+=pP[v3];hy8+=pP[v3+1];hn8++;
              }
            }
            if(hn8>6){cc[s3][0]=hx8/hn8;cc[s3][1]=hy8/hn8}
          }
          var db={aP:gl.createBuffer(),aN:gl.createBuffer(),aC:gl.createBuffer()};
          gl.bindBuffer(gl.ARRAY_BUFFER,db.aP);
          gl.bufferData(gl.ARRAY_BUFFER,pP,gl.DYNAMIC_DRAW);
          gl.bindBuffer(gl.ARRAY_BUFFER,db.aN);
          gl.bufferData(gl.ARRAY_BUFFER,pN,gl.STATIC_DRAW);
          gl.bindBuffer(gl.ARRAY_BUFFER,db.aC);
          gl.bufferData(gl.ARRAY_BUFFER,pC,gl.STATIC_DRAW);
          models.push({bufs:db,nf:d2.nf-d2.nOpq,nOpq:0,
                       fade:sp.fade==null?1:sp.fade,
                       prop:{base:pP,cl:cl,cc:cc,spin:spin,
                             scr:new Float32Array(pP.length)}});
        }else{
          models.push({bufs:upload(d2.P,d2.N,CC),nf:d2.nf,nOpq:d2.nOpq,
                       fade:sp.fade==null?1:sp.fade,d2:d2});
        }
        var ext=sp.evolved?d2.ev:d2;
        if(fixedFrame)continue;
        if(i2===0){frame={c:d2.c,r:d2.r,mx:ext.mx,my:ext.my,mz:ext.mz}}
        else{frame.mx=Math.max(frame.mx,ext.mx);
             frame.my=Math.max(frame.my,ext.my);
             frame.mz=Math.max(frame.mz,ext.mz)}
      }
      if(fixedFrame)frame=fixedFrame;
      gl.uniform3f(uT,frame.c[0],frame.c[1],frame.c[2]);
    },
    setFade:function(i,v){if(models[i])models[i].fade=v},
    // real CFD streamlines (body frame, from a .flow.js payload): the
    // line geometry is static per scenario; only the traveling ripple
    // is animated. null falls back to the analytic field.
    setFlowLines:function(data,pose){
      if(!data||(!data.lines&&!data.sets)){flow.cfd=null;return}
      // a SWEEP payload carries one field per attitude: the draw pass
      // blends the two nearest by the live angle of attack, so the
      // near field re-wraps as the craft pitches (quasi-steady).
      // pointSpeedRange (written by normalize_flow_speed_range) is the
      // shared blue-red colormap domain for LOCAL velocity magnitude,
      // baked per-vertex in buildRibbon -- same range for every
      // scenario tile, so a genuinely faster patch of flow reads the
      // same red everywhere, not just relative to its own scenario
      var pr=data.pointSpeedRange;
      if(data.sets&&data.sets.length){
        var sets=[];
        data.sets.forEach(function(st2){
          if(!st2.lines.length)return;
          var um=Math.hypot(st2.u[0],st2.u[1],st2.u[2])||1;
          var b=buildRibbon(st2.lines,um,pr&&pr[0],pr&&pr[1]);
          sets.push({a:st2.a,nv:b.nv,bufs:b.bufs});
        });
        if(!sets.length){flow.cfd=null;return}
        flow.cfd={sets:sets,u0:data.u,
          umag:Math.hypot(data.u[0],data.u[1],data.u[2])||1};
        return;
      }
      var um=Math.hypot(data.u[0],data.u[1],data.u[2])||1;
      var b=buildRibbon(data.lines,um,pr&&pr[0],pr&&pr[1]);
      flow.cfd={nv:b.nv,bufs:b.bufs,umag:um,pose:pose||null};
    },
    // feed the wind-channel layer: wv = the telemetry's relative wind
    // (world frame, m/s); dt advances the dash trains at real speed
    windUpdate:function(wv,dt){
      // telemetry wx/wy/wz is the CRAFT's velocity through the air
      // (vax = vx - wind); the air streams past the OPPOSITE way --
      // a headwind must flow nose -> tail
      var ax=-wv[0],ay=-wv[1],az=-wv[2];
      // geometry follows a LOW-PASSED wind: gusts sway the field
      // smoothly instead of re-aiming every line every frame (flicker)
      if(!flow.sw)flow.sw=[ax,ay,az];
      var k=1-Math.exp(-(dt||0)*4);
      flow.sw[0]+=(ax-flow.sw[0])*k;
      flow.sw[1]+=(ay-flow.sw[1])*k;
      flow.sw[2]+=(az-flow.sw[2])*k;
      var m=Math.hypot(flow.sw[0],flow.sw[1],flow.sw[2]);
      if(m<0.15||!models.length){flow.on=false;return}
      flow.on=true;
      // dash trains advance in CYCLES per second (12 m/s = 1.5 cyc/s):
      // real-speed advection would strobe across a whole period a frame
      flow.phase+=(dt||0)*m/8;
      flow.liveM=m;
      if(flow.cfd){
        if(flow.cfd.sets&&view.telemetryR){
          // instantaneous incoming-flow angle vs the sweep's mean,
          // in the body x-z plane (same formula the extractor used) --
          // this is a DATA lookup (which pre-solved sweep angle to
          // blend toward), never applied to the model's own rotation
          var MR=view.telemetryR,aw=flow.sw,u0=flow.cfd.u0;
          var abx=MR[0]*aw[0]+MR[1]*aw[1]+MR[2]*aw[2];
          var abz=MR[6]*aw[0]+MR[7]*aw[1]+MR[8]*aw[2];
          flow.alpha=Math.atan2(u0[0]*abz-u0[2]*abx,
                                u0[0]*abx+u0[2]*abz)*57.2958;
        }
        return; // CFD geometry is static; only phase/blend animate
      }
      flowRebuild(flow.sw,m);
    },
    // ---- surface pressure (Pa): a SEPARATE overlay from the streamline
    // machinery above, on purpose -- pressure tiles never touch `flow`,
    // so they can run with no streamlines/wind-channel at all. A sweep
    // payload ({u, range, sets:[{a,cp}...]}) blends the two attitude
    // buckets bracketing the live angle of attack, exactly like the
    // streamline sets do, then repaints the mesh's own color buffer.
    setPressureData:function(data){
      press.data=(data&&data.sets&&data.sets.length)?data:null;
    },
    // wv = relative wind (world frame, m/s), same input as windUpdate
    pressureUpdate:function(wv,dt){
      var ax=-wv[0],ay=-wv[1],az=-wv[2];
      if(!press.sw)press.sw=[ax,ay,az];
      var k2=1-Math.exp(-(dt||0)*4);
      press.sw[0]+=(ax-press.sw[0])*k2;press.sw[1]+=(ay-press.sw[1])*k2;
      press.sw[2]+=(az-press.sw[2])*k2;
      if(!press.data||!view.telemetryR||!models.length)return;
      var MR=view.telemetryR,u0=press.data.u,sw=press.sw;
      var abx=MR[0]*sw[0]+MR[1]*sw[1]+MR[2]*sw[2];
      var abz=MR[6]*sw[0]+MR[7]*sw[1]+MR[8]*sw[2];
      press.alpha=Math.atan2(u0[0]*abz-u0[2]*abx,
                             u0[0]*abx+u0[2]*abz)*57.2958;
      // repainting ~23k faces is a real CPU loop + a full GPU buffer
      // re-upload, not a cheap uniform tweak like the streamline blend
      // -- doing that on every rAF (up to 60/sec, x6 tiles at once) was
      // visibly janky. The field only needs to look smoothly time-
      // varying, not literally recomputed every frame, so throttle it.
      press.since=(press.since||0)+(dt||0);
      if(press.since<0.1&&press.lastAlpha!==undefined)return;
      press.since=0;press.lastAlpha=press.alpha;
      var ss=press.data.sets,al=press.alpha,lo=ss[0],hi=ss[0];
      if(al>=ss[ss.length-1].a){lo=hi=ss[ss.length-1]}
      else if(al>ss[0].a)
        for(var si=0;si<ss.length-1;si++)
          if(al>=ss[si].a&&al<=ss[si+1].a){lo=ss[si];hi=ss[si+1];break}
      var wb=(lo===hi)?0:(al-lo.a)/(hi.a-lo.a),range=press.data.range;
      for(var m5=0;m5<models.length;m5++){
        var mo=models[m5];
        if(!mo.d2||!mo.d2.list)continue;
        var nf=mo.d2.nf,pArr=new Float32Array(nf);
        for(var of=0;of<nf;of++)
          pArr[of]=lo.p[of]*(1-wb)+(hi.p[of]!==undefined?hi.p[of]:lo.p[of])*wb;
        var C=cpColorBuffer(mo.d2,pArr,range[0],range[1]);
        gl.bindBuffer(gl.ARRAY_BUFFER,mo.bufs.aC);
        gl.bufferData(gl.ARRAY_BUFFER,C,gl.DYNAMIC_DRAW);
      }
    },
    // release the GL context (card viewers churn as the page scrolls;
    // without this the browser's per-page context cap bites)
    destroy:function(){
      var i=state.viewers.indexOf(view);
      if(i>=0)state.viewers.splice(i,1);
      if(ro)ro.disconnect();
      var ext=gl.getExtension("WEBGL_lose_context");
      if(ext)ext.loseContext();
    },
    // zoom that fits the CURRENT pitch: draw()'s fit factor is anchored
    // at basePitch so rotation doesn't breathe, so after rotating the
    // fit button needs this correction ratio
    fitZoom:function(){
      if(!models.length||frame.mx===undefined)return null;
      var w=canvas.clientWidth,h=canvas.clientHeight;
      if(w<2||h<2)return null;
      var asp=w>h?[h/w,1]:[1,w/h];
      function need(p){
        var ex=frame.mx*asp[0],
            ey=(Math.abs(Math.sin(p))*frame.my+
                Math.abs(Math.cos(p))*frame.mz)*asp[1];
        return Math.max(ex,ey);
      }
      var cur=need(state.pitch);
      return cur>0?need(state.basePitch)/cur:null;
    },
    draw:function(){
      if(contextLost||!models.length)return;
      var dpr=window.devicePixelRatio||1;
      var w=canvas.clientWidth,h=canvas.clientHeight;
      if(w<2||h<2)return;
      if(canvas.width!==Math.round(w*dpr)){
        canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr)}
      gl.viewport(0,0,canvas.width,canvas.height);
      // the hover lean rides on top of the real camera and never
      // mutates it, so grabbing the model starts from where it looks
      var yw=state.yaw+(state.hovX||0),pt=state.pitch+(state.hovY||0);
      var cy2=Math.cos(yw),sy=Math.sin(yw),
          cp=Math.cos(pt),sp=Math.sin(pt);
      var Rb=[cy2,-sy*sp,sy*cp,
              sy,cy2*sp,-cy2*cp,
              0,cp,sp];
      gl.uniformMatrix3fv(uR,false,Rb);
      var asp=w>h?[h/w,1]:[1,w/h];
      gl.uniform2f(uA,asp[0],asp[1]);
      gl.uniform2f(uPn,state.panX||0,state.panY||0);
      // fit factor: at zoom 1 the model's projected extents (at the
      // state's base pitch) reach 92% of the canvas on the tighter axis
      var fit=1;
      if(frame.mx!==undefined){
        var bs=Math.sin(state.basePitch),bc=Math.cos(state.basePitch);
        var ex=frame.mx*asp[0],
            ey=(Math.abs(bs)*frame.my+Math.abs(bc)*frame.mz)*asp[1];
        fit=0.92*frame.r/(0.85*Math.max(ex,ey));
      }
      gl.uniform1f(uS,0.85*state.zoom*fit/frame.r);
      gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      for(var m2=0;m2<models.length;m2++){
        var mo=models[m2],fade=mo.fade==null?1:mo.fade;
        if(fade<=0.004)continue;
        // the model's displayed orientation is camera-orbit only, always
        // -- never composed with the craft's own flight attitude, so a
        // user's drag is never fought or overridden by the telemetry
        gl.uniformMatrix3fv(uR,false,Rb);
        bindBuf(mo.bufs.aP,"aP",3);bindBuf(mo.bufs.aN,"aN",3);
        bindBuf(mo.bufs.aC,"aC",4);
        gl.uniform1f(uF,fade);
        if(fade<0.996){ // fading: draw everything blended, no depth writes
          gl.enable(gl.BLEND);
          gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
          gl.depthMask(false);
          gl.drawArrays(gl.TRIANGLES,0,mo.nf*3);
          gl.depthMask(true);
          continue;
        }
        gl.disable(gl.BLEND);gl.depthMask(true);
        if(mo.nOpq>0)gl.drawArrays(gl.TRIANGLES,0,mo.nOpq*3);
        if(mo.nf>mo.nOpq){
          gl.enable(gl.BLEND);
          gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
          gl.depthMask(false);
          gl.drawArrays(gl.TRIANGLES,mo.nOpq*3,(mo.nf-mo.nOpq)*3);
          gl.depthMask(true);
        }
      }
      // wind-channel streamlines: blended, depth-TESTED but not
      // written -- the airframe occludes the air behind it. Drawn in
      // the same fixed body-orientation reference the mesh now always
      // renders in (camera-orbit only) -- neither ever rocks with the
      // craft's own live attitude, so the two stay visually consistent
      // with each other and neither fights a user's drag
      var FB=flow.cfd;
      if(flow.on&&FB&&(FB.nv||FB.sets)){
        var FR=Rb;
        gl.useProgram(prog2);
        gl.uniformMatrix3fv(f2.uR,false,FR);
        gl.uniform3f(f2.uT,frame.c[0],frame.c[1],frame.c[2]);
        gl.uniform1f(f2.uS,0.85*state.zoom*fit/frame.r);
        gl.uniform2f(f2.uA,asp[0],asp[1]);
        gl.uniform2f(f2.uPn,state.panX||0,state.panY||0);
        gl.uniform2f(f2.uVP,canvas.width,canvas.height);
        // ribbon half-width scales with the viewport: full-screen gets
        // the full ribbon, the small scenario boxes near-hairlines
        gl.uniform1f(f2.uW,
          1.2*dpr*Math.max(0.45,Math.min(1,canvas.clientHeight/420)));
        gl.uniform1f(f2.uPh,flow.phase);
        gl.uniform1f(f2.uPer,0.7*frame.r);
        // ribbon hue now comes from the per-vertex aC2 buffer baked in
        // buildRibbon (local velocity magnitude, sequential viridis --
        // dark purple slow -> yellow fast, shared scale across every
        // scenario tile) -- no uniform needed
        var baseAl=0.55+0.3*Math.min(1,(flow.liveM||FB.umag)/12);
        var drawSet=function(bs,wgt){
          if(!bs||!bs.nv||wgt<=0.02)return;
          gl.uniform1f(f2.uAl,baseAl*wgt);
          bind2(bs.bufs.aP,"aP",3);bind2(bs.bufs.aQ,"aQ",3);
          bind2(bs.bufs.aE,"aE",2);bind2(bs.bufs.aF,"aF",3);
          bind2(bs.bufs.aC2,"aC2",3);
          gl.drawArrays(gl.TRIANGLES,0,bs.nv);
        };
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
        gl.depthMask(false);
        if(FB.sets){
          // blend the two attitude fields bracketing the live angle
          var al=flow.alpha||0,ss=FB.sets;
          var lo=ss[0],hi=ss[0];
          if(al>=ss[ss.length-1].a){lo=hi=ss[ss.length-1]}
          else if(al>ss[0].a)
            for(var si=0;si<ss.length-1;si++)
              if(al>=ss[si].a&&al<=ss[si+1].a){
                lo=ss[si];hi=ss[si+1];break}
          var wb=(lo===hi)?0:(al-lo.a)/(hi.a-lo.a);
          drawSet(lo,1-wb);
          drawSet(hi,wb);
        }else{
          drawSet(FB,1);
        }
        gl.depthMask(true);
        gl.disable(gl.BLEND);
        ["aP","aQ","aE","aF","aC2"].forEach(function(a){
          gl.disableVertexAttribArray(f2loc[a])});
        gl.useProgram(prog);
      }else if(flow.on&&flow.n>0&&flow.bufs){
        gl.uniformMatrix3fv(uR,false,Rb);
        gl.uniform1f(uF,1);
        bindBuf(flow.bufs.aP,"aP",3);bindBuf(flow.bufs.aN,"aN",3);
        bindBuf(flow.bufs.aC,"aC",4);
        gl.enable(gl.BLEND);
        gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
        gl.depthMask(false);
        gl.drawArrays(gl.LINES,0,flow.n);
        gl.depthMask(true);
        gl.disable(gl.BLEND);
      }
    }
  };
  state.viewers.push(view);
  // the canvas backing store is only resynced to its CSS box size
  // inside draw() -- fine while something keeps calling redraw(), but
  // a layout shift with no window "resize" event (a late webfont
  // swap, a sibling column changing width, a lazy image finishing
  // load) leaves it stale: CSS then stretches an already-rendered,
  // too-small bitmap over the new box, which reads as a blocky,
  // low-res render. A ResizeObserver on the canvas itself catches
  // every such shift, not just the ones the rest of the page happens
  // to redraw for.
  var ro=null;
  if("ResizeObserver" in window){
    ro=new ResizeObserver(function(){view.draw()});
    ro.observe(canvas);
  }
  // ease the hover lean toward its target; a tiny rAF loop that stops
  // itself the moment the offsets settle
  function hovTo(tx,ty){
    state.hovTX=tx;state.hovTY=ty;
    if(state.hovAnim)return;
    function step(){
      state.hovAnim=null;
      var dx=(state.hovTX||0)-(state.hovX||0),
          dy=(state.hovTY||0)-(state.hovY||0);
      if(Math.abs(dx)<0.0008&&Math.abs(dy)<0.0008){
        state.hovX=state.hovTX;state.hovY=state.hovTY;
        state.redraw();return}
      state.hovX=(state.hovX||0)+dx*0.10;
      state.hovY=(state.hovY||0)+dy*0.10;
      state.redraw();
      state.hovAnim=requestAnimationFrame(step);
    }
    state.hovAnim=requestAnimationFrame(step);
  }
  var dragging=false,panning=false,lastX=0,lastY=0,downX=0,downY=0;
  // touch has no scroll wheel, so a second finger down means "pinch to
  // zoom" instead of "drag to rotate" -- pointers is keyed by pointerId
  // so a mouse drag and independent touches never get confused
  var pointers={},pinchDist=0;
  function pinchPoints(){
    var ids=Object.keys(pointers);
    return ids.length===2?[pointers[ids[0]],pointers[ids[1]]]:null;
  }
  function dist(a,b){return Math.hypot(a.x-b.x,a.y-b.y)}
  canvas.addEventListener("pointerdown",function(e){
    pointers[e.pointerId]={x:e.clientX,y:e.clientY};
    canvas.setPointerCapture(e.pointerId);
    e.preventDefault(); // belt-and-suspenders alongside touch-action:none
                        // below -- some mobile WebKit versions have only
                        // partially honored touch-action:none for pinch
                        // specifically, not just pan/scroll
    var pts=pinchPoints();
    if(pts){ // second finger just landed: switch to pinch-zoom
      dragging=false;pinchDist=dist(pts[0],pts[1]);
      return;
    }
    dragging=true;panning=e.metaKey||e.ctrlKey; // cmd/ctrl-drag pans
    downX=e.clientX;downY=e.clientY;
    // freeze the lean where it is: fold it into the real camera so the
    // grab starts from exactly what the eye sees, with no snap
    if(state.hovAnim){cancelAnimationFrame(state.hovAnim);state.hovAnim=null}
    state.yaw+=(state.hovX||0);state.pitch+=(state.hovY||0);
    state.hovX=state.hovY=state.hovTX=state.hovTY=0;
    lastX=e.clientX;lastY=e.clientY;
    canvas.style.cursor="grabbing"});
  canvas.addEventListener("pointermove",function(e){
    if(pointers[e.pointerId])pointers[e.pointerId]={x:e.clientX,y:e.clientY};
    var pts=pinchPoints();
    if(pts){ // two fingers down: pinch overrides rotate entirely
      e.preventDefault();
      var d=dist(pts[0],pts[1]);
      if(pinchDist>0)
        state.zoom=Math.max(0.3,Math.min(8,state.zoom*(d/pinchDist)));
      pinchDist=d;state.redraw();
      return;
    }
    if(!dragging){
      if(!PARALLAX)return;
      var r=canvas.getBoundingClientRect();
      hovTo(((e.clientX-r.left)/r.width-0.5)*0.12,
            ((e.clientY-r.top)/r.height-0.5)*0.08);
      return;
    }
    e.preventDefault();
    PARALLAX=false; // the invitation worked: the user is driving now
    if(panning){
      state.panX+=(e.clientX-lastX)*2/Math.max(1,canvas.clientWidth);
      state.panY-=(e.clientY-lastY)*2/Math.max(1,canvas.clientHeight);
    }else{
      state.yaw+=(e.clientX-lastX)*0.011;
      // clamp strictly short of vertical (Math.PI/2 ~ 1.5708): crossing
      // the pole is where yaw-pitch camera math gimbal-locks -- past
      // it, further yaw dragging visually reverses and the model looks
      // like it snapped 180 degrees. This one handler is shared by
      // every 3D viewer on the page (makeViewer is instantiated per
      // canvas), so the old +-1.6 clamp (past the pole) hit it anywhere
      state.pitch=Math.max(-1.55,Math.min(1.55,state.pitch+(e.clientY-lastY)*0.011));
    }
    lastX=e.clientX;lastY=e.clientY;state.redraw()});
  canvas.addEventListener("pointerleave",function(){
    if(state.hovTX||state.hovTY||state.hovX||state.hovY)hovTo(0,0)});
  function pointerEnd(e){
    delete pointers[e.pointerId];
    var remaining=Object.keys(pointers);
    if(remaining.length===2){ // dropped from 3 to 2 fingers: resume pinch
      var pts=pinchPoints();pinchDist=dist(pts[0],pts[1]);
      return;
    }
    if(remaining.length===1){ // dropped from 2 to 1: resume single-finger
      var p=pointers[remaining[0]];                        // drag, from
      dragging=true;panning=false;pinchDist=0;              // where that
      lastX=p.x;lastY=p.y;                                  // finger is
      return;
    }
    dragging=false;pinchDist=0;canvas.style.cursor="grab";
    // a press that never moved is a tap, not a grab
    if(opts.onTap&&Math.abs(e.clientX-downX)<5&&
       Math.abs(e.clientY-downY)<5)opts.onTap();
  }
  canvas.addEventListener("pointerup",pointerEnd);
  canvas.addEventListener("pointercancel",pointerEnd);
  if(opts.wheel!==false) // card viewers keep the page's scroll wheel
    canvas.addEventListener("wheel",function(e){
      e.preventDefault();
      state.zoom=Math.max(0.3,Math.min(8,state.zoom*Math.exp(-e.deltaY*0.0016)));
      state.redraw()},{passive:false});
  canvas.addEventListener("dblclick",function(){state.reset()});
  return view;
}
// ---- live card viewers: swap a card's still for a real 3D view when
// it nears the viewport, and release the GL context when it leaves.
// Hundreds of cards can carry one, but only the on-screen few ever
// hold a context; the mesh payloads lazy-load exactly like the stills.
function liveCards(o){
  o=o||{};
  if(!("IntersectionObserver" in window))return;
  var active=[];
  function activate(vr,img){
    if(vr._cv||vr._pend)return;
    vr._pend=1;
    vr.classList.add("al-loading"); // the still shows underneath meanwhile
    ensureBlobs([img.dataset.mesh]).then(function(){
      vr._pend=0;
      if(!vr._on||vr._cv){vr.classList.remove("al-loading");return} // away
      var cv=document.createElement("canvas");
      cv.className="cv3d";
      var st=makeState();
      // research-log pages can have several of these live near the
      // viewport at once; default AA off (real GPU memory per context)
      // unless a caller explicitly opts back in via viewerOpts
      var vOpts={antialias:false};
      for(var vk in (o.viewerOpts||{}))vOpts[vk]=o.viewerOpts[vk];
      // lost after creation (GPU/OS pressure): drop back to the still
      // image cleanly rather than leave a dead canvas on top of it
      vOpts.onLost=function(){
        var i=active.indexOf(st);if(i>=0)active.splice(i,1);
        if(vr._cv===cv){vr._cv=null;cv.remove()}
      };
      var v=makeViewer(cv,st,vOpts);
      vr.classList.remove("al-loading");
      if(!v)return; // no webgl: the still stays, no spinner needed
      vr.appendChild(cv);
      v.load([{id:img.dataset.mesh}]);
      vr._cv=cv;cv._view=v;cv._st=st;
      active.push(st);
      requestAnimationFrame(function(){st.redraw()});
    });
  }
  function deactivate(vr){
    vr.classList.remove("al-loading");
    var cv=vr._cv;
    if(!cv)return;
    vr._cv=null;
    var i=active.indexOf(cv._st);
    if(i>=0)active.splice(i,1);
    if(cv._view)cv._view.destroy();
    cv.remove();
  }
  var io=new IntersectionObserver(function(es){
    es.forEach(function(en){
      var vr=en.target,img=vr.querySelector("img.peek");
      if(!img)return;
      vr._on=en.isIntersecting?1:0;
      if(en.isIntersecting)activate(vr,img);
      else deactivate(vr);
    });
  },{rootMargin:"250px"});
  document.querySelectorAll(".viewer .vr").forEach(function(vr){
    var img=vr.querySelector("img.peek");
    // failed designs keep their crossed-out still: the red X matters
    if(img&&!img.dataset.failed)io.observe(vr);
  });
  window.addEventListener("resize",function(){
    active.forEach(function(s){s.redraw()})});
}
// ---- swap a canvas for a fresh twin, same id/classes/data-*: WEBGL_lose_
// context is a one-way trip for a given element (getContext afterward
// keeps returning the same dead context, not a new one), so a spot that
// releases its GL resources and later wants them back needs a new
// canvas, not the old one reused.
function freshCanvas(cv){
  var n=document.createElement("canvas");
  for(var i=0;i<cv.attributes.length;i++)
    n.setAttribute(cv.attributes[i].name,cv.attributes[i].value);
  cv.parentNode.replaceChild(n,cv);
  return n;
}
// ---- mount/unmount a whole page section's WebGL work as it scrolls
// well clear of the viewport (both directions), so sections give their
// contexts back instead of quietly eating into the page's small (and on
// mobile, capped) budget; mount() runs again if the reader scrolls back.
// Falls back to a one-time mount where IntersectionObserver is missing.
function lazySection(el,mount,unmount){
  if(!el)return;
  if(!("IntersectionObserver" in window)){mount();return}
  var on=false;
  new IntersectionObserver(function(es){
    es.forEach(function(en){
      if(en.isIntersecting===on)return;
      on=en.isIntersecting;
      if(on)mount();else unmount();
    });
  },{rootMargin:"400px"}).observe(el);
}


// ---- lineage metadata: parent map + the run baseline (gen-0 winner);
// pages provide #walk-meta JSON and a window.BASELINE global
var wmetaEl=document.getElementById("walk-meta");
var WMETA=wmetaEl?JSON.parse(wmetaEl.textContent):{};
var BASELINE=typeof window.BASELINE==="string"?window.BASELINE:null;
function hasEvBlob(x){ // a mesh payload carrying the evolved-parts subset
  if(BLOBS["m-"+x])return !!BLOBS["m-"+x].pn;
  if(BLOB_SRC["m-"+x])return true; // lazy files always carry pn
  var el=document.getElementById("m-"+x);
  return !!el&&el.textContent.indexOf('"pn"')>=0;
}
function walkChainFor(h){
  // FULL ancestry via both parents (a primary-line walk dead-ends when
  // parent_a is a parentless designer/immigrant while the deep lineage
  // runs through parent_b), ordered oldest generation first, the
  // candidate itself last. Returns {all, steps}: every member for
  // timeline display, and the 3D-steppable subset.
  var seen={},stack=[h];
  while(stack.length){
    var cur=stack.pop();
    if(seen[cur])continue;
    seen[cur]=1;
    var m=WMETA[cur];
    if(!m)continue;
    if(m.p)stack.push(m.p);
    if(m.q)stack.push(m.q);
  }
  delete seen[h];
  // the baseline (gen-0 winner) leads every chain: it is the reference
  // the replay starts from and the trail is drawn against
  if(BASELINE&&BASELINE!==h)seen[BASELINE]=1;
  var anc=Object.keys(seen);
  anc.sort(function(a,b){
    var ga=(WMETA[a]||{}).g||0,gb=(WMETA[b]||{}).g||0;
    return ga-gb||(a<b?-1:1);
  });
  var bi=anc.indexOf(BASELINE);
  if(bi>0){anc.splice(bi,1);anc.unshift(BASELINE)}
  var all=anc.concat([h]);
  return {all:all,steps:all.filter(hasEvBlob)};
}
// one shared camera frame for a whole chain: common center + union of
// every member's extents, so stepping never re-centers or re-fits --
// only the actual geometry differences move
function chainFrame(chain){
  var cyw=Math.cos(DEF_YAW),syw=Math.sin(DEF_YAW);
  var ents=[],C=[0,0,0];
  chain.forEach(function(h){
    var e=decodeBlob("m-"+h);
    if(e&&e.ev)ents.push(e);
  });
  if(!ents.length)return null;
  ents.forEach(function(e){C[0]+=e.c[0];C[1]+=e.c[1];C[2]+=e.c[2]});
  C[0]/=ents.length;C[1]/=ents.length;C[2]/=ents.length;
  var mx=0,my=0,mz=0;
  ents.forEach(function(e){
    // extents are stored about the blob's own center in the DEF_YAW
    // frame; shift them by the rotated offset to the common center
    var dx=e.c[0]-C[0],dy=e.c[1]-C[1],dz=e.c[2]-C[2];
    var ox=Math.abs(cyw*dx+syw*dy),oy=Math.abs(cyw*dy-syw*dx);
    mx=Math.max(mx,e.ev.mx+ox);
    my=Math.max(my,e.ev.my+oy);
    mz=Math.max(mz,e.ev.mz+Math.abs(dz));
  });
  return {c:C,r:ents[0].r,mx:mx,my:my,mz:mz};
}
// lineage trail: every prior frame a gray ghost, depth-graded so the
// nearest parent is strongest and the oldest faintest; candidate solid
// LAST so it stays crisp on top of the stacked ghosts
function trailSpecs(chain){
  var n=chain.length,fs=[];
  for(var i=0;i<n-1;i++)
    fs.push({id:"m-"+chain[i],evolved:true,ghost:true,
             fade:n>2?0.35+0.65*i/(n-2):1});
  fs.push({id:"m-"+chain[n-1],evolved:true});
  return fs;
}
// ---- evolution replay component: steps through a candidate's ancestry
// from the baseline to the candidate, cross-fading between steps. Pages
// hand it their own canvas/timeline/label/prev/next elements.
function makeReplay(o){
  // default camera tilt (nose-side three-quarter), same as every other
  // viewer; pass pitch to override (e.g. 1.2 for a top-down plan view)
  var state=makeState(o.pitch);
  var viewer=null,anim=null,timer=null,playBtn=null;
  var rep={state:state,chain:[],all:[],frame:null,idx:0};
  rep.redraw=function(){state.redraw()};
  function specs(k){
    var s=[{id:"m-"+rep.chain[k],evolved:true}];
    if(k+1<rep.chain.length)
      s.push({id:"m-"+rep.chain[k+1],evolved:true,ghost:true});
    return s;
  }
  function label(scrollThumb){
    var h=rep.chain[rep.idx],m=WMETA[h]||{};
    var t="step "+(rep.idx+1)+" of "+rep.chain.length+" · g"+m.g+
      (h===BASELINE?" · baseline":"")+
      " · "+h+(m.f?" · "+m.f+" Wh/km":" · invalid");
    if(rep.idx+1<rep.chain.length){
      var h2=rep.chain[rep.idx+1],m2=WMETA[h2]||{};
      t+="  —  ghost: g"+m2.g+" · "+h2.slice(0,8);
    }
    if(o.label)o.label.textContent=t;
    if(o.prev)o.prev.disabled=rep.idx===0;
    if(o.next)o.next.disabled=rep.idx>=rep.chain.length-1;
    if(o.timeline)
      o.timeline.querySelectorAll(".wthumb").forEach(function(b){
        var on=+b.dataset.k===rep.idx;
        b.classList.toggle("on",on);
        // only chase the active thumb on user-driven steps: on an
        // inline page (the landing) the open()-time call would drag
        // the whole document down to the timeline
        if(on&&scrollThumb)
          b.scrollIntoView({block:"nearest",inline:"nearest"});
      });
  }
  rep.stop=function(){
    if(!timer)return;
    clearInterval(timer);timer=null;
    if(playBtn){playBtn.innerHTML="&#9654;";playBtn.title="play"}
  };
  // autoplay: one step per beat, stops at the end or on any manual input
  rep.play=function(){
    if(!playBtn||rep.chain.length<2)return;
    if(rep.idx>=rep.chain.length-1)rep.go(0); // at the end: rewind first
    playBtn.innerHTML="&#10074;&#10074;";playBtn.title="pause";
    timer=setInterval(function(){
      if(rep.idx>=rep.chain.length-1){rep.stop();return}
      rep.go(rep.idx+1);
    },1600);
  };
  rep.go=function(k){
    if(k<0||k>=rep.chain.length||k===rep.idx||!viewer)return;
    if(anim){cancelAnimationFrame(anim);anim=null}
    var key=function(s){return s.id+(s.ghost?"|g":"|s")};
    var oldS=specs(rep.idx),newS=specs(k);
    var oldK={},newK={};
    oldS.forEach(function(s){oldK[key(s)]=1});
    newS.forEach(function(s){newK[key(s)]=1});
    rep.idx=k;
    // union of both steps' models: leavers fade out, joiners fade in
    var sp=[],fades=[];
    oldS.forEach(function(s){
      if(!newK[key(s)]){sp.push(s);fades.push([1,0])}});
    newS.forEach(function(s){
      sp.push(s);fades.push(oldK[key(s)]?[1,1]:[0,1])});
    viewer.load(sp.map(function(s,i){
      return {id:s.id,evolved:true,ghost:s.ghost,fade:fades[i][0]}}),
      rep.frame);
    label(true);
    var t0=null,DUR=950;
    function tick(ts){
      if(t0===null)t0=ts;
      var t=Math.min(1,(ts-t0)/DUR),e=t*(2-t); // ease-out
      fades.forEach(function(f,i){viewer.setFade(i,f[0]+(f[1]-f[0])*e)});
      state.redraw();
      if(t<1){anim=requestAnimationFrame(tick)}
      else{anim=null;viewer.load(specs(rep.idx),rep.frame);
        state.redraw()}
    }
    anim=requestAnimationFrame(tick);
  };
  rep.next=function(){rep.stop();rep.go(rep.idx+1)};
  rep.prev=function(){rep.stop();rep.go(rep.idx-1)};
  rep.open=function(h){ // false when there is nothing to replay
    if(!viewer)viewer=makeViewer(o.canvas,state);
    var c=walkChainFor(h);
    rep.all=c.all;rep.chain=c.steps;
    // need >=2 steppable frames AND the chain must reach the candidate
    if(!viewer||rep.chain.length<2||
       rep.chain[rep.chain.length-1]!==h){
      rep.chain=[];rep.frame=null;
      return false;
    }
    rep.stop();
    rep.idx=0;
    rep.frame=chainFrame(rep.chain);
    viewer.load(specs(0),rep.frame);
    state.reset();
    if(o.timeline){
      // timeline: play button + one thumbnail per lineage step
      // (meta values are trusted generator output: paths, hex, numbers)
      var stepIdx={};
      rep.chain.forEach(function(sh,si){stepIdx[sh]=si});
      var tp=['<button class="wplay" title="play">&#9654;</button>'];
      rep.all.forEach(function(th){
        var tm=WMETA[th]||{},ti=stepIdx[th];
        var lab=th===BASELINE?"base":"g"+tm.g;
        var tt=th+(th===BASELINE?" · baseline":"")+
          (tm.f?" · "+tm.f+" Wh/km":" · invalid");
        var inner=(tm.i?'<img src="'+tm.i+'" alt="'+th+
          '" loading="lazy" decoding="async">':"")+
          "<span>"+lab+"</span>";
        if(ti===undefined){ // ancestor without an embedded 3D model
          tp.push('<span class="wthumb off" title="'+tt+
            ' · no 3D model">'+inner+"</span>");
        }else{
          tp.push('<button class="wthumb" data-k="'+ti+'" title="'+tt+
            '">'+inner+"</button>");
        }
      });
      o.timeline.innerHTML=tp.join("");
      o.timeline.querySelectorAll(".wthumb").forEach(function(b){
        b.addEventListener("click",function(){
          rep.stop();rep.go(+b.dataset.k)});
      });
      playBtn=o.timeline.querySelector(".wplay");
      playBtn.addEventListener("click",
        function(){timer?rep.stop():rep.play()});
    }
    label();
    return true;
  };
  // release the GL context without touching chain/idx/timeline state --
  // pages that mount this off a scroll observer call this on the way
  // out, then reopenViewer() on the way back in, instead of a full
  // open() (which would rebuild the timeline and rewind to step 0)
  rep.closeViewer=function(){
    if(anim){cancelAnimationFrame(anim);anim=null}
    if(viewer){viewer.destroy();viewer=null}
  };
  rep.reopenViewer=function(canvas){
    if(viewer||!rep.chain.length)return false;
    if(canvas)o.canvas=canvas;
    viewer=makeViewer(o.canvas,state);
    if(!viewer)return false;
    viewer.load(specs(rep.idx),rep.frame);
    state.redraw();
    return true;
  };
  return rep;
}

// the trace's MEAN attitude (same basis reconstruction the replay
// uses per frame): the pose a steady CFD solution is valid for. The
// flow field anchors here -- world-fixed -- while the craft oscillates
// within it.
function meanPose(d){
  var n=d.x.length,sx=0,sy=0,sz=0;
  for(var i=0;i<n;i++){sx+=d.tx[i];sy+=d.ty[i];sz+=d.tz[i]}
  var tm=Math.hypot(sx,sy,sz)||1;
  var tx=sx/tm,ty=sy/tm,tz=sz/tm;
  var hx=d.x[n-1]-d.x[0],hy=d.y[n-1]-d.y[0];
  var hm=Math.hypot(hx,hy)||1;hx/=hm;hy/=hm;
  var dot=hx*tx+hy*ty;
  var bx=[hx-dot*tx,hy-dot*ty,-dot*tz];
  var bm=Math.hypot(bx[0],bx[1],bx[2])||1;
  bx=[bx[0]/bm,bx[1]/bm,bx[2]/bm];
  var by=[ty*bx[2]-tz*bx[1],tz*bx[0]-tx*bx[2],tx*bx[1]-ty*bx[0]];
  return [bx[0],bx[1],bx[2],by[0],by[1],by[2],tx,ty,tz];
}

window.AL={makeState:makeState,makeViewer:makeViewer,
  decodeBlob:decodeBlob,ensureBlobs:ensureBlobs,ensureFlight:ensureFlight,
  ensureFlowLines:ensureFlowLines,ensurePressure:ensurePressure,
  blobAvailable:blobAvailable,FLIGHTS:FLIGHTS,FLIGHT_SRC:FLIGHT_SRC,
  WMETA:WMETA,BASELINE:BASELINE,DEF_YAW:DEF_YAW,DEF_PITCH:DEF_PITCH,
  walkChainFor:walkChainFor,chainFrame:chainFrame,trailSpecs:trailSpecs,
  makeReplay:makeReplay,liveCards:liveCards,meanPose:meanPose,
  freshCanvas:freshCanvas,lazySection:lazySection};
})();
"""  # noqa: E501  -- written verbatim to viewer.js


VIEWER_JS = r"""
(function(){
"use strict";
// page script for the research log's 3D overlays; the engine
// (makeState/makeViewer/blobs/replay) lives in the shared viewer.js
var AL=window.AL;
var makeState=AL.makeState,makeViewer=AL.makeViewer,
    decodeBlob=AL.decodeBlob,ensureBlobs=AL.ensureBlobs,
    ensureFlight=AL.ensureFlight,blobAvailable=AL.blobAvailable,
    FLIGHTS=AL.FLIGHTS,FLIGHT_SRC=AL.FLIGHT_SRC,BASELINE=AL.BASELINE;
// ---- overlay tabs: full kit, evolved parts, ancestor vs candidate
// (synced, evolved parts only), evolution-difference superimposition
var ovl=document.getElementById("ovl");
if(!ovl)return;
var soloState=makeState(),evoState=makeState(),cmpState=makeState(),
    diffState=makeState(1.2), // near top-down: plan-shape reads best
    fullState=makeState(1.2),
    flState=makeState(0.35);  // low chase-cam pitch: tilt reads best
var soloV=null,evoV=null,cmpA=null,cmpB=null,diffV=null,
    fullV=null,flV=null,flVB=null,current=null,pendingTab=null;
// the replay tab is the shared engine component wired to overlay DOM
var rep=AL.makeReplay({canvas:document.getElementById("ovl-walk"),
  timeline:document.getElementById("walk-tl"),
  label:document.getElementById("walk-lab"),
  prev:document.getElementById("walk-prev"),
  next:document.getElementById("walk-next")});
function ensureViewers(){
  if(!soloV)soloV=makeViewer(document.getElementById("ovl-solo"),soloState);
  if(!evoV)evoV=makeViewer(document.getElementById("ovl-evo"),evoState);
  if(!cmpA)cmpA=makeViewer(document.getElementById("ovl-anc"),cmpState);
  if(!cmpB)cmpB=makeViewer(document.getElementById("ovl-cur"),cmpState);
  if(!diffV)diffV=makeViewer(document.getElementById("ovl-diff"),diffState);
  if(!fullV)fullV=makeViewer(document.getElementById("ovl-full"),fullState);
  if(!flV)flV=makeViewer(document.getElementById("ovl-flight"),flState,
                         {flowLines:56});
  // the ancestor split pane shares flState -> both replays orbit in sync
  if(!flVB)flVB=makeViewer(document.getElementById("ovl-flight-b"),flState,
                           {flowLines:56});
}
function redrawAll(){soloState.redraw();evoState.redraw();
  cmpState.redraw();diffState.redraw();rep.redraw();
  fullState.redraw();flState.redraw()}

// ---- flight tab: replay the actual scored flight from sim telemetry.
// Attitude = the recorded thrust vector (body z) + heading from motion;
// screen-space streaks visualize the relative wind (and rain) the frame
// actually experienced, gusts included.
var FL={hash:null,data:null,scen:null,defScen:null,t:0,playing:false,
        speed:8,last:null,hx:1,hy:0};
// second channel: the baseline flying the SAME scenario (identical
// gust seeds), posed from its own telemetry but driven by the shared
// clock FL.t so the two replays stay in sync
var FLB={hash:null,data:null,on:false,loaded:null,hx:1,hy:0,theta:0,
         anim:null};
function flPlaySet(on){
  FL.playing=on;
  var b=document.getElementById("fl-play");
  if(b)b.innerHTML=on?"&#10074;&#10074;":"&#9654;";
  if(on){FL.last=null;requestAnimationFrame(flTick)}
}
function flPause(){FL.playing=false;
  var b=document.getElementById("fl-play");if(b)b.innerHTML="&#9654;"}
function flTick(ts){
  if(!FL.playing||!FL.data)return;
  if(FL.last===null)FL.last=ts;
  var dtf=Math.min((ts-FL.last)/1000,0.1);
  FL.last=ts;
  var dur=FL.data.x.length/FL.data.hz;
  FL.t+=dtf*FL.speed;
  if(FL.t>=dur)FL.t=0; // loop the mission
  flShow(dtf);
  requestAnimationFrame(flTick);
}
// pose one channel's viewer from its telemetry at the shared clock FL.t
// (each flight clamps to its own length -- durations can differ slightly)
function flPoseData(d,V,S,dtf){
  var n=d.x.length,fx=Math.min(FL.t*d.hz,n-1.001);
  var i=Math.floor(fx),j=Math.min(i+1,n-1),f0=fx-i;
  function L(ch){var a=d[ch];return a[i]*(1-f0)+a[j]*f0}
  // -- attitude: body z = thrust vector, body x follows the motion
  var tx=L("tx"),ty=L("ty"),tz=L("tz");
  var tm=Math.hypot(tx,ty,tz)||1;tx/=tm;ty/=tm;tz/=tm;
  var i0=Math.max(0,i-1),i1=Math.min(n-1,i+1);
  var hx0=d.x[i1]-d.x[i0],hy0=d.y[i1]-d.y[i0],hm=Math.hypot(hx0,hy0);
  // the out-and-back mission reverses ground-track heading by exactly
  // 180 degrees at the turnaround (and again at the loop restart) --
  // a straight-line reciprocating path, not a curve, so the raw
  // position-derivative heading flips sign in a single sample. Turning
  // that into a hard instantaneous snap read as a bug (and looked like
  // it was caused by whatever the viewer was doing at that moment, since
  // it has no visibility into the telemetry clock). Slew-limit the
  // heading ANGLE instead of copying the raw vector, so a reversal reads
  // as a fast continuous turn.
  if(hm>=1e-4){
    var hxN=hx0/hm,hyN=hy0/hm;
    var curAng=Math.atan2(S.hy||0,S.hx||1),tgtAng=Math.atan2(hyN,hxN);
    var dAng=((tgtAng-curAng+Math.PI)%(2*Math.PI)+2*Math.PI)%(2*Math.PI)-Math.PI;
    // slower than it looks like it needs to be: this is time-based so
    // it's continuous regardless of frame rate, but a device under
    // load can drop several frames in a row, and a fast cap means most
    // of the turn happens in that one gap with nothing rendered in
    // between -- which reads as an instant snap, not a turn
    var maxStep=(dtf||0.016)*2.5;
    dAng=Math.max(-maxStep,Math.min(maxStep,dAng));
    var newAng=curAng+dAng;
    S.hx=Math.cos(newAng);S.hy=Math.sin(newAng);
  }
  var hx=S.hx||1,hy=S.hy||0;
  var dot=hx*tx+hy*ty;
  var bx=[hx-dot*tx,hy-dot*ty,-dot*tz];
  var bm=Math.hypot(bx[0],bx[1],bx[2])||1;
  bx=[bx[0]/bm,bx[1]/bm,bx[2]/bm];
  var by=[ty*bx[2]-tz*bx[1],tz*bx[0]-tx*bx[2],tx*bx[1]-ty*bx[0]];
  // NOT applied to the model's displayed rotation -- that's camera-orbit
  // only, always, so a user's drag is never fought or overridden by the
  // craft's own flight attitude. Kept only as data: the wind/pressure
  // angle-of-attack blend needs to know which way the body is actually
  // pointed to pick the right pre-solved CFD sweep angle.
  V.telemetryR=[bx[0],bx[1],bx[2],by[0],by[1],by[2],tx,ty,tz];
  // -- spinning rotors: display rate proportional to the telemetry RPM,
  //    diagonal pairs counter-rotating. Fast enough to strobe like a
  //    filmed prop; true 9k rpm would only alias worse.
  S.theta=(S.theta||0)+L("rpm")*0.0035*(dtf||0.016);
  V.setPropAngle(S.theta);
  return {i:i,i0:i0,i1:i1,fx:fx,L:L,tz:tz};
}
function flHudHTML(d,p,withT){
  var L=p.L,i=p.i,i0=p.i0,i1=p.i1;
  var air=Math.hypot(L("wx"),L("wy"),L("wz"));
  var gs=0;
  if(i1>i0)gs=Math.hypot(d.x[i1]-d.x[i0],d.y[i1]-d.y[i0])*d.hz/(i1-i0);
  var dist=0,px=d.x[0];
  for(var k2=1;k2<=i;k2++){dist+=Math.abs(d.x[k2]-px);px=d.x[k2]}
  var tilt=Math.acos(Math.max(-1,Math.min(1,p.tz)))*57.296;
  return (withT?"t <b>"+FL.t.toFixed(1)+"</b> s · ":"")+
    Math.round(dist)+" m flown\n"+
    "ground <b>"+gs.toFixed(1)+"</b> m/s · air <b>"+air.toFixed(1)+
    "</b> m/s · tilt <b>"+tilt.toFixed(0)+"&deg;</b>\n"+
    "rotors <b>"+Math.round(L("rpm")).toLocaleString()+
    "</b> rpm · <b>"+Math.round(L("pw"))+"</b> W · pack <b>"+
    L("vt").toFixed(1)+"</b> V\n"+
    (d.lim[i]?'<span class="warn">THRUST LIMITED</span>':"");
}
function flShow(dtf){
  var d=FL.data;if(!d)return;
  var p=flPoseData(d,flV,FL,dtf);
  var pb=(FLB.on&&FLB.data&&flVB)?flPoseData(FLB.data,flVB,FLB,dtf):null;
  // wind channel: streamlines of the relative wind each pane is flying
  if(flV)flV.windUpdate([p.L("wx"),p.L("wy"),p.L("wz")],dtf||0);
  if(flVB)flVB.windUpdate(pb?[pb.L("wx"),pb.L("wy"),pb.L("wz")]:[0,0,0],
                          dtf||0);
  flState.redraw();
  // -- HUD (one per pane; the ancestor omits the shared clock line)
  var hud=document.getElementById("fl-hud");
  if(hud)hud.innerHTML=flHudHTML(d,p,true);
  var hudB=document.getElementById("flb-hud");
  if(hudB)hudB.innerHTML=pb?flHudHTML(FLB.data,pb,false):"";
  var sc=document.getElementById("fl-scrub");
  if(sc&&document.activeElement!==sc)
    sc.value=Math.round(999*p.fx/(d.x.length-1));
  var tl=document.getElementById("fl-time");
  if(tl){
    var du=d.x.length/d.hz;
    var fmt=function(s9){var m9=Math.floor(s9/60);
      return m9+":"+("0"+Math.floor(s9-m9*60)).slice(-2)};
    tl.textContent=fmt(FL.t)+" / "+fmt(du);
  }
}
function flbLab(){
  var el=document.getElementById("flb-lab");
  if(!el)return;
  var pd=FLB.data;
  el.textContent=!FLB.hash?"":
    pd?(pd.valid?(pd.whkm!=null?"· "+pd.whkm.toFixed(2)+" Wh/km":""):
        "· FAILED: "+(pd.reason||"")):
    "· no replay for this scenario";
}
function flbLoad(){ // the ancestor mesh is scenario-independent: load once
  if(!FLB.hash||!flVB)return;
  if(FLB.loaded!==FLB.hash){
    flVB.load([{id:"m-"+FLB.hash,propSpin:true,mono:true}]);
    FLB.loaded=FLB.hash;
  }
  flbLab();
}
function flSplitSet(on){
  FLB.on=on;
  var body=ovl.querySelector('.ovl-body[data-tab="flight"]');
  var pane=body?body.querySelector(".fl-b"):null;
  var b=document.getElementById("fl-split-btn");
  if(b){b.classList.toggle("on",on);
    b.textContent=on?"hide baseline":"vs baseline"}
  if(on)flbLoad();
  if(!body||!pane)return;
  body.classList.toggle("fl-split",on);
  // slide driven from JS, not a CSS transition: the replay's rAF loop
  // can starve the main-thread style recalc a transition needs, leaving
  // the pane stuck mid-slide -- and per-frame inline flex-basis keeps
  // both canvases resizing and redrawing in lockstep anyway
  if(FLB.anim){cancelAnimationFrame(FLB.anim);FLB.anim=null}
  var from=parseFloat(pane.style.flexBasis)||0,to=on?50:0,t0=null,DUR=380;
  function anim(ts){
    if(t0===null)t0=ts;
    var t=Math.min(1,(ts-t0)/DUR),e=t*(2-t); // ease-out
    pane.style.flexBasis=(from+(to-from)*e)+"%";
    if(!FL.playing)flShow(0);else flState.redraw();
    FLB.anim=t<1?requestAnimationFrame(anim):null;
  }
  FLB.anim=requestAnimationFrame(anim);
}
function flOpen(scen){
  if(ovl.classList.contains("open")&&ovl.classList.contains("perf"))
    history.replaceState(null,"","#perf-"+FL.hash+"/"+scen);
  // real CFD streamlines where a payload exists (falls back to the
  // analytic field otherwise); wantScen guards a quick tab switch.
  // The lines anchor at the trace's MEAN attitude (fd needs pd), so
  // the wind stays world-fixed while the craft oscillates within it.
  FL.wantScen=scen;
  var flowA=AL.ensureFlowLines(FL.hash,scen);
  var flowB=FLB.hash?AL.ensureFlowLines(FLB.hash,scen)
                    :Promise.resolve(null);
  if(!FLB.hash&&flVB)flVB.setFlowLines(null);
  var jobs=[ensureFlight(FL.hash,scen)];
  if(FLB.hash)jobs.push(ensureFlight(FLB.hash,scen));
  Promise.all(jobs).then(function(){
    var pd=FLIGHTS[FL.hash+"|"+scen];
    if(!pd)return;
    flowA.then(function(fd){
      if(flV&&FL.wantScen===scen)
        flV.setFlowLines(fd,fd?AL.meanPose(pd):null)});
    var pdb=FLB.hash?FLIGHTS[FLB.hash+"|"+scen]:null;
    flowB.then(function(fd){
      if(flVB&&FL.wantScen===scen)
        flVB.setFlowLines(fd,fd&&pdb?AL.meanPose(pdb):null)});
    FL.data=pd;FL.scen=scen;FL.t=0;FL.hx=1;FL.hy=0;
    document.querySelectorAll("#perf-tabs button").forEach(function(b){
      b.classList.toggle("on",b.dataset.scen===scen)});
    flV.load([{id:"m-"+FL.hash,propSpin:true,mono:true}]);
    FL.theta=0;
    var lab=pd.valid?(pd.whkm!=null?pd.whkm.toFixed(2)+" Wh/km":""):
      "FAILED: "+(pd.reason||"");
    document.getElementById("fl-lab").textContent=lab;
    FLB.data=FLB.hash?(FLIGHTS[FLB.hash+"|"+scen]||null):null;
    FLB.hx=1;FLB.hy=0;FLB.theta=0;
    if(FLB.on)flbLoad();else flbLab();
    flPlaySet(true);
  });
}
(function(){
  var pb=document.getElementById("fl-play");
  if(pb)pb.addEventListener("click",function(){
    FL.playing?flPause():flPlaySet(true)});
  var sb=document.getElementById("fl-speed");
  if(sb)sb.addEventListener("click",function(){
    FL.speed=FL.speed>=32?1:FL.speed*(FL.speed>=8?4:8);
    sb.innerHTML=FL.speed+"&times;"});
  var sc=document.getElementById("fl-scrub");
  if(sc)sc.addEventListener("input",function(){
    if(!FL.data)return;
    FL.t=(+sc.value/999)*(FL.data.x.length/FL.data.hz);
    if(!FL.playing)flShow(0.016);
  });
  var sb2=document.getElementById("fl-split-btn");
  if(sb2)sb2.addEventListener("click",function(){
    if(!sb2.disabled)flSplitSet(!FLB.on)});
})();
function setTab(name){
  if(name!=="walk")rep.stop();
  if(name!=="flight")flPause();
  else if(FL.hash&&!FL.data&&FL.defScen)flOpen(FL.defScen);
  ovl.querySelectorAll(".ovl-tabs button").forEach(function(b){
    b.classList.toggle("on",b.dataset.tab===name)});
  ovl.querySelectorAll(".ovl-body").forEach(function(b){
    b.classList.toggle("on",b.dataset.tab===name)});
  // deep link: the URL always names the open candidate + tab, so any
  // view can be copied and shared (perf mode is stamped by flOpen,
  // whose scenario is the more useful coordinate there)
  if(current&&ovl.classList.contains("open")&&
     !ovl.classList.contains("perf"))
    history.replaceState(null,"","#ovl-"+current.mesh.slice(2)+"/"+name);
  // the freshly shown canvas needs layout to settle before it has a size
  requestAnimationFrame(redrawAll);
  setTimeout(redrawAll,60);
  setTimeout(redrawAll,200);
}
function openOverlay(d,mode){
  current=d;
  var perf=mode==="perf";
  ensureViewers();
  if(!soloV)return; // no webgl
  ovl.classList.add("open");
  ovl.classList.toggle("perf",perf);
  ovl.classList.toggle("inv",d.setter==="1");
  ovl.classList.toggle("claude",d.claude==="1");
  ovl.classList.toggle("failed",d.failed==="1");
  document.body.style.overflow="hidden";
  // hash and fit are trusted generator output (hex + number)
  ovl.querySelector(".ovl-bar .hash").innerHTML=
    'candidate <span class="h">'+(d.title||"")+"</span>"+
    (d.failed==="1"?' &middot; <span class="num">failed design</span>':
     (d.fit?' &middot; <span class="num">'+d.fit+"</span>&thinsp;Wh/km":""));
  soloV.loadBlob(d.mesh);
  soloState.reset();
  var evoBtn=ovl.querySelector('button[data-tab="evolved"]');
  var cmpBtn=ovl.querySelector('button[data-tab="compare"]');
  var diffBtn=ovl.querySelector('button[data-tab="diff"]');
  var hasAnc=d.ancestor&&blobAvailable(d.ancestor)&&d.ancestor!==d.mesh;
  var meshEv=decodeBlob(d.mesh),ancEv=hasAnc?decodeBlob(d.ancestor):null;
  if(meshEv&&meshEv.ev){
    evoBtn.disabled=false;
    evoV.load([{id:d.mesh,evolved:true}]);
    evoState.reset();
  }else{
    evoBtn.disabled=true;
  }
  if(hasAnc){
    cmpBtn.disabled=false;
    // evolved parts only when both blobs carry the subset: the fixed kit
    // is identical anyway and hides what actually changed
    if(meshEv&&meshEv.ev&&ancEv&&ancEv.ev){
      cmpA.load([{id:d.ancestor,evolved:true}]);
      cmpB.load([{id:d.mesh,evolved:true}]);
    }else{
      cmpA.loadBlob(d.ancestor);cmpB.loadBlob(d.mesh);
    }
    document.getElementById("anc-hash").textContent=d.anctitle||"";
    document.getElementById("cur-hash").textContent=
      (d.title||"")+(d.fit?" · "+d.fit:"");
    cmpState.reset();
  }else{
    cmpBtn.disabled=true;
  }
  if(hasAnc&&meshEv&&meshEv.ev&&ancEv&&ancEv.ev){
    diffBtn.disabled=false;
    diffV.load([{id:d.mesh,evolved:true},
                {id:d.ancestor,evolved:true,ghost:true}]);
    document.getElementById("diff-hash").textContent=(d.title||"")+
      (d.fit?" · "+d.fit:"")+"  vs  "+(d.anctitle||"");
    diffState.reset();
  }else{
    diffBtn.disabled=true;
  }
  var walkBtn=ovl.querySelector('button[data-tab="walk"]');
  var fullBtn=ovl.querySelector('button[data-tab="fulldiff"]');
  var wh=d.mesh.slice(2); // "m-<hash>" -> hash
  if(rep.open(wh)){
    walkBtn.disabled=false;
    // lineage trail: the shared engine grades the ghosts; the replay's
    // chain + camera frame are reused so both tabs agree exactly
    fullBtn.disabled=false;
    fullV.load(AL.trailSpecs(rep.chain),rep.frame);
    var n=rep.chain.length,nAll=rep.all.length-1;
    document.getElementById("full-hash").textContent=(d.title||"")+
      (d.fit?" · "+d.fit:"")+"  vs  "+nAll+" prior frame"+(nAll>1?"s":"")+
      (BASELINE&&BASELINE!==wh?" incl. the baseline":"")+
      (nAll>n-1?" ("+(n-1)+" with 3D)":"");
    fullState.reset();
  }else{
    walkBtn.disabled=true;
    fullBtn.disabled=true;
  }
  // -- performance overlay: the weather scenarios ARE the tabs (only
  //    champions/setters have telemetry payloads; the detail-card button
  //    is disabled for everyone else)
  FL.hash=d.mesh.slice(2);FL.data=null;FL.scen=null;flPause();
  // baseline split view: needs the baseline's mesh AND telemetry (the
  // baseline is a best-so-far setter, so its flights are always
  // curated); starts slid away
  var ancH=(hasAnc&&d.ancestor!==d.mesh)?d.ancestor.slice(2):null;
  FLB.hash=(ancH&&FLIGHT_SRC[ancH])?ancH:null;
  FLB.data=null;FLB.on=false;FLB.loaded=null;
  if(FLB.anim){cancelAnimationFrame(FLB.anim);FLB.anim=null}
  var flBody=ovl.querySelector('.ovl-body[data-tab="flight"]');
  if(flBody){
    flBody.classList.remove("fl-split");
    var flbPane=flBody.querySelector(".fl-b");
    if(flbPane)flbPane.style.flexBasis="";
  }
  var splitBtn=document.getElementById("fl-split-btn");
  if(splitBtn){
    splitBtn.disabled=!FLB.hash;
    splitBtn.classList.remove("on");
    splitBtn.textContent="vs baseline";
    splitBtn.title=FLB.hash?
      "slide in the baseline flying the same weather, in sync":
      "no flight telemetry for the baseline";
  }
  var ancCap=document.getElementById("flb-anc");
  if(ancCap)ancCap.textContent=FLB.hash?(d.anctitle||""):"";
  flbLab();
  var fsc=FLIGHT_SRC[FL.hash]||{},fkeys=Object.keys(fsc);
  var pt=document.getElementById("perf-tabs");
  if(flV&&fkeys.length){
    FL.defScen=fkeys.indexOf("calm_warm")>=0?"calm_warm":fkeys[0];
    pt.innerHTML=fkeys.map(function(s2){
      return '<button data-scen="'+s2+'">'+
        s2.replace(/_/g," ")+"</button>"}).join("");
    pt.querySelectorAll("button").forEach(function(b){
      b.addEventListener("click",function(){flOpen(b.dataset.scen)});
    });
  }else{
    FL.defScen=null;
    pt.innerHTML="";
  }
  // a deep link may name the tab (evolution) or scenario (performance)
  // to land on; fall back to the default when it is unknown or disabled
  var want=pendingTab;pendingTab=null;
  if(perf){
    if(want&&fsc[want])FL.defScen=want;
    setTab("flight");
  }else{
    var wb=want?ovl.querySelector(
      '#evo-tabs button[data-tab="'+want+'"]'):null;
    setTab(wb&&!wb.disabled?want:"solo");
  }
}
function closeOverlay(){
  rep.stop();
  flPause();
  ovl.classList.remove("open");
  document.body.style.overflow="";
  // leave a plain card anchor behind so the URL stays meaningful
  if(current)history.replaceState(null,"","#d-"+current.mesh.slice(2));
}
ovl.querySelectorAll(".ovl-tabs button").forEach(function(b){
  b.addEventListener("click",function(){if(!b.disabled)setTab(b.dataset.tab)});
});
document.getElementById("ovl-close").addEventListener("click",closeOverlay);
document.addEventListener("keydown",function(e){
  if(e.key==="Escape")closeOverlay()});
function openFromPeek(img,mode){
  var d={mesh:img.dataset.mesh,ancestor:img.dataset.ancestor,
         title:img.dataset.title,anctitle:img.dataset.anctitle,
         fit:img.dataset.fit,setter:img.dataset.setter,
         claude:img.dataset.claude,failed:img.dataset.failed};
  // prefetch everything the overlay's tabs will decode synchronously:
  // the candidate, its lineage root, and the full replay chain
  var need=[d.mesh,d.ancestor];
  AL.walkChainFor(d.mesh.slice(2)).steps.forEach(
    function(h){need.push("m-"+h)});
  img.classList.add("busy");
  ensureBlobs(need).then(function(){
    img.classList.remove("busy");
    openOverlay(d,mode);
  });
}
document.querySelectorAll(".vbtns button").forEach(function(bt){
  bt.addEventListener("click",function(){
    var img=bt.closest(".viewer").querySelector("img.peek");
    if(img)openFromPeek(img,bt.dataset.mode);
  });
});
// the cards themselves go live 3D as they scroll into view -- fully
// interactive in place; the buttons are the way into the overlay
AL.liveCards();
// deep links: #ovl-<hash>/<tab> (evolution) and #perf-<hash>/<scenario>
// (performance) reopen the shared view on load; plain #d-<hash> anchors
// keep their native scroll behavior
function openFromHash(){
  var m=location.hash.match(/^#(ovl|perf)-([0-9a-f]+)(?:\/([\w-]+))?$/);
  if(!m)return;
  var img=document.querySelector('img.peek[data-mesh="m-'+m[2]+'"]');
  if(!img)return;
  var card=document.getElementById("d-"+m[2]);
  if(card)card.scrollIntoView(); // the card sits behind when esc closes
  pendingTab=m[3]||null;
  openFromPeek(img,m[1]==="perf"?"perf":"evo");
}
openFromHash();
// quick view presets act on whichever tab is showing
// nose (FPV camera) = +X in mesh space; yaw/pitch pairs put it facing
// the viewer (front), pointing left/right in profile, or up in plan views
// top/bottom sit just short of the pole (+-1.55, not +-PI/2 exactly) --
// same reason the drag clamp does: landing exactly on it means the
// very next drag move snaps back off it
var VIEWS={front:[Math.PI/2,0],left:[Math.PI,0],right:[0,0],
           top:[-Math.PI/2,1.55],bottom:[Math.PI/2,-1.55]};
function activeState(){
  if(ovl.classList.contains("perf"))return flState;
  var b=ovl.querySelector(".ovl-tabs button.on");
  var t=b?b.dataset.tab:"solo";
  return t==="compare"?cmpState:t==="diff"?diffState:
         t==="walk"?rep.state:t==="fulldiff"?fullState:
         t==="evolved"?evoState:soloState;
}
document.getElementById("walk-prev").addEventListener("click",rep.prev);
document.getElementById("walk-next").addEventListener("click",rep.next);
document.addEventListener("keydown",function(e){
  if(!ovl.classList.contains("open")||!rep.chain.length)return;
  var b=ovl.querySelector(".ovl-tabs button.on");
  if(!b||b.dataset.tab!=="walk")return;
  if(e.key==="ArrowRight"){e.preventDefault();rep.next()}
  if(e.key==="ArrowLeft"){e.preventDefault();rep.prev()}
});
ovl.querySelectorAll(".ovl-views button").forEach(function(b){
  b.addEventListener("click",function(){
    var st=activeState(),v=b.dataset.view;
    st.panX=0;st.panY=0;
    if(v==="default"){st.reset();return}
    if(v==="fit"){
      var zs=[];
      st.viewers.forEach(function(vv){var z=vv.fitZoom();if(z)zs.push(z)});
      st.zoom=zs.length?Math.max(0.3,Math.min(8,Math.min.apply(null,zs))):1.0;
    }else{st.yaw=VIEWS[v][0];st.pitch=VIEWS[v][1]}
    st.redraw();
  });
});
window.addEventListener("resize",function(){
  if(ovl.classList.contains("open"))redrawAll();
});
// auto-refresh while the run is live -- but never kill an open overlay.
// Only when viewed locally (file:// or localhost): the published GitHub
// Pages copy is a frozen report where nothing new can fly in. Pages
// that opt out (the landing: it would reset the replay and tree pin)
// set NO_LIVE_RELOAD before this script.
if(!window.NO_LIVE_RELOAD&&
   (location.protocol==="file:"||location.hostname==="localhost"||
    location.hostname==="127.0.0.1")){
  setInterval(function(){
    if(!ovl.classList.contains("open"))location.reload();
  },30000);
}
// progress chart: click any marker to jump to that candidate's detail card
document.querySelectorAll(".chart-card [data-h]").forEach(function(el){
  el.addEventListener("click",function(){
    var t=document.getElementById("d-"+el.dataset.h);
    if(t)t.scrollIntoView({behavior:"smooth",block:"start"});
    location.hash="d-"+el.dataset.h;
  });
});
})();
"""


def _fmt(x: float | None, digits: int = 3) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "&#8734;"  # infinity
    return f"{x:.{digits}f}"


def _rel(results_dir: Path, p: str | None) -> str:
    if not p:
        return ""
    try:
        return str(Path(p).relative_to(results_dir))
    except ValueError:
        return p


def _bottom_png_for(results_dir: Path, png_path: str | None) -> str | None:
    """Relative path of the from-below still; backfilled from the viewer
    blob for candidates built before bottom views existed."""
    if not png_path:
        return None
    p = Path(png_path)
    bottom = p.with_name(p.stem + "_bottom.png")
    if not bottom.exists():
        blob_path = p.with_suffix(".mesh.json")
        blob_path = Path(str(p)[:-4] + ".mesh.json")
        if not blob_path.exists():
            return None
        try:
            _render_bottom_from_blob(blob_path, bottom)
        except Exception:
            return None
    return _rel(results_dir, str(bottom))


def _render_bottom_from_blob(blob_path: Path, out_path: Path) -> None:
    """Rebuild the from-below still using the decimated viewer blob (used
    only to backfill runs that predate bottom views)."""
    import base64

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    d = json.loads(blob_path.read_text())
    verts = np.frombuffer(base64.b64decode(d["v"]), dtype=np.float32).reshape(-1, 3)
    dtype = np.uint16 if d["i"] == "u16" else np.uint32
    faces = np.frombuffer(base64.b64decode(d["f"]), dtype=dtype).reshape(-1, 3)
    fc = np.frombuffer(base64.b64decode(d["fc"]), dtype=np.uint8)
    pal = np.array(d["p"], dtype=float)
    colors = pal[fc]
    rgba = np.column_stack([colors[:, :3] / 255.0, colors[:, 3]])
    dpi = 90
    fig = plt.figure(figsize=(440 / dpi, 440 / dpi), dpi=dpi)
    ax = fig.add_subplot(111, projection="3d")
    coll = Poly3DCollection(verts[faces], facecolors=rgba, zsort="average")
    coll.set_linewidth(0.0)
    ax.add_collection3d(coll)
    half = 0.235
    ax.set_xlim(-half, half); ax.set_ylim(-half, half); ax.set_zlim(-half, half)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=-82, azim=-90)
    ax.set_axis_off()
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    fig.savefig(out_path, dpi=dpi, facecolor="#fffff8")
    plt.close(fig)


def _oldest_ancestor(cands: dict, h: str) -> str | None:
    """Earliest-born ancestor across the FULL ancestry (both parents) --
    a primary-line walk dead-ends early when parent_a is a parentless
    designer/immigrant while the deep lineage runs through parent_b."""
    seen: set[str] = set()
    stack = [h]
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        c = cands.get(cur)
        if c is None:
            continue
        for p in (c["parent_a"], c["parent_b"]):
            if p and p in cands:
                stack.append(p)
    seen.discard(h)
    if not seen:
        return None
    return min(seen, key=lambda x: (cands[x]["generation_born"] or 0, x))


def _mesh_blob_for(results_dir: Path, png_path: str | None) -> str | None:
    if not png_path:
        return None
    p = Path(png_path).with_suffix(".mesh.json")  # hash.png -> hash.mesh.json
    if p.exists():
        try:
            return p.read_text()
        except OSError:
            return None
    return None


def _mesh_js_for(results_dir: Path, png_path: str | None) -> str | None:
    """Relative URL of the candidate's lazy-load mesh script, writing (or
    refreshing) `<hash>.mesh.js` -- a JSONP-style wrapper around the
    .mesh.json payload -- next to it. <script src> injection is the one
    loading mechanism that works over BOTH file:// (where fetch() is
    CORS-blocked) and GitHub Pages, which is what lets index.html stay
    small instead of inlining every candidate's mesh."""
    if not png_path:
        return None
    p = Path(png_path).with_suffix(".mesh.json")
    if not p.exists():
        return None
    js = p.with_suffix(".js")  # hash.mesh.json -> hash.mesh.js
    try:
        if not js.exists() or js.stat().st_mtime < p.stat().st_mtime:
            h = p.name.split(".")[0]
            js.write_text(f'airloomBlob("m-{h}",{p.read_text()});')
    except OSError:
        return None
    return _rel(results_dir, str(js))


# --------------------------------------------------------------- the chart --
def progress_chart_svg(store: Store, run_id: str,
                       target_whkm: float | None = None,
                       record_whkm: float | None = None) -> str:
    """Every candidate in evaluation order: discarded dots, a best-so-far
    step line with labeled improvements, invalid marks in a top strip, and
    generation boundaries as faint ticks. Tufte: thin rules, ink data."""
    cands = store.candidates_in_eval_order(run_id)
    if not cands:
        return ""
    fits = [store.fitness_of(r) for r in cands]
    finite = sorted(f for f in fits if math.isfinite(f))
    if not finite:
        return ""
    # conventional orientation, origin at 0/0: Wh/km grows upward from zero,
    # so "lower is better" reads as the best-so-far line stepping DOWN.
    # Cap the scale at the 95th percentile so one terrible candidate does not
    # squash the interesting region (clipped dots are drawn hollow at the top).
    hi = finite[min(len(finite) - 1, int(len(finite) * 0.95))]
    y_max = hi * 1.06
    if target_whkm:
        y_max = max(y_max, target_whkm * 1.2)
    if record_whkm:
        y_max = max(y_max, record_whkm * 1.2)
    if y_max <= 0:
        y_max = 1.0

    W, H = 1900, 500
    # tall top margin: the invalid strip lives ~100px above the finite
    # scale, in its own tinted band (a different value space)
    ml, mr, mt, mb = 64, 24, 116, 42
    pw, ph = W - ml - mr, H - mt - mb
    n = len(cands)

    def xat(i: int) -> float:
        return ml + (pw * (i + 0.5) / n)

    def yat(f: float) -> float:
        f = min(max(f, 0.0), y_max)
        return mt + ph * (1.0 - f / y_max)

    s: list[str] = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" '
                    f'font-family="Palatino,Georgia,serif">']
    # alternating generation bands (drawn first, everything else paints on
    # top): every dot -- including the invalid strip -- reads as part of its
    # generation. Even generations get an invisible rect so hovering any
    # empty band area names the generation.
    y_inv = 20  # centerline of the invalid strip up top
    band_top = y_inv - 16
    bounds: list[tuple[int, float]] = []  # (generation, left band edge)
    prev_gen = None
    for i, c in enumerate(cands):
        if c["generation_born"] != prev_gen:
            prev_gen = c["generation_born"]
            bounds.append((prev_gen, ml + pw * i / n))
    spans = [(g, x0, bounds[k + 1][1] if k + 1 < len(bounds) else ml + pw)
             for k, (g, x0) in enumerate(bounds)]
    n_in_gen: dict[int, int] = {}
    for c in cands:
        n_in_gen[c["generation_born"]] = n_in_gen.get(c["generation_born"], 0) + 1
    claude_gens = {r["generation"] for r in store.designer_rounds_for(run_id)}
    for g, x0, x1 in spans:
        if g in claude_gens:  # claude had input here: light purple band
            fill, op = "#6a4a8a", "0.13" if g % 2 else "0.09"
            note = " &#183; claude designer round"
        else:
            fill, op = "#8f8c78", "0.08" if g % 2 else "0"
            note = ""
        s.append(f'<rect x="{x0:.1f}" y="{band_top}" width="{x1 - x0:.1f}" '
                 f'height="{mt + ph - band_top:.1f}" fill="{fill}" '
                 f'opacity="{op}">'
                 f'<title>generation {g} &#183; {n_in_gen[g]} '
                 f'candidate(s){note}</title></rect>')
    # y gridlines at nice round steps, plus the zero baseline
    raw = y_max / 5.0
    mag = 10.0 ** math.floor(math.log10(raw))
    step = min((m for m in (1.0, 2.0, 2.5, 5.0, 10.0) if m * mag >= raw),
               default=10.0) * mag
    fv = 0.0
    while fv <= y_max + 1e-9:
        y = yat(fv)
        if fv == 0.0:  # the axis baseline: a firmer rule
            s.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{W - mr}" y2="{y:.1f}" '
                     f'stroke="#9b998c" stroke-width="1.2"/>')
        else:
            s.append(f'<line x1="{ml}" y1="{y:.1f}" x2="{W - mr}" y2="{y:.1f}" '
                     f'stroke="#ece9da" stroke-width="1"/>')
        label = f"{fv:g}"
        s.append(f'<text x="{ml - 10}" y="{y + 4:.1f}" text-anchor="end" '
                 f'font-size="13" fill="#9b998c">{label}</text>')
        fv += step
    # generation labels centered under their band; pivot generations keep
    # their full-height teal marker (a structural event, always drawn).
    # Labels appear only when the band is wide enough to own them.
    pivot_gens = {c["generation_born"] for c in cands if c["operator"] == "pivot"}
    for g, x0, x1 in spans:
        if g in pivot_gens:
            s.append(f'<line x1="{x0:.1f}" y1="{mt}" x2="{x0:.1f}" '
                     f'y2="{mt + ph}" stroke="#2e6e63" stroke-width="1.1" '
                     f'stroke-dasharray="5,4" opacity="0.65">'
                     f'<title>g{g}: pivot generation (plateau broken up with '
                     f'far-parent crossovers)</title></line>')
            s.append(f'<line x1="{x0:.1f}" y1="{mt + ph}" x2="{x0:.1f}" '
                     f'y2="{mt + ph + 5}" stroke="#2e6e63" stroke-width="1.6">'
                     f'<title>g{g}: pivot generation (plateau broken up with '
                     f'far-parent crossovers)</title></line>')
            s.append(f'<text x="{x0 + 3:.1f}" y="{mt + ph + 16}" font-size="11" '
                     f'font-weight="700" fill="#2e6e63">g{g}'
                     f'<title>pivot generation: plateau broken up with '
                     f'far-parent crossovers</title></text>')
        elif x1 - x0 >= 24.0:
            s.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{mt + ph + 16}" '
                     f'font-size="11" fill="#9b998c" text-anchor="middle">'
                     f'g{g}</text>')

    # invalid strip (design fails): floated well clear of the finite scale,
    # with its own infinity label on the y axis and a faint band behind it
    s.append(f'<rect x="{ml}" y="{y_inv - 16}" width="{pw}" '
             f'height="{mt - 10 - (y_inv - 16)}" fill="#8c2f1f" '
             f'opacity="0.05"/>')
    s.append(f'<text x="{ml - 10}" y="{y_inv + 1}" text-anchor="end" '
             f'font-size="15" fill="#8c2f1f">&#8734;</text>')
    # discarded dots + invalid marks; both shrink as the run grows so a
    # 100-generation chart stays legible. Past ~400 candidates the invalid
    # strip switches from x glyphs to a barcode of thin ticks.
    r_dot = max(1.0, min(2.6, 1400.0 / n))
    dense = n > 400
    for i, (c, f) in enumerate(zip(cands, fits)):
        x = xat(i)
        tip = html.escape(f"{c['hash']} g{c['generation_born']} {c['operator']}"
                          + (f" · {f:.3f}" if math.isfinite(f)
                             else f" · {c['failure_reason'] or 'invalid'}"))
        hattr = f' data-h="{c["hash"]}"'  # every marker clicks to its card
        ring = c["operator"] == "designer"  # claude-designed: purple halo
        if math.isfinite(f):
            clipped = f > hi
            fill = "#b9b6a6" if not clipped else "none"
            stroke = ' stroke="#b9b6a6" stroke-width="1.2"' if clipped else ""
            if ring:
                s.append(f'<circle cx="{x:.1f}" cy="{yat(f):.1f}" '
                         f'r="{r_dot + 2.2:.1f}" fill="none" stroke="#6a4a8a" '
                         f'stroke-width="1.4"/>')
            s.append(f'<circle{hattr} cx="{x:.1f}" cy="{yat(f):.1f}" '
                     f'r="{r_dot:.1f}" '
                     f'fill="{fill}"{stroke}><title>{tip}</title></circle>')
        elif dense:
            s.append(f'<line{hattr} x1="{x:.1f}" y1="{y_inv - 5}" x2="{x:.1f}" '
                     f'y2="{y_inv + 1}" stroke="#8c2f1f" stroke-width="0.8" '
                     f'opacity="0.7"><title>{tip}</title></line>')
        else:
            s.append(f'<text{hattr} x="{x:.1f}" y="{y_inv}" text-anchor="middle" '
                     f'font-size="12" font-weight="700" fill="#8c2f1f">'
                     f'&#215;<title>{tip}</title></text>')

    # best-so-far step line with labeled improvements; every improvement
    # keeps its dot + tooltip, but a hash label is only drawn when it has
    # ~56px of clearance from the previous label
    best = math.inf
    path: list[str] = []
    labels: list[str] = []
    flip = False
    last_label_x = -1e9
    for i, (c, f) in enumerate(zip(cands, fits)):
        if not math.isfinite(f) or f >= best:
            continue
        x, y = xat(i), yat(f)
        if not path:
            path.append(f"M{x:.1f},{y:.1f}")
        else:
            path.append(f"H{x:.1f}")
            path.append(f"V{y:.1f}")
        if c["operator"] == "designer":  # claude-designed improvement
            labels.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6.8" '
                          f'fill="none" stroke="#6a4a8a" stroke-width="1.6"/>')
        labels.append(f'<circle data-h="{c["hash"]}" cx="{x:.1f}" cy="{y:.1f}" '
                      f'r="4.4" fill="#111111">'
                      f'<title>{html.escape(c["hash"])} &#8594; {f:.3f}</title></circle>')
        if x - last_label_x >= 56:
            dy = -9 if not flip else 18
            flip = not flip
            labels.append(f'<text x="{x + 6:.1f}" y="{y + dy:.1f}" font-size="12" '
                          f'fill="#111111">{c["hash"][:6]}</text>')
            last_label_x = x
        best = f
    if path:
        path.append(f"H{W - mr}")
        s.append(f'<path d="{" ".join(path)}" fill="none" stroke="#111111" '
                 f'stroke-width="1.8"/>')
    s.extend(labels)
    if target_whkm:
        yt = yat(target_whkm)
        s.append(f'<line x1="{ml}" y1="{yt:.1f}" x2="{W - mr}" y2="{yt:.1f}" '
                 f'stroke="#8c2f1f" stroke-width="1.2" stroke-dasharray="6,4">'
                 f'<title>{target_whkm:g} &#183; minimum target (current '
                 f'7-inch long-range practice, &#8776;8 g/W)</title></line>')
        s.append(f'<text x="{ml + 8}" y="{yt - 6:.1f}" font-size="12.5" '
                 f'font-style="italic" fill="#8c2f1f">{target_whkm:g}'
                 f'<title>minimum target (current 7-inch long-range '
                 f'practice, &#8776;8 g/W)</title></text>')
    if record_whkm:
        yr = yat(record_whkm)
        s.append(f'<line x1="{ml}" y1="{yr:.1f}" x2="{W - mr}" y2="{yr:.1f}" '
                 f'stroke="#8a6a1e" stroke-width="1.1" stroke-dasharray="2,5">'
                 f'<title>{record_whkm:g} &#183; record-class stretch '
                 f'(&#8776;2 Wh/km calm cruise, Dave_C-style builds)</title></line>')
        s.append(f'<text x="{ml + 8}" y="{yr - 6:.1f}" font-size="12.5" '
                 f'font-style="italic" fill="#8a6a1e">{record_whkm:g}'
                 f'<title>record-class stretch (&#8776;2 Wh/km calm cruise, '
                 f'Dave_C-style builds)</title></text>')
    s.append(f'<text x="{ml + pw / 2}" y="{H - 8}" text-anchor="middle" '
             f'font-size="13" font-style="italic" fill="#6b6a60">'
             f'candidate # (evaluation order) &#8212; lower is better</text>')
    s.append("</svg>")
    return "".join(s)


def _lgd_item(sw: str, label: str, tip: str | None = None,
              cls: str = "lg") -> str:
    t = (f'<span class="tip"><b>{html.escape(label)}</b><br>'
         f"{tip}</span>") if tip else ""
    sw_html = f'<span class="sw">{sw}</span>' if sw else ""
    return f'<span class="{cls}">{sw_html}{label}{t}</span>'


def _lgd_dot(col: str) -> str:
    return f'<span class="dot" style="background:{col}"></span>'


def _parts_legend_html() -> str:
    """Part-color legend (evolved vs fixed kit), shown under each detail
    render and in the 3D overlay bar."""
    item, dot = _lgd_item, _lgd_dot
    fixed_tip = ("Fixed kit, identical on every candidate &mdash; drawn in "
                 "the 3D model for context only; evolution never changes it.")
    row = [
        item("", "evolved:", cls="lg gl"),
        item(dot("#8c2f1f"), "arms",
             "Evolved part: the four arms &mdash; length, width, waist, "
             "thickness and sweep genes reshape them."),
        item(dot("#34322e"), "deck plates + standoffs",
             "Evolved part: the stacked deck plates and standoffs &mdash; "
             "plate size, thickness and deck gap genes reshape them."),
        item("", "fixed kit:", cls="lg gl"),
        item(dot("#4a6fa5"), "battery", fixed_tip),
        item(dot("#5a7a52"), "FC/ESC stack", fixed_tip),
        item(dot("#8a6a1e"), "wiring/XT60", fixed_tip),
        item(dot("#55534c"), "motors", fixed_tip),
        item(dot("#d8d5c8"), "prop disks", fixed_tip),
    ]
    return '<div class="lgd parts">' + "".join(row) + "</div>"


def _chart_legend_html() -> str:
    """Centered chart legend with hover explanations, matching the
    lineage page's legend language."""
    item, dot = _lgd_item, _lgd_dot
    row1 = [
        item(dot("#b9b6a6"), "candidate",
             "One evaluated design, drawn at its aggregate energy score "
             "across all scenarios. Lower is better."),
        item('<svg width="12" height="12"><circle cx="6" cy="6" r="4.5" '
             'fill="none" stroke="#b9b6a6" stroke-width="1.4"/></svg>',
             "off scale",
             "A valid but far-off candidate above the 95th-percentile cap, "
             "drawn hollow at the top edge so one terrible design does not "
             "squash the interesting region."),
        item('<span style="display:inline-block;width:16px;'
             'border-top:2px solid #111111"></span>', "best so far",
             "Step line tracking the lowest energy score reached so far; "
             "each black dot is an improvement. Click one to jump to that "
             "candidate&rsquo;s detail card."),
        item('<span style="color:#8c2f1f;font-weight:700">&#215;</span>',
             "invalid (design fail)",
             "Failed a structural or geometric check and never flew the "
             "scenarios, so it has no finite score &mdash; plotted on the "
             "&#8734; row."),
        item('<span style="display:inline-block;width:14px;height:12px;'
             'background:#8f8c78;opacity:0.25"></span>', "generation",
             "Alternating shaded bands group the candidates of each "
             "generation (labeled g0, g1, &hellip; below the axis); hover a "
             "band for its candidate count."),
        item('<svg width="14" height="14"><circle cx="7" cy="7" r="3" '
             'fill="#b9b6a6"/><circle cx="7" cy="7" r="5.6" fill="none" '
             'stroke="#6a4a8a" stroke-width="1.4"/></svg>', "claude-designed",
             "A purple halo marks candidates proposed by the Claude "
             "designer; a light purple generation band means Claude had "
             "input that generation (designer round)."),
        item('<span style="color:#2e6e63;font-weight:700">g</span>',
             "pivot generation",
             "Patience ran out on a plateau: this generation was bred from "
             "far-apart parents to re-diversify the pool."),
    ]
    return '<div class="lgd">' + "".join(row1) + "</div>"


# -------------------------------------------------------------- the gallery --
def _inspiration_html(store: Store, run_id: str) -> str:
    """Collapsible block showing the user-supplied designer inspiration."""
    run = store.get_run(run_id)
    text = (run["inspiration_text"] or "").strip() if run else ""
    if not text:
        return ""
    return ('<details class="inspiration"><summary><b>designer inspiration'
            '</b> &middot; <code>'
            f'{html.escape(run["inspiration_path"] or "")}</code>'
            f'</summary><pre>{html.escape(text)}</pre></details>')


_ROUND_KIND_LABEL = {
    "opening": "opening round &mdash; gen-0 design hypotheses",
    "periodic": "scheduled round",
    "pivot": "pivot round &mdash; “take a step back” ask",
}


_OPERATOR_LABEL = [  # display order in the inputs panel
    ("carried", "elites carried over unchanged"),
    ("seed", "seeds (baseline + random probes)"),
    ("designer", "claude-designed"),
    ("crossover", "crossovers (tournament parents)"),
    ("mutation", "mutants (single parent)"),
    ("pivot", "pivot crosses (far parent)"),
    ("immigrant", "random immigrants"),
    ("cmaes", "cma-es samples"),
]


def _generation_input_html(store: Store, run_id: str, g: int, cands: dict,
                           pop_rows: list, evolution=None,
                           results_dir: Path | None = None) -> str:
    """The generation's INPUT side: how its slots were bred (operator mix),
    the GA knob values in force, and any Claude designer round -- badges,
    each proposal's fate, and the exact prompt."""
    born: dict[str, int] = {}
    carried = 0
    for r in pop_rows:
        c = cands.get(r["hash"])
        if c is None:
            continue
        if c["generation_born"] < g:
            carried += 1
        else:
            born[c["operator"]] = born.get(c["operator"], 0) + 1
    born["carried"] = carried
    pivot_bred = born.get("pivot", 0) > 0
    rnd = store.designer_round_for(run_id, g)

    out = ['<aside class="genin"><div class="ginlab">inputs</div>']
    if pivot_bred:
        out.append('<span class="badge pivot">&#10227; pivot generation '
                   '&mdash; bred with far parents after a plateau</span>')
    if rnd is not None:
        accepted = json.loads(rnd["accepted_json"])
        rejected = json.loads(rnd["rejected_json"])
        label = _ROUND_KIND_LABEL.get(rnd["kind"], rnd["kind"])
        if not accepted and not rejected:
            counts = "no usable proposals returned"
        else:
            counts = f"{len(accepted)} design(s) injected"
            if rejected:
                counts += f", {len(rejected)} rejected pre-flight"
        out.append(f'<span class="badge claude">&#10022; claude designer '
                   f'&middot; {label} &middot; {counts}</span>')

    rows = "".join(
        f'<tr><td>{label}</td><td class="num">{born[op]}</td></tr>'
        for op, label in _OPERATOR_LABEL if born.get(op))
    out.append(f'<table class="knobs">{rows}</table>')

    if evolution is not None and evolution.optimizer != "cmaes":
        from .evolution import mutation_sigma
        ga = evolution.ga
        sigma = mutation_sigma(ga, g)
        knobs = [f"mutation &sigma; {sigma:.3f} of gene range"]
        if pivot_bred:
            pt = ga.patience
            knobs.append(f"pivot &sigma; {min(max(sigma * pt.sigma_boost, sigma), 0.30):.3f} "
                         f"on {pt.pivot_fraction:.0%} of non-elite slots")
        knobs.append(f"crossover {ga.crossover_prob:.0%} &middot; "
                     f"immigrants {ga.immigrant_prob:.0%}")
        knobs.append(f"tournament k={ga.tournament_k} &middot; "
                     f"elitism {ga.elitism} &middot; "
                     f"patience {ga.patience.generations} gen")
        out.append('<div class="kline">' + "<br>".join(knobs) + "</div>")

    if rnd is not None:
        items = []

        def thumb(png_rel: str, crossed: bool) -> str:
            if not png_rel:
                return ""
            return (f'<span class="pthumbw{" xed" if crossed else ""}">'
                    f'<img class="pthumb" decoding="async" '
                    f'data-src="{html.escape(png_rel)}" '
                    'alt=""></span>')

        for a in json.loads(rnd["accepted_json"]):
            c = cands.get(a["hash"])
            png, fate, invalid = "", "", False
            if c is not None:
                png = _rel(results_dir, c["png_path"]) if results_dir else ""
                invalid = c["fitness"] is None
                if not invalid:
                    fate = (f'<span class="fate num">flew at '
                            f'{c["fitness"]:.3f}&thinsp;Wh/km</span>')
                else:
                    fate = (f'<span class="fate bad">invalid &mdash; '
                            f'{html.escape(c["failure_reason"] or "?")}'
                            "</span>")
            items.append(
                f'<li>{thumb(png, invalid)}<div class="pbody">'
                f'<a href="#d-{html.escape(a["hash"])}" '
                f'onclick="dovlClose(this)">candidate <code>'
                f'{html.escape(a["hash"][:8])}</code></a> &mdash; '
                f'{html.escape(a.get("rationale") or "(no rationale)")}'
                f"{fate}</div></li>")
        for r in json.loads(rnd["rejected_json"]):
            name = (f'candidate <code>{html.escape(r["hash"][:8])}</code>'
                    if r.get("hash") else "proposal")
            png = _rel(results_dir, r["png"]) \
                if results_dir and r.get("png") else ""
            items.append(
                f'<li class="rej">{thumb(png, True)}<div class="pbody">'
                f'{name} &mdash; rejected pre-flight '
                f'({html.escape(r.get("reason") or "?")}) &mdash; '
                f'{html.escape(r.get("rationale") or "")}</div></li>')
        if not items:  # asked, but nothing usable came back
            items.append(
                '<li class="none"><div class="pbody">claude&rsquo;s reply '
                "contained no usable genome vectors &mdash; nothing was "
                "injected and the generation proceeded with ordinary GA "
                "breeding (fail-soft)</div></li>")
        try:
            model = rnd["model"]
        except (KeyError, IndexError):
            model = None
        title = (f'&#10022; claude designer &middot; generation {g} &middot; '
                 f'{_ROUND_KIND_LABEL.get(rnd["kind"], rnd["kind"])}'
                 + (f' &middot; {html.escape(model)}' if model else ""))
        out.append(
            f'<button class="dround-open" onclick="dovlOpen(\'dovl-g{g}\')">'
            "what claude was asked, and what it proposed</button>")
        out.append(
            f'<div class="dovl" id="dovl-g{g}" '
            'onclick="if(event.target===this)dovlClose(this)">'
            '<div class="dbox">'
            f'<div class="dbar"><span class="t">{title}</span>'
            '<button class="dclose" onclick="dovlClose(this)">&#215;</button>'
            "</div>"
            '<div class="dcols2">'
            '<section class="dprompt"><h3>what claude was asked</h3>'
            f'<pre>{html.escape(rnd["prompt"])}</pre></section>'
            '<section class="dprops"><h3>what it proposed</h3>'
            f'<ul>{"".join(items)}</ul></section>'
            "</div></div></div>")
    out.append("</aside>")
    return "".join(out)


def _gameboard_html(cfg) -> str:
    """The rules of the game, right under the progress chart: what is
    bolted down (the kit + hard constraints), what the search may move
    (the 14 genes), and what every candidate must fly through (the
    scenario portfolio)."""
    if cfg is None:
        return ""
    from .genome import BASELINE, GENE_FORMAT, GENOME_SPEC

    plat = cfg.platform
    b, pr = plat.battery, plat.propulsion
    p_ceiling = (b.voltage_nominal ** 2 / (4.0 * b.internal_resistance_ohm)
                 if b.internal_resistance_ohm > 0 else None)

    def row(k: str, v: str) -> str:
        return f"<tr><td>{k}</td><td>{v}</td></tr>"

    fixed = ['<div><h3>bolted down &mdash; the fixed kit</h3>',
             '<table class="dt">',
             row("motors", f"4&times; 2806-class, &le;{pr.max_rpm:,.0f} rpm, "
                 f"&le;{pr.max_motor_power_w:.0f} W each"),
             row("props", "7&times;4 3-blade (MA GF 7&times;4 measured tables)"),
             row("battery", f"6S1P 21700 Li-Ion, {b.capacity_mah / 1000:.1f} Ah, "
                 f"{b.mass_kg * 1000:.0f} g"),
             ]
    if p_ceiling:
        fixed.append(row("pack limits",
                         f"{b.internal_resistance_ohm:.2f} &Omega; sag, "
                         f"&le;{b.max_current_a:.0f} A "
                         f"(&asymp;{p_ceiling:.0f} W ceiling)"))
    fixed += [row("electronics", f"30.5 mm FC/ESC stack "
                  f"(needs &ge;{plat.fc_stack_height_m * 1000:.0f} mm gap), "
                  "camera, VTX, ELRS, GPS"),
              row("non-frame mass", f"{plat.fixed_mass_kg * 1000:.0f} g"),
              "</table>",
              "<h3>hard constraints (fitness = &#8734;, no flight)</h3>",
              "<ul>",
              "<li>FC/ESC stack must fit the deck gap</li>",
              "<li>arm root tongues may not collide on the main plate</li>",
              "<li>each tongue&rsquo;s bolt pair must land on plate material</li>",
              f"<li>rotor&ndash;rotor / rotor&ndash;frame clearance &ge; "
              f"{plat.rotor_tip_clearance_m * 1000:.0f} mm, prop disks vs "
              "deck &amp; battery checked in 3D</li>",
              "<li>arm stress, tip deflection &amp; 1P resonance "
              f"(&times;{plat.safety_factor:g} safety)</li>",
              f"<li>&le;{cfg.mission.saturation_frac_limit:.0%} of the "
              "mission thrust-limited (rotor, motor or pack)</li>",
              "</ul></div>"]

    unit_fmt = {u: f for u, f in (
        ("x", lambda v: f"&times;{v:.2f}"), ("mm", lambda v: f"{v * 1000:.0f}"),
        ("deg", lambda v: f"{v:.0f}&deg;"), ("", lambda v: f"{v:.2f}"))}
    lo_hi = {name: (lo, hi) for name, lo, hi in GENOME_SPEC}
    levers = [f'<div><h3>the levers &mdash; {len(GENOME_SPEC)} genes</h3>',
              '<table class="dt"><tr><th></th><th>min</th><th>seed</th>'
              '<th>max</th></tr>']
    for gene, label, unit in GENE_FORMAT:
        lo, hi = lo_hi[gene]
        if gene == "material":
            names = f"{plat.materials[0].name} &hellip; {plat.materials[-1].name}"
            levers.append(f"<tr><td>{label}</td><td colspan=3>{names} "
                          f"({len(plat.materials)} materials)</td></tr>")
            continue
        f = unit_fmt[unit]
        seed = f(BASELINE[gene])
        levers.append(f"<tr><td>{label}{' (mm)' if unit == 'mm' else ''}</td>"
                      f"<td>{f(lo)}</td><td>{seed}</td><td>{f(hi)}</td></tr>")
    levers += ["</table>",
               '<p class="note">&times;1.00 on every scale gene = the real '
               "Source One V6 7in DC, measured from the official plate "
               "drawings; the search deforms those real outlines, never "
               "free-form shapes.</p></div>"]

    mi = cfg.mission
    dist = sum(abs(x) for x in mi.legs_m) / 1000.0
    weather = ['<div><h3>the weather &mdash; every candidate flies all of it</h3>',
               '<table class="dt">']
    for s in cfg.scenarios:
        weather.append(row(s.name.replace("_", " "),
                           html.escape(s.description or "")))
    weather += ["</table>",
                f'<p class="note">one mission: {dist:g} km out-and-back at '
                f"{mi.cruise_speed_ms:g} m/s, {mi.altitude_m:g} m AGL. "
                "Fixed gust seeds &mdash; every candidate flies identical "
                "turbulence, so score differences are frame differences. "
                "Fitness = mean Wh/km + "
                f"{cfg.aggregation.lambda_worst:g} &times; worst scenario."
                "</p></div>"]

    return ("<h2>the game board</h2>"
            '<div class="board">' + "".join(fixed) + "".join(levers)
            + "".join(weather) + "</div>")


def _process_html(cfg) -> str:
    """How candidates come to exist, how they are scored, and why the
    numbers deserve trust -- the methodology block under the game board."""
    if cfg is None:
        return ""
    ga = cfg.evolution.ga
    dz = cfg.evolution.designer
    loop = (
        f"tournament selection (k&thinsp;=&thinsp;{ga.tournament_k}) with "
        f"SBX crossover and decaying Gaussian mutation; the top "
        f"{ga.elitism} carry over unchanged, random immigrants keep "
        "diversity, and a stalled search pivots to crosses with its most "
        "genetically distant decent ancestors. Every "
        f"{dz.every_generations} generations &mdash; and at every pivot "
        "&mdash; a headless Claude reads the elites&rsquo; telemetry, the "
        "failure histogram and its own past proposals, and injects design "
        "hypotheses of its own (violet in the family tree); after each "
        "generation it writes the lab-notebook notes on every card. Every "
        "candidate ever built is archived here, failures included.")
    physics = (
        "each candidate flies all six scenarios at 100&thinsp;Hz: measured "
        "UIUC propeller tables, Dryden gusts with per-scenario fixed seeds "
        "(every frame sees identical weather), a battery that sags under "
        "load and caps deliverable power, and drag priced from the "
        "frame&rsquo;s actual rasterized silhouettes with "
        "<b>CFD-calibrated</b> coefficients &mdash; 12 OpenFOAM RANS cases "
        "measured the handbook buildup roughly 2&times; too pessimistic at "
        "cruise tilt and pinned the interference between parts "
        "(&minus;27&thinsp;% at 20&deg;). The corrected model reproduces "
        "the measured drag to &plusmn;3&thinsp;%.")
    audit = (
        "before a leaderboard is trusted, the top frames are re-flown "
        "under perturbed model assumptions (&plusmn;30&thinsp;% drag "
        "coefficients, &plusmn;10&thinsp;% rotor tables, altered rain "
        "physics); the current ordering survives every perturbation with "
        "rank correlation &ge;&thinsp;0.95 and no champion change. "
        "Champions then face a refined structural check &mdash; stress "
        "concentrations at bolt holes and cutouts, as-printed strength "
        "knockdowns &mdash; and ship with a bench print-and-test protocol, "
        "because simulation ends where a vise begins.")
    return ("<h2>the process</h2>"
            '<div class="board">'
            f'<div><h3>the loop</h3><p class="note">{loop}</p></div>'
            f'<div><h3>the physics</h3><p class="note">{physics}</p></div>'
            f'<div><h3>the audit</h3><p class="note">{audit}</p></div>'
            "</div>")


def overlay_html() -> str:
    """The full-screen 3D overlay skeleton (every tab + the
    flight replay). Shared verbatim between the research log and
    the landing page; VIEWER_JS drives it on both."""
    return (
        '<div id="ovl">'
        '<div class="ovl-bar">'
        '<span class="hash"></span>'
        '<span class="ovl-tabs" id="evo-tabs">'
        '<button data-tab="solo" class="on">full kit</button>'
        '<button data-tab="evolved">evolved parts</button>'
        '<button data-tab="compare">vs baseline</button>'
        '<button data-tab="diff">net change</button>'
        '<button data-tab="fulldiff">lineage trail</button>'
        '<button data-tab="walk">replay</button>'
        "</span>"
        '<span class="ovl-tabs" id="perf-tabs"></span>'
        '<button id="ovl-close" title="close (esc)">&#215;</button>'
        "</div>"
        f'<div class="ovl-lgd">{_parts_legend_html()}'
        '<div class="lgd mono-lgd">'
        '<span class="lg"><span class="sw">'
        '<span class="dot" style="background:#6b6960"></span></span>'
        "evolved parts (deck + arms)</span>"
        '<span class="lg"><span class="sw">'
        '<span class="dot" style="background:#c2c0b8"></span></span>'
        "fixed kit</span>"
        '<span class="lg"><span class="sw">'
        '<span class="dot" style="background:#2e6e63"></span></span>'
        "airflow (RANS streamlines)</span>"
        "</div></div>"
        '<div class="ovl-body on" data-tab="solo" style="position:relative">'
        '<div class="pane"><canvas id="ovl-solo"></canvas></div>'
        '<div class="ovl-hint">drag to rotate &middot; &#8984;-drag pans '
        "&middot; scroll to zoom &middot; double-click resets &middot; "
        "esc closes</div></div>"
        '<div class="ovl-body" data-tab="evolved" style="position:relative">'
        '<div class="pane"><canvas id="ovl-evo"></canvas></div>'
        '<div class="ovl-hint">only the evolved parts (deck + arms) are '
        "shown &middot; fixed kit hidden</div></div>"
        '<div class="ovl-body" data-tab="compare" style="position:relative">'
        '<div class="pane"><div class="cap">baseline '
        '<span class="hash" id="anc-hash"></span></div>'
        '<canvas id="ovl-anc"></canvas></div>'
        '<div class="pane"><div class="cap">this candidate '
        '<span class="hash" id="cur-hash"></span></div>'
        '<canvas id="ovl-cur"></canvas></div>'
        '<div class="ovl-hint">evolved parts only &middot; '
        "the two models rotate and zoom in sync</div>"
        "</div>"
        '<div class="ovl-body" data-tab="diff" style="position:relative">'
        '<div class="pane"><div class="cap">net change '
        '<span class="hash" id="diff-hash"></span>'
        '<span style="font-style:italic;text-transform:none;'
        'letter-spacing:0;font-weight:400">solid color = this candidate '
        "&middot; gray ghost = baseline &middot; fixed kit hidden"
        "</span></div>"
        '<canvas id="ovl-diff"></canvas></div>'
        '<div class="ovl-hint">only the parts evolution changes are shown, '
        "superimposed</div></div>"
        '<div class="ovl-body" data-tab="fulldiff" style="position:relative">'
        '<div class="pane"><div class="cap">lineage trail '
        '<span class="hash" id="full-hash"></span>'
        '<span style="font-style:italic;text-transform:none;'
        'letter-spacing:0;font-weight:400">solid color = this candidate '
        "&middot; gray ghosts = the baseline + every ancestor, "
        "fainter = older</span></div>"
        '<canvas id="ovl-full"></canvas></div>'
        '<div class="ovl-hint">the whole lineage superimposed &middot; '
        "evolved parts only</div></div>"
        '<div class="ovl-body" data-tab="walk" style="position:relative">'
        '<div class="pane"><div class="cap">'
        '<button class="wbtn" id="walk-prev">&#8249; older</button>'
        '<button class="wbtn" id="walk-next">newer &#8250;</button>'
        '<span class="hash" id="walk-lab"></span></div>'
        '<canvas id="ovl-walk"></canvas>'
        '<div class="wtl" id="walk-tl"></div></div>'
        '<div class="ovl-hint">solid = current step &middot; gray ghost = '
        "next in line &middot; click a thumbnail to morph there &middot; "
        "&#8592;/&#8594; step &middot; evolved parts only</div></div>"
        '<div class="ovl-body" data-tab="flight" style="position:relative">'
        '<div class="pane" style="position:relative"><div class="cap">'
        '<span class="hash" id="fl-lab"></span>'
        '<button class="wbtn" id="fl-split-btn">vs baseline</button>'
        "</div>"
        '<canvas id="ovl-flight"></canvas>'
        '<div class="fl-hud" id="fl-hud"></div>'
        '<div class="wtl fl-bar">'
        '<button class="wplay" id="fl-play" title="play/pause">&#9654;</button>'
        '<button class="wplay" id="fl-speed" title="replay speed">8&times;</button>'
        '<input type="range" id="fl-scrub" min="0" max="999" value="0">'
        '<span class="fl-time" id="fl-time"></span></div>'
        "</div>"
        '<div class="pane fl-b" style="position:relative"><div class="cap">'
        'baseline <span class="hash" id="flb-anc"></span>'
        '<span class="hash" id="flb-lab"></span></div>'
        '<canvas id="ovl-flight-b"></canvas>'
        '<div class="fl-hud" id="flb-hud"></div>'
        "</div>"
        "</div>"
        '<div class="ovl-views">'
        '<button data-view="fit" title="zoom to fit, keep orientation">fit</button>'
        '<button data-view="front">front</button>'
        '<button data-view="top">top</button>'
        '<button data-view="bottom">bottom</button>'
        '<button data-view="left">left</button>'
        '<button data-view="right">right</button>'
        '<button data-view="default" title="default view (double-click)">'
        "default</button></div>")


def candidate_card_html(store, run_id: str, results_dir: Path,
                        cands: dict, h: str, *, viewer_hashes: set,
                        flight_src: dict, setter_hashes: set,
                        best_hash: str | None, baseline_hash: str | None,
                        baseline_fit: float, scen_cache: dict | None = None,
                        href_base: str = "") -> str:
    """One candidate detail card -- the shared component behind every
    entry of the research log and the champion card on the landing page.
    href_base prefixes the parent links so a card embedded on another
    page can point back into the log."""
    scen_rows = (scen_cache.get(h) if scen_cache and h in scen_cache
                 else store.scenario_results_for(run_id, h))
    c = cands[h]
    fit = store.fitness_of(c)
    invalid = not math.isfinite(fit)
    is_setter = h in setter_hashes or h == best_hash
    # invalid renders get a red diagonal cross drawn over them
    xo, xc = ('<span class="xed">', "</span>") if invalid else ("", "")
    img = _rel(results_dir, c["png_path"])
    bottom = _bottom_png_for(results_dir, c["png_path"]) or img
    if h in viewer_hashes:
        # the 3D comparison views (side-by-side, net change, flight
        # split) all reference the baseline: the gen-0 winner
        anc_attr = ""
        if (baseline_hash and baseline_hash != h
                and baseline_hash in viewer_hashes):
            anc_attr = (f' data-ancestor="m-{baseline_hash}" '
                        f'data-anctitle="{baseline_hash} · g0 · '
                        f'{_fmt(baseline_fit)} · baseline"')
        setter_attr = ' data-setter="1"' if is_setter else ""
        claude_attr = ' data-claude="1"' \
            if c["operator"] == "designer" else ""
        failed_attr = "" if c["valid"] else ' data-failed="1"'
        # performance button needs flight telemetry, which the
        # curation rule renders for champions/setters only
        perf_attr = "" if flight_src.get(h) else (
            ' disabled title="flights are rendered for the champion '
            'and best-so-far setters"')
        viewer = (f'<div class="viewer"><div class="vr">{xo}'
                  f'<img class="peek" decoding="async" '
                  f'data-src="{bottom}" '
                  f'alt="{h}" data-mesh="m-{h}" data-title="{h}" '
                  f'data-fit="{_fmt(fit)}"{setter_attr}{claude_attr}'
                  f'{failed_attr}{anc_attr}>{xc}'
                  f'<div class="hint">drag to rotate &middot; scroll to '
                  f"zoom &middot; double-click resets</div></div>"
                  f'<div class="vbtns">'
                  f'<button data-mode="evo">view candidate evolution'
                  f"</button>"
                  f'<button data-mode="perf"{perf_attr}>view candidate '
                  f"performance</button></div>"
                  f"{_parts_legend_html()}</div>")
    else:
        viewer = (f'<div class="viewer"><div class="vr">{xo}'
                  f'<img data-src="{bottom}" alt="{h}" '
                  f'decoding="async">{xc}</div>'
                  f"{_parts_legend_html()}</div>")

    parent_imgs = []
    for pkey in ("parent_a", "parent_b"):
        ph = c[pkey]
        if ph and ph in cands:
            pimg = _rel(results_dir, cands[ph]["png_path"])
            pfit = store.fitness_of(cands[ph])
            parent_imgs.append(
                f'<figure><a href="{href_base}#d-{ph}" style="border:none">'
                f'<img data-src="{pimg}" alt="{ph}" '
                f'decoding="async"></a>'
                f'<figcaption>{ph} &middot; <span class="num">{_fmt(pfit)}'
                "</span></figcaption></figure>")
    parents_html = ('<div class="lab">parents</div>' + "".join(parent_imgs)
                    if parent_imgs else
                    '<div class="lab">no parents</div>'
                    '<div style="font-style:italic;color:var(--faint);font-size:13px">'
                    "seed / immigrant</div>")
    sc_rows = "".join(
        f"<tr><td>{html.escape(s['scenario'])}</td>"
        f"<td>{_fmt(s['wh_per_km'])}</td><td>{_fmt(s['avg_power_w'], 1)}</td>"
        f"<td>{_fmt(s['max_tilt_deg'], 1)}&deg;</td>"
        f"<td style='color:var(--accent);font-style:italic'>"
        f"{html.escape(s['failure_reason'] or '')}</td></tr>"
        for s in scen_rows)
    mass = f"{c['frame_mass'] * 1e3:.1f}" if c["frame_mass"] else "&mdash;"
    genes = describe_genome(json.loads(c["genome_json"]), c["material"])
    gene_rows = "".join(
        f"<tr><td>{html.escape(lab)}</td><td>{html.escape(val)}</td><td></td></tr>"
        for lab, val in genes)
    badge = ""
    if h == best_hash:
        badge = '<span class="chip champ">run champion</span>'
    elif h in setter_hashes:
        badge = '<span class="chip">new best when evaluated</span>'
    if c["operator"] == "designer":
        badge += '<span class="chip claude">&#10022; claude-designed</span>'
    born = f"generation {c['generation_born']} via {c['operator']}"
    if invalid:
        metric_rows = [
            ("status", '<span style="color:var(--accent);font-style:'
                       'italic">invalid &mdash; '
                       f'{html.escape(c["failure_reason"] or "unknown")}'
                       "</span>"),
            ("energy score", "&#8734; (never flew the scenarios)"),
        ]
    else:
        metric_rows = [
            ("energy score", f"<b>{_fmt(fit)}</b> Wh/km"),
        ]
        # % vs the baseline (the generation-0 winner); lower Wh/km
        # is better, so a drop reads as improvement
        if h == baseline_hash:
            metric_rows.append(
                ("vs baseline", "is the baseline (gen-0 winner)"))
        elif math.isfinite(baseline_fit) and baseline_fit > 0:
            delta = (baseline_fit - fit) / baseline_fit * 100
            if abs(delta) < 0.05:
                vs = "&plusmn;0.0% (matches baseline)"
            elif delta > 0:
                vs = f"<b>{delta:.1f}%</b> better"
            else:
                vs = (f'<span style="color:var(--accent)">'
                      f"<b>{-delta:.1f}%</b> worse</span>")
            metric_rows.append(("vs baseline", vs))
        metric_rows += [
            ("scenario mean", f"{_fmt(c['mean_whkm'])} Wh/km"),
            ("worst scenario", f"{_fmt(c['worst_whkm'])} Wh/km"),
        ]
    metric_rows += [
        ("frame mass", f"{mass}&thinsp;g"),
        ("material", html.escape(c["material"] or "&mdash;")),
        ("born", born),
    ]
    headline = ('<table class="dt hd"><tr><th>metric</th><th>value</th>'
                "</tr>" + "".join(
                    f"<tr><td>{k}</td><td class='num'>{v}</td></tr>"
                    for k, v in metric_rows) + "</table>")
    notes = ""
    for key, label, cls2 in (("hypothesis", "hypothesis", ""),
                             ("method", "method", ""),
                             ("result_note", "result", " res")):
        try:
            text = c[key]
        except (KeyError, IndexError):
            text = None
        if text:
            notes += (f'<div class="note{cls2}"><span class="nlab">'
                      f"{label}</span>{html.escape(text)}</div>")
    try:  # exact model that wrote the notes (from the claude CLI call)
        notes_model = c["notes_model"]
    except (KeyError, IndexError):
        notes_model = None
    if notes and notes_model:
        notes += (f'<div class="nmodel">notes by '
                  f"{html.escape(notes_model)}</div>")
    dcls = "detail" + (" setter" if is_setter else "") + \
        (" champion" if h == best_hash else "") + \
        (" claude" if c["operator"] == "designer" else "")
    gene_table = (f'<table class="dt gene-tbl"><tr><th>gene</th><th>value</th>'
                  f"<th></th></tr>{gene_rows}</table>")
    if invalid:  # never flew: a scenario table would be a dead header
        tlab, tables = "genome", gene_table
    else:
        tlab = "scenario results &amp; genome"
        tables = (f'<table class="dt sc-tbl"><tr><th>scenario</th><th>wh/km</th>'
                  f"<th>avg power, w</th><th>max tilt</th><th></th></tr>"
                  f"{sc_rows}</table>" + gene_table)
    return (
        f'<div class="{dcls}" id="d-{h}">'
        f'<div class="dhead">candidate <span class="hash">{h}</span>'
        f"{badge}</div>"
        f'<div class="dcols">'
        f"{viewer}"
        f'<div class="dmeta">'
        f"{headline}{notes}"
        f'<div class="tlab">{tlab}</div>'
        f'<div class="tables">{tables}</div>'
        f'</div><div class="parents">{parents_html}</div>'
        f"</div></div>")


def write_gallery(store: Store, run_id: str, results_dir: Path,
                  target_whkm: float | None = None,
                  record_whkm: float | None = None,
                  evolution=None, cfg=None) -> Path:
    cands = {r["hash"]: r for r in store.candidates_for_run(run_id)}
    gens = store.generations_with_population(run_id)
    scen_cache: dict[str, list] = {}

    finite = [(h, store.fitness_of(r)) for h, r in cands.items()
              if math.isfinite(store.fitness_of(r))]
    best_hash = min(finite, key=lambda t: t[1])[0] if finite else None
    n_valid = len(finite)
    # best-so-far setters: same visual language as the chart's black dots
    setter_hashes: set[str] = set()
    _rb = math.inf
    for _c in store.candidates_in_eval_order(run_id):
        _f = store.fitness_of(_c)
        if math.isfinite(_f) and _f < _rb:
            _rb = _f
            setter_hashes.add(_c["hash"])
    # baseline: the winner of the first generation -- every detail card
    # reports its energy score as % better/worse than this reference
    gen0 = [(h, f) for h, f in finite
            if cands[h]["generation_born"] == 0]
    baseline_hash, baseline_fit = (min(gen0, key=lambda t: t[1])
                                   if gen0 else (None, math.inf))

    parts = ["<!doctype html>",  # quirks mode breaks color inheritance into tables
             f"<style>{CSS}</style>",
             '<meta charset="utf-8">',
             # without this, mobile browsers lay the page out at a fake
             # desktop width (~980px) and shrink-to-fit the whole render --
             # every max-width media query silently never engages, and
             # native pinch-zoom rasterizes the already-downscaled page
             # instead of the browser re-rendering canvases at full res
             # (this is very likely why WebGL views looked "chunkier" on
             # mobile here specifically -- landing.py's page already had
             # this tag and didn't show the same symptom)
             '<meta name="viewport" content="width=device-width,'
             'initial-scale=1">',
             # auto-refresh is JS-based so an open overlay is never killed
             "<title>Airloom — the frame gallery</title>",
             canonical_html("log.html"),
             '<div class="wrap">',
             nav_html("research log"),
             f"<h1>Airloom &mdash; run <code>{html.escape(run_id)}</code></h1>",
             f'<p class="sub num">{len(gens)} generation(s) &middot; '
             f'{len(cands)} candidates ({n_valid} valid) &middot; '
             f'<span class="updated">regenerated {time.strftime("%H:%M:%S")}'
             f'</span></p>',
             '<p class="sub intro">every candidate the run has flown, in '
             "evaluation order. Gray dots are evaluated designs &mdash; "
             "height is the aggregate energy score in Wh/km across all "
             "scenarios, lower is better. The black step line tracks the "
             "best so far, stepping down at each labeled improvement. Red "
             "&#215;&rsquo;s on the &#8734; row are invalid designs that "
             "failed a check and never flew. Click any black improvement "
             "dot to jump to that candidate&rsquo;s detail card below.</p>",
             _inspiration_html(store, run_id),
             _chart_legend_html(),
             f'<div class="chart-card">{progress_chart_svg(store, run_id, target_whkm, record_whkm)}</div>',
             _gameboard_html(cfg),
             _process_html(cfg)]

    claude_gens = {r["generation"] for r in store.designer_rounds_for(run_id)}
    detail_ids: list[str] = []
    for g in reversed(gens):
        rows = sorted(store.population(run_id, g),
                      key=lambda r: (r["fitness"] is None, r["fitness"] or 0.0))
        parts.append(f"<h2>generation {g}</h2>")
        parts.append(f'<div class="genrow{" claude" if g in claude_gens else ""}">')
        parts.append(_generation_input_html(store, run_id, g, cands, rows,
                                            evolution, results_dir))
        parts.append('<div class="row">')
        for row in rows:
            h = row["hash"]
            c = cands.get(h)
            if c is None:
                continue
            fit = store.fitness_of(c)
            invalid = not math.isfinite(fit)
            cls = "card" + (" setter" if h in setter_hashes else "") + \
                (" champion" if h == best_hash else "") + \
                (" invalid" if invalid else "") + \
                (" claude" if c["operator"] == "designer" else "")
            img = _rel(results_dir, c["png_path"])
            if h not in scen_cache:
                scen_cache[h] = store.scenario_results_for(run_id, h)
            sc_rows = "".join(
                f"<tr><td>{html.escape(s['scenario'])}</td>"
                f"<td class='num'>{_fmt(s['wh_per_km'], 2) if s['valid'] else 'fail'}</td></tr>"
                for s in scen_cache[h])
            fail = (f'<div class="fail">{html.escape(c["failure_reason"] or "")}'
                    "</div>") if invalid and c["failure_reason"] else ""
            parts.append(
                f'<div class="{cls}">'
                f'<a href="#d-{h}" style="border:none"><img data-src="{img}" '
                f'alt="{h}" decoding="async"></a>'
                f'<div class="hash">{h}</div>'
                f'<div class="agg num">{_fmt(fit)} <span class="unit">wh/km agg</span></div>'
                f"{fail}"
                f'<table class="sc">{sc_rows}</table>'
                "</div>")
            if h not in detail_ids:
                detail_ids.append(h)
        parts.append("</div></div>")  # close .row and .genrow

    # 3D payloads are NOT inlined (a long run's index.html would grow past
    # what GitHub accepts): every candidate with a mesh blob gets a
    # JSONP-style frames/gen_XXXX/<hash>.mesh.js next to its .mesh.json,
    # and the page injects those <script src> tags on demand when an
    # overlay opens. No size budget -- EVERY candidate is viewable,
    # invalid ones included (the failures are instructive).
    blob_src: dict[str, str] = {}
    for h, c in cands.items():
        src = _mesh_js_for(results_dir, c["png_path"])
        if src is not None:
            blob_src[f"m-{h}"] = src
    viewer_hashes = {h for h in cands if f"m-{h}" in blob_src}

    # flight telemetry for champion + best-so-far setters (curation rule);
    # cached by file existence so only NEW setters cost a re-simulation.
    # Fail-soft: no flights just means no flight tab.
    flight_src: dict[str, dict[str, str]] = {}
    if cfg is not None:
        try:
            from .flythrough import ensure_flights
            flight_src = ensure_flights(cfg, store, run_id, results_dir)
        except Exception:
            flight_src = {}

    # real CFD streamline payloads (written by `airloom cfd-flow`):
    # purely opportunistic -- whatever exists on disk gets shipped
    flow_src: dict[str, dict[str, str]] = {}
    # surface-pressure (Pa) payloads (written by `airloom cfd-flow
    # --pressure`): same opportunistic discovery, kept in its own dict/
    # data-attribute so the pressure tiles never share state with the
    # streamline viewer instances
    pressure_src: dict[str, dict[str, str]] = {}
    for fh in flight_src:
        fdir = Path(cands[fh]["png_path"]).parent
        scens = {p.name.split(".")[1]: _rel(results_dir, str(p))
                 for p in sorted(fdir.glob(f"{fh}.*.flow.js"))}
        if scens:
            flow_src[fh] = scens
        pscens = {p.name.split(".")[1]: _rel(results_dir, str(p))
                 for p in sorted(fdir.glob(f"{fh}.*.pressure.js"))}
        if pscens:
            pressure_src[fh] = pscens

    parts.append("<h2>candidate details &amp; parentage</h2>")
    parts.append('<p class="sub" style="font-style:italic">click a model or '
                 "its <b>view candidate evolution</b> button to open it "
                 "full-screen: the full-kit model, its evolved "
                 "components alone, a side-by-side with the baseline "
                 "(the gen-0 winner) rotating in sync, the net change vs "
                 "the baseline, the lineage trail (baseline + every "
                 "ancestor ghosted), and a replay that steps generation "
                 "by generation from the baseline to the candidate. "
                 "<b>view candidate performance</b> replays the scored "
                 "flights, one tab per weather scenario (champions and "
                 "best-so-far setters only), and can slide in the baseline "
                 "flying the same weather in sync "
                 "(3D models load on demand when an overlay opens)</p>")
    for h in detail_ids:
        parts.append(candidate_card_html(
            store, run_id, results_dir, cands, h,
            viewer_hashes=viewer_hashes, flight_src=flight_src,
            setter_hashes=setter_hashes, best_hash=best_hash,
            baseline_hash=baseline_hash, baseline_fit=baseline_fit,
            scen_cache=scen_cache))

    parts.append(overlay_html())
    # parent map for the overlay's replay/trail: the JS walks BOTH
    # parents to collect each candidate's full ancestry
    walk_meta = {}
    for h, c in cands.items():
        fit = store.fitness_of(c)
        walk_meta[h] = {"p": c["parent_a"], "q": c["parent_b"],
                        "g": c["generation_born"],
                        "f": f"{fit:.3f}" if math.isfinite(fit) else None,
                        "i": _rel(results_dir, c["png_path"])}
    parts.append(LAZY_IMG_JS)
    parts.append('<script type="application/json" id="walk-meta">'
                 f"{json.dumps(walk_meta, separators=(',', ':'))}</script>")
    # the baseline hash (gen-0 winner): the reference every comparison
    # view, replay, and trail is anchored to
    parts.append(f"<script>var BASELINE={json.dumps(baseline_hash)};"
                 "</script>")
    parts.append('<script type="application/json" id="blob-src">'
                 f"{json.dumps(blob_src, separators=(',', ':'))}</script>")
    parts.append('<script type="application/json" id="flight-src">'
                 f"{json.dumps(flight_src, separators=(',', ':'))}</script>")
    parts.append('<script type="application/json" id="flow-src">'
                 f"{json.dumps(flow_src, separators=(',', ':'))}</script>")
    parts.append('<script type="application/json" id="pressure-src">'
                 f"{json.dumps(pressure_src, separators=(',', ':'))}</script>")
    # shared 3D engine (viewer + blobs + replay components); the landing
    # page loads the same file, so it must come before the page scripts
    (results_dir / "viewer.js").write_text(ENGINE_JS)
    parts.append('<script src="viewer.js"></script>')
    parts.append(f"<script>{DOVL_JS}</script>")
    parts.append(f"<script>{VIEWER_JS}</script>")
    parts.append("</div>")
    # ribbon last, OUTSIDE every container: an ancestor like the
    # display:none #ovl would keep it from rendering on plain page loads
    parts.append(GH_RIBBON_HTML)

    out = results_dir / "log.html"
    out.write_text("\n".join(parts))
    # runs may leave stale pre-rename pages behind: gallery.html predates
    # the index.html era, whose gallery in turn became log.html when the
    # landing page took over index.html (write_landing rewrites it)
    legacy = results_dir / "gallery.html"
    if legacy.exists():
        legacy.unlink()
    return out


def export_champion_parts(store: Store, run_id: str, platform) -> Path | None:
    """Export the run champion's flat printable pieces (plus the
    parts.json build spec the candidate card renders as download links)
    into frames/gen_XXXX/<hash>.parts/, next to its other artifacts."""
    from .frame_gen import export_printable_parts
    from .genome import Genome

    rows = [r for r in store.candidates_for_run(run_id)
            if r["fitness"] is not None and r["stl_path"]]
    if not rows:
        return None
    best = min(rows, key=lambda r: r["fitness"])
    stl = Path(best["stl_path"])
    out = stl.parent / f"{best['hash']}.parts"
    genome = Genome.from_dict(json.loads(best["genome_json"]))
    export_printable_parts(genome, platform, out,
                           assembled_stl=stl if stl.exists() else None)
    return out


def publish_docs(results_dir: Path, docs_dir: Path) -> None:
    """Mirror the report into docs/ -- the GitHub Pages root -- so the
    published site always tracks the latest generated pages. Copies the
    HTML pages, charts and tables, the render stills they reference, and
    the per-candidate .mesh.js payloads the gallery lazy-loads on demand
    (index.html itself stays small)."""
    import shutil

    if not (results_dir / "log.html").exists():
        return
    docs_dir.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "log.html", "viewer.js", "share.png",
                 "lineage.html", "lineage.svg", "lineage.dot",
                 "glossary.html", "lab-notebook.html", "convergence.png",
                 "leaderboard.md", "designer_log.md"):
        src = results_dir / name
        if src.exists():
            shutil.copyfile(src, docs_dir / name)
    src_frames = results_dir / "frames"
    dst_frames = docs_dir / "frames"
    if dst_frames.exists():  # drop stills of previous runs' candidates
        shutil.rmtree(dst_frames)
    if src_frames.exists():
        for pattern in ("*.png", "*.mesh.js", "*.flight.js", "*.flow.js",
                        "*.pressure.js", "*.parts/*"):
            for f in sorted(src_frames.rglob(pattern)):
                dst = docs_dir / f.relative_to(results_dir)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, dst)


def write_leaderboard(store: Store, run_id: str, results_dir: Path,
                      scenario_names: list[str]) -> Path:
    cands = store.candidates_for_run(run_id)
    ranked = sorted((c for c in cands if c["fitness"] is not None),
                    key=lambda c: c["fitness"])[:10]
    head = ["rank", "hash", "gen", "operator", "material", "frame g",
            "agg Wh/km", "mean", "worst"] + scenario_names
    lines = ["# Leaderboard — top 10", "",
             "| " + " | ".join(head) + " |",
             "|" + "---|" * len(head)]
    for i, c in enumerate(ranked, 1):
        sc = {s["scenario"]: s for s in store.scenario_results_for(run_id, c["hash"])}
        per = [(f"{sc[n]['wh_per_km']:.3f}" if n in sc and sc[n]["valid"]
                else "—") for n in scenario_names]
        lines.append("| " + " | ".join(
            [str(i), f"`{c['hash']}`", str(c["generation_born"]), c["operator"],
             c["material"] or "—",
             f"{(c['frame_mass'] or 0) * 1e3:.1f}", f"{c['fitness']:.3f}",
             f"{c['mean_whkm']:.3f}", f"{c['worst_whkm']:.3f}"] + per) + " |")
    out = results_dir / "leaderboard.md"
    out.write_text("\n".join(lines) + "\n")
    return out


def write_convergence(store: Store, run_id: str, results_dir: Path) -> Path:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    gens = store.generations_with_population(run_id)
    best, median, best_so_far = [], [], []
    run_best = math.inf
    for g in gens:
        fits = [r["fitness"] for r in store.population(run_id, g)
                if r["fitness"] is not None]
        if fits:
            run_best = min(run_best, min(fits))
            best.append(min(fits))
            fits_sorted = sorted(fits)
            median.append(fits_sorted[len(fits_sorted) // 2])
        else:
            best.append(math.nan)
            median.append(math.nan)
        best_so_far.append(run_best if math.isfinite(run_best) else math.nan)

    fig, ax = plt.subplots(figsize=(7, 4), dpi=110)
    fig.patch.set_facecolor("#fffff8")
    ax.set_facecolor("#fffff8")
    ax.plot(gens, median, color="#b9b6a6", lw=1.2, label="population median")
    ax.plot(gens, best, color="#8c2f1f", lw=1.0, label="generation best")
    ax.plot(gens, best_so_far, color="#111111", lw=1.8, label="best so far")
    ax.set_xlabel("generation")
    ax.set_ylabel("aggregate fitness (Wh/km)")
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    out = results_dir / "convergence.png"
    fig.savefig(out, facecolor="#fffff8")
    plt.close(fig)
    return out
