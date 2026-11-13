"""
Generate Elementor page data for the Hackabi website.

Run:  python build_site.py
Output: pages.json + pages/<key>.json consumed by build-pages.php
"""

import json
import os
import uuid

INK = "#101828"
BODY = "#45536b"
NAVY = "#071f3a"
NAVY2 = "#0b2c4f"
BLUE = "#1e5fa8"
GOLD = "#d9a441"
SOFT = "#f7f9fc"
LINE = "#e3e8ef"
MUTED = "#6b7a90"
WHITE = "#ffffff"
DISPLAY = "Zilla Slab"
SANS = "Source Sans 3"
ASSET = "https://hackabi.com/wp-content/themes/hackabi/assets/img"

ICONS = {
    "compass": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m15.6 8.4-2 5.2-5.2 2 2-5.2 5.2-2Z"/></svg>',
    "rocket": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3c3 1.6 5 5 5 8.6l-2.2 2.2H9.2L7 11.6C7 8 9 4.6 12 3Z"/><circle cx="12" cy="8" r="1.5"/><path d="M9.2 13.8 7.5 19l3.4-1.6M14.8 13.8l1.7 5.2-3.4-1.6"/><path d="M12 16v5"/></svg>',
    "building": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="3" width="10" height="18" rx="1"/><path d="M15 9h4v12"/><path d="M2 21h20"/><path d="M8 7h1M11 7h1M8 11h1M11 11h1M8 15h1M11 15h1"/></svg>',
    "cpu": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/></svg>',
    "flow": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="6" cy="6" r="2.5"/><circle cx="18" cy="18" r="2.5"/><circle cx="18" cy="6" r="2.5"/><path d="M8.5 6h7M6 8.5v7a2.5 2.5 0 0 0 2.5 2.5h7"/></svg>',
    "target": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.4"/></svg>',
    "chart": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20V4"/><path d="M4 20h16"/><path d="M7 16l4-5 3 3 5-7"/><path d="M16 7h3v3"/></svg>',
    "layers": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/><path d="m3 17 9 5 9-5"/></svg>',
    "cloud": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 18h10a4 4 0 0 0 .8-7.9A6 6 0 0 0 6.2 9.5 4.5 4.5 0 0 0 7 18Z"/></svg>',
    "shield": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 5 6v5c0 4.4 2.9 7.7 7 9 4.1-1.3 7-4.6 7-9V6l-7-3Z"/><path d="m9 12 2 2 4-4"/></svg>',
    "search": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/></svg>',
    "design": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m14 5 5 5-9 9H5v-5l9-9Z"/><path d="m12 7 5 5"/><path d="M5 21h10"/></svg>',
    "play": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m10 8.5 6 3.5-6 3.5v-7Z"/></svg>',
    "anchor": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="5" r="2.5"/><path d="M12 7.5V21"/><path d="M5 12H2.5a9.5 9.5 0 0 0 19 0H19"/><path d="M8 12h8"/></svg>',
    "map": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 4 6 2 5-2v16l-5 2-6-2-5 2V6l5-2Z"/><path d="M9 4v16M15 6v16"/></svg>',
    "puzzle": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M10 4a2 2 0 1 1 4 0v2h3a1 1 0 0 1 1 1v3h2a2 2 0 1 1 0 4h-2v3a1 1 0 0 1-1 1h-3v2a2 2 0 1 1-4 0v-2H7a1 1 0 0 1-1-1v-3H4a2 2 0 1 1 0-4h2V7a1 1 0 0 1 1-1h3V4Z"/></svg>',
    "users": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="9" cy="8" r="3.2"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/><circle cx="17" cy="9" r="2.4"/><path d="M15.5 14.2c3 .4 5.5 2.8 5.5 5.8"/></svg>',
    "gauge": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 18a8 8 0 1 1 16 0"/><path d="m12 14 4-4"/><circle cx="12" cy="14" r="1.3"/><path d="M4 18h2M18 18h2M12 6v2"/></svg>',
    "scale": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v18"/><path d="M6 21h12"/><path d="M4 7h16"/><path d="m6 7-3 6a3 3 0 0 0 6 0L6 7Z"/><path d="m18 7-3 6a3 3 0 0 0 6 0l-3-6Z"/></svg>',
    "refresh": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 7v5h-5"/><path d="M4 17v-5h5"/><path d="M6.1 8.5A7 7 0 0 1 19 10"/><path d="M17.9 15.5A7 7 0 0 1 5 14"/></svg>',
    "book": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5v-15Z"/><path d="M4 20.5A2.5 2.5 0 0 1 6.5 18H20"/><path d="M8 7h8M8 10.5h5"/></svg>',
    "briefcase": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2"/><path d="M3 12h18"/><path d="M10 12v2h4v-2"/></svg>',
    "grad": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m2 9 10-5 10 5-10 5L2 9Z"/><path d="M6 11v5c0 1.7 2.7 3 6 3s6-1.3 6-3v-5"/><path d="M22 9v6"/></svg>',
    "clock": '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/></svg>',
    "mail": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3.5 7 8.5 6 8.5-6"/></svg>',
    "kanban": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16M15 4v16"/><path d="M5.5 8h1M11.5 8h1M17.5 8h1M5.5 12h1M11.5 12h1M17.5 12h1"/></svg>',
    "monitor": '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>',
    "wallet": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h11"/><path d="M16 13h4v3h-4a1.5 1.5 0 0 1 0-3Z"/></svg>',
    "lightbulb": '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18h6M10 21h4"/><path d="M8.5 14.5A6 6 0 1 1 15.5 14.5c-.8.7-1.3 1.5-1.5 2.5h-4c-.2-1-.7-1.8-1.5-2.5Z"/></svg>',
}


def eid():
    return uuid.uuid4().hex[:7]


def widget(kind, settings, cls=None):
    if cls:
        settings["_css_classes"] = cls
    return {"id": eid(), "elType": "widget", "widgetType": kind, "settings": settings, "elements": []}


def html(markup, cls=None):
    return widget("html", {"html": markup}, cls)


def heading(text, tag="h2", size=42, color=INK, family=DISPLAY, weight="700",
            align="left", lh=1.15, ls=-0.3, tablet=None, mobile=None, cls=None):
    s = {
        "title": text,
        "header_size": tag,
        "align": align,
        "title_color": color,
        "typography_typography": "custom",
        "typography_font_family": family,
        "typography_font_size": {"unit": "px", "size": size},
        "typography_font_weight": weight,
        "typography_line_height": {"unit": "em", "size": lh},
        "typography_letter_spacing": {"unit": "px", "size": ls},
    }
    if tablet:
        s["typography_font_size_tablet"] = {"unit": "px", "size": tablet}
    if mobile:
        s["typography_font_size_mobile"] = {"unit": "px", "size": mobile}
    return widget("heading", s, cls)


def para(markup, size=17, color=BODY, lh=1.72, align="left", cls=None):
    s = {
        "editor": markup,
        "align": align,
        "text_color": color,
        "typography_typography": "custom",
        "typography_font_family": SANS,
        "typography_font_size": {"unit": "px", "size": size},
        "typography_font_weight": "400",
        "typography_line_height": {"unit": "em", "size": lh},
    }
    s["typography_font_size_mobile"] = {"unit": "px", "size": max(15, size - 1)}
    return widget("text-editor", s, cls)


def buttons(items):
    parts = []
    for label, url, kind in items:
        parts.append('<a class="ho-btn ho-btn--%s" href="%s">%s</a>' % (kind, url, label))
    return html('<div class="ho-btn-row">%s</div>' % "".join(parts))


def eyebrow(text):
    return html('<p class="ho-eyebrow">%s</p>' % text)


def check_list(items, cls="ho-list-check"):
    lis = "".join("<li>%s</li>" % i for i in items)
    return html('<ul class="%s">%s</ul>' % (cls, lis))


def pills(items):
    return html('<div class="ho-pills">%s</div>' % "".join(
        '<span class="ho-pill">%s</span>' % i for i in items))


def icon(name):
    return '<span class="ho-icon">%s</span>' % ICONS[name]


def icon_overlay(name):
    return '<span class="ho-media-icon">%s</span>' % ICONS[name]


def card_top(num, icon_name=None):
    parts = []
    if icon_name:
        parts.append(icon(icon_name))
    parts.append('<span class="ho-card__num">%s</span>' % num)
    return html('<div class="ho-card__top">%s</div>' % "".join(parts))


def media(src, alt, ratio="16x10", cls="", caption=None, small=False):
    name = src + ("-sm" if small else "")
    cap = ('<figcaption class="ho-media__caption">%s</figcaption>' % caption) if caption else ""
    return html(
        '<figure class="ho-media ho-media--%s %s">'
        '<img src="%s/%s.jpg" alt="%s" loading="lazy" decoding="async">%s</figure>'
        % (ratio, cls, ASSET, name, alt, cap)
    )


def hero_media(src, alt, tag, num, label, page=False):
    modifier = " ho-hero-media--page" if page else ""
    return html(
        '<div class="ho-hero-media%s">'
        '<span class="ho-hero-frame" aria-hidden="true"></span>'
        '<figure class="ho-hero-photo">'
        '<img src="%s/%s-sm.jpg" srcset="%s/%s-sm.jpg 700w, %s/%s.jpg 1280w" '
        'sizes="(max-width: 940px) 90vw, 40vw" alt="%s" width="1280" height="853" '
        'loading="eager" fetchpriority="high" decoding="async">'
        '</figure>'
        '<span class="ho-hero-tag">%s</span>'
        '<div class="ho-hero-card"><span class="ho-hero-card__num">%s</span>'
        '<span class="ho-hero-card__txt">%s</span></div>'
        '</div>'
        % (modifier, ASSET, src, ASSET, src, ASSET, src, alt, tag, num, label)
    )


def page_hero(ebrow, title, lead, image, alt, tag="Every step forward",
              num="03", label="practices,<br>one team", pills_items=None):
    text = [eyebrow(ebrow),
            heading(title, "h1", size=50, lh=1.08, ls=-0.8, tablet=41, mobile=34),
            para(lead, size=18.5, color=MUTED)]
    if pills_items:
        text.append(pills(pills_items))
    return section([
        row([
            col(text, width=54, gap=20),
            col([hero_media(image, alt, tag, num, label, page=True)], width=40, gap=0),
        ], gap=56),
    ], bg=SOFT, cls="ho-soft ho-page-hero", top=72, bottom=64)


def feature_card(image, alt, icon_name, children, width=31.5, num=None, gap=14):
    figure = (
        '<figure class="ho-card__media">'
        '<img src="%s/%s.jpg" alt="%s" loading="lazy" decoding="async">%s</figure>'
        % (ASSET, image, alt, icon_overlay(icon_name))
    )
    body = container(children, cls="ho-card__body", gap=gap, settings={
        "padding": {"unit": "px", "top": "26", "right": "28", "bottom": "30", "left": "28", "isLinked": False},
        "padding_mobile": {"unit": "px", "top": "24", "right": "24", "bottom": "26", "left": "24", "isLinked": False},
    })
    settings = {
        "width": {"unit": "%", "size": width},
        "width_tablet": {"unit": "%", "size": 48},
        "width_mobile": {"unit": "%", "size": 100},
        "flex_direction": "column",
        "flex_gap": {"unit": "px", "size": 0, "column": "0", "row": "0", "isLinked": True},
    }
    return container([html(figure), body], cls="ho-card ho-card--media", gap=0, settings=settings)



def container(children, cls=None, gap=0, direction="column", settings=None, inner=True, tag=None):
    s = {
        "content_width": "full" if inner else "boxed",
        "flex_direction": direction,
        "flex_gap": {"unit": "px", "size": gap, "column": str(gap), "row": str(gap), "isLinked": True},
        "padding": {"unit": "px", "top": "0", "right": "0", "bottom": "0", "left": "0", "isLinked": True},
    }
    if not inner:
        s["boxed_width"] = {"unit": "px", "size": 1200, "sizes": []}
        s["boxed_width_tablet"] = {"unit": "%", "size": 100, "sizes": []}
        s["boxed_width_mobile"] = {"unit": "%", "size": 100, "sizes": []}
    if cls:
        s["css_classes"] = cls
    if tag:
        s["html_tag"] = tag
    if settings:
        s.update(settings)
    return {"id": eid(), "elType": "container", "settings": s,
            "elements": children, "isInner": inner}


def section(children, bg=WHITE, top=96, bottom=96, cls="", extra=None):
    settings = {
        "padding": {"unit": "px", "top": str(top), "right": "24", "bottom": str(bottom), "left": "24", "isLinked": False},
        "padding_mobile": {"unit": "px", "top": str(int(top * 0.66)), "right": "20",
                           "bottom": str(int(bottom * 0.66)), "left": "20", "isLinked": False},
        "background_background": "classic",
        "background_color": bg,
    }
    if extra:
        settings.update(extra)
    return container(children, cls=cls, settings=settings, inner=False)


def row(children, gap=56, align="center", cls="", extra=None):
    settings = {
        "flex_direction": "row",
        "flex_direction_mobile": "column",
        "flex_wrap": "wrap",
        "flex_align_items": align,
        "flex_gap": {"unit": "px", "size": gap, "column": str(gap), "row": str(gap), "isLinked": True},
        "flex_gap_mobile": {"unit": "px", "size": 28, "column": "28", "row": "28", "isLinked": True},
    }
    if extra:
        settings.update(extra)
    return container(children, cls=cls, direction="row", gap=gap, settings=settings)


def col(children, width=50, cls="", gap=18, extra=None, tablet=100, mobile=100):
    settings = {
        "width": {"unit": "%", "size": width},
        "width_tablet": {"unit": "%", "size": tablet},
        "width_mobile": {"unit": "%", "size": mobile},
        "flex_direction": "column",
        "flex_gap": {"unit": "px", "size": gap, "column": str(gap), "row": str(gap), "isLinked": True},
    }
    if extra:
        settings.update(extra)
    return container(children, cls=cls, settings=settings)


def head(ebrow, title, intro=None, center=False, dark=False, size=42):
    align = "center" if center else "left"
    children = [eyebrow(ebrow), heading(title, "h2", size=size, color=WHITE if dark else INK,
                                         align=align, tablet=34, mobile=29)]
    if intro:
        children.append(para(intro, size=18, color="rgba(255,255,255,0.72)" if dark else MUTED, align=align))
    cls = "ho-head" + (" ho-head--center" if center else "")
    return container(children, cls=cls, gap=14)


def card(children, width=31.5, cls="ho-card", gap=14):
    settings = {
        "width": {"unit": "%", "size": width},
        "width_tablet": {"unit": "%", "size": 48},
        "width_mobile": {"unit": "%", "size": 100},
        "flex_direction": "column",
        "flex_gap": {"unit": "px", "size": gap, "column": str(gap), "row": str(gap), "isLinked": True},
    }
    return container(children, cls=cls, settings=settings)


def card_head(num, title, body, link=None, width=31.5, icon_name=None):
    kids = [card_top(num, icon_name),
            heading(title, "h3", size=24, lh=1.2),
            para(body, size=16)]
    if link:
        kids.append(para('<p><a class="ho-link-arrow" href="%s">%s &rarr;</a></p>' % (link[0], link[1]), size=15))
    return card(kids, width=width)


def hero_visual():
    svg = """
<div class="ho-visual">
<svg viewBox="0 0 520 400" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <g stroke="rgba(255,255,255,0.07)" stroke-width="1">
    <path d="M40 80 H480 M40 150 H480 M40 220 H480 M40 290 H480"/>
  </g>
  <path d="M44 330 L152 246 L262 292 L372 170 L478 96" stroke="#d9a441" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M44 330 L152 246 L262 292 L372 170 L478 96 L478 330 Z" fill="url(#g)" opacity="0.35"/>
  <defs>
    <linearGradient id="g" x1="44" y1="330" x2="44" y2="90" gradientUnits="userSpaceOnUse">
      <stop stop-color="#1e5fa8" stop-opacity="0.45"/>
      <stop offset="1" stop-color="#1e5fa8" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <g fill="#0b2c4f" stroke="#d9a441" stroke-width="2.5">
    <circle cx="44" cy="330" r="6"/><circle cx="152" cy="246" r="6"/>
    <circle cx="262" cy="292" r="6"/><circle cx="372" cy="170" r="6"/><circle cx="478" cy="96" r="6"/>
  </g>
  <g font-family="Source Sans 3, Arial, sans-serif" font-size="11" font-weight="700" letter-spacing="1.6" fill="rgba(255,255,255,0.55)">
    <text x="30" y="362">IDEATE</text>
    <text x="130" y="278">PLAN</text>
    <text x="242" y="322">FUND</text>
    <text x="354" y="202">SCALE</text>
    <text x="432" y="128">PROFIT</text>
  </g>
  <g transform="translate(44 34)">
    <rect width="196" height="44" rx="8" fill="rgba(255,255,255,0.07)" stroke="rgba(255,255,255,0.14)"/>
    <text x="16" y="27" font-family="Source Sans 3, Arial, sans-serif" font-size="12" font-weight="700" letter-spacing="1.2" fill="rgba(255,255,255,0.82)">EVERY STEP FORWARD</text>
  </g>
</svg>
</div>
"""
    return html(svg.strip())


# ---------------------------------------------------------------------------
# HOME
# ---------------------------------------------------------------------------

def page_home():
    hero = section([
        row([
            col([
                eyebrow("Vision &middot; Strategy &middot; Excellence"),
                heading("Clarity to start.<br>Discipline to scale.", "h1", size=60, color=WHITE,
                        lh=1.06, ls=-1, tablet=46, mobile=36),
                para("Hackabi is a consulting firm for founders and leadership teams. We turn ambition "
                     "into an operating reality &mdash; across IT, operations and management consulting.",
                     size=19, color="rgba(255,255,255,0.78)"),
                buttons([("Book a consultation", "/contact/", "primary"),
                         ("Explore our services", "/services/", "ghost-light")]),
                html('<p class="ho-hero-note">IT Consulting &nbsp;&middot;&nbsp; Operations Consulting &nbsp;&middot;&nbsp; Management Consulting</p>'),
            ], width=52, gap=22),
            col([hero_media(
                "hero-boardroom",
                "A sunlit boardroom set for a leadership working session",
                "Every step forward", "03", "practices,<br>one team")], width=40, gap=0),
        ], gap=56),
    ], bg=NAVY, cls="ho-hero", top=104, bottom=110)

    stats = section([
        row([
            col([html('<div class="ho-stat"><span class="ho-stat__num">03</span><span class="ho-stat__label">Practices</span></div>'),
                 para("IT, Operations and Management Consulting, working as one team.", size=15, color=MUTED)],
                width=23, gap=10),
            col([html('<div class="ho-stat"><span class="ho-stat__num">02</span><span class="ho-stat__label">Growth paths</span></div>'),
                 para("Built for startups finding traction and organisations finding scale.", size=15, color=MUTED)],
                width=23, gap=10),
            col([html('<div class="ho-stat"><span class="ho-stat__num">01</span><span class="ho-stat__label">Partner</span></div>'),
                 para("One accountable team from first diagnosis to embedded change.", size=15, color=MUTED)],
                width=23, gap=10),
            col([html('<div class="ho-stat"><span class="ho-stat__num">100%</span><span class="ho-stat__label">Tailored</span></div>'),
                 para("No off-the-shelf playbooks. Every engagement fits your reality.", size=15, color=MUTED)],
                width=23, gap=10),
        ], gap=24, align="flex-start"),
    ], bg=WHITE, top=54, bottom=54, extra={
        "border_border": "solid",
        "border_width": {"unit": "px", "top": "0", "right": "0", "bottom": "1", "left": "0", "isLinked": False},
        "border_color": LINE,
    })

    journeys = section([
        head("Who we work with", "Two journeys. One standard of excellence.",
             "Whether you are proving a new idea or running a business that has outgrown its systems, "
             "the work is the same: find what matters, fix it properly, make it last.", center=True),
        row([
            feature_card("card-planning", "Founders mapping a business plan at a desk", "rocket", [
                html('<span class="ho-card__num">01</span>'),
                heading("For startups", "h3", size=27),
                para("From a first idea to a profitable business. We help you test the thesis, build the numbers, "
                     "raise with confidence and put the operating engine in place.", size=16),
                check_list(["Validate the idea and the market", "Build the business plan and financial model",
                            "Prepare the deck, data room and investor story", "Install the operating rhythm for profit"]),
                para('<p><a class="ho-link-arrow" href="/startups/">See the startup journey &rarr;</a></p>', size=15),
            ], width=48),
            feature_card("card-office-glass", "A bright modern office built for a growing team", "building", [
                html('<span class="ho-card__num">02</span>'),
                heading("For growing organisations", "h3", size=27),
                para("From busy to efficient, and from efficient to profitable. We audit what is really happening, "
                     "then rebuild the parts that hold growth back.", size=16),
                check_list(["Scale with structure and clear accountability", "Audit operations, controls and cost-to-serve",
                            "Improve efficiency without cutting muscle", "Strengthen profitability and governance"]),
                para('<p><a class="ho-link-arrow" href="/business/">See the growth agenda &rarr;</a></p>', size=15),
            ], width=48),
        ], gap=28, align="stretch"),
    ], bg=SOFT, cls="ho-soft")

    practices = section([
        head("What we do", "Three practices, deliberately connected.",
             "Most problems do not sit neatly inside one discipline. Ours are built to work together.", center=True),
        row([
            feature_card("card-it-analytics", "A laptop showing a live business dashboard", "cpu", [
                html('<span class="ho-card__num">01</span>'),
                heading("IT Consulting", "h3", size=24, lh=1.2),
                para("Technology strategy, systems and data that make the business faster, clearer and safer.", size=16),
                para('<p><a class="ho-link-arrow" href="/it-consulting/">Explore IT consulting &rarr;</a></p>', size=15),
            ]),
            feature_card("hero-operations-sm", "An open-plan office with teams at work", "flow", [
                html('<span class="ho-card__num">02</span>'),
                heading("Operations Consulting", "h3", size=24, lh=1.2),
                para("Operating models, processes and controls that hold up as volume, people and complexity grow.", size=16),
                para('<p><a class="ho-link-arrow" href="/operations-consulting/">Explore operations &rarr;</a></p>', size=15),
            ]),
            feature_card("hero-management-sm", "A leadership discussion around a laptop", "target", [
                html('<span class="ho-card__num">03</span>'),
                heading("Management Consulting", "h3", size=24, lh=1.2),
                para("Strategy, structure and performance systems that turn direction into everyday decisions.", size=16),
                para('<p><a class="ho-link-arrow" href="/management-consulting/">Explore management consulting &rarr;</a></p>', size=15),
            ]),
        ], gap=24, align="stretch"),
    ], bg=WHITE)

    approach = section([
        head("How we work", "A senior, evidence-led way of working.",
             "No lengthy discovery theatre. We get close to the numbers quickly, agree what must change, "
             "and stay until the change holds."),
        row([
            col([html('<div class="ho-step"><span class="ho-step__icon">%s</span><span class="ho-step__no">Step 01</span><h4>Diagnose</h4>'
                      '<p>We look at the evidence: financials, systems, processes and the decisions people actually make.</p></div>' % ICONS["search"])],
                width=23, gap=0),
            col([html('<div class="ho-step"><span class="ho-step__icon">%s</span><span class="ho-step__no">Step 02</span><h4>Design</h4>'
                      '<p>We agree the few moves that matter, size the prize and design an approach your team can own.</p></div>' % ICONS["design"])],
                width=23, gap=0),
            col([html('<div class="ho-step"><span class="ho-step__icon">%s</span><span class="ho-step__no">Step 03</span><h4>Deliver</h4>'
                      '<p>We work alongside your people to implement, measure and adjust &mdash; not hand over a deck.</p></div>' % ICONS["play"])],
                width=23, gap=0),
            col([html('<div class="ho-step"><span class="ho-step__icon">%s</span><span class="ho-step__no">Step 04</span><h4>Embed</h4>'
                      '<p>We leave behind the routines, dashboards and capability that keep the gains in place.</p></div>' % ICONS["anchor"])],
                width=23, gap=0),
        ], gap=24, align="flex-start"),
    ], bg=SOFT, cls="ho-soft")

    training = section([
        row([
            col([
                eyebrow("Capability building"),
                heading("Training that outlasts the engagement.", size=38, tablet=32, mobile=28),
                para("We build the confidence and capability of the people who will carry the business forward. "
                     "Every programme is adapted to your sector, your stage and your goals.", size=17),
                check_list(["Strategy, business planning and financial modelling",
                            "Project and programme management",
                            "Operations excellence and process improvement",
                            "Data, reporting and AI literacy for managers"]),
                buttons([("Explore training", "/training/", "primary")]),
            ], width=50, gap=20),
            col([
                media("hero-training-sm", "A facilitated workshop with a team around a table", "16x10"),
                container([
                    heading("Programmes we run", "h3", size=24, color=WHITE),
                    check_list(["Strategy &amp; business planning", "Project &amp; programme management",
                                "Operations excellence", "Data, reporting &amp; AI literacy",
                                "Financial literacy for managers", "Leadership &amp; performance conversations"]),
                    para("Delivered in-house, virtually or blended &mdash; for leadership teams, functions and cohorts.",
                         size=15, color="rgba(255,255,255,0.68)"),
                ], cls="ho-card ho-card--navy", gap=20, settings={"padding": {"unit": "px", "top": "36", "right": "34", "bottom": "36", "left": "34", "isLinked": False}}),
            ], width=42, gap=18),
        ], gap=56),
    ], bg=WHITE)

    band = section([
        container([
            heading("Let's map your next step.", "h2", size=44, color=WHITE, tablet=34, mobile=29, align="center"),
            para("Tell us where you are and where you want to be. We will show you the shortest credible path.",
                 size=18, color="rgba(255,255,255,0.74)", align="center"),
            buttons([("Book a consultation", "/contact/", "light"),
                     ("hello@hackabi.com", "mailto:hello@hackabi.com", "ghost-light")]),
        ], cls="ho-head ho-head--center ho-band-inner", gap=16),
    ], bg=NAVY, cls="ho-band", top=84, bottom=84)

    # Center the CTA buttons.
    band["elements"][0]["settings"]["_css_classes"] = "ho-head ho-head--center ho-band-inner"

    return [hero, stats, journeys, practices, approach, training, band]


# ---------------------------------------------------------------------------
# ABOUT
# ---------------------------------------------------------------------------

def page_about():
    hero = page_hero(
        "About Hackabi",
        "A consulting partner for the moments that define a business.",
        "Hackabi exists for the step changes: the idea that needs a credible plan, the business that needs "
        "to scale, the operation that needs to work better than it does today.",
        "hero-about", "Colleagues reviewing work together at a shared table",
        tag="About Hackabi", num="01", label="accountable<br>partner")

    story = section([
        row([
            col([
                eyebrow("Who we are"),
                heading("Built for the whole journey.", size=36, tablet=30, mobile=27),
                para("Hackabi is a consulting firm with three connected practices: IT, Operations and Management. "
                     "We work with founders and leadership teams who want more than advice &mdash; they want a "
                     "partner who can see the whole business and stay until it moves.", size=17),
                para("For startups, that means supporting the journey from ideation to planning, funding and "
                     "profitability. For established organisations, it means scaling with discipline, auditing "
                     "what is really happening, improving efficiency and protecting profitability.", size=17),
                para("We also train the teams we work with, so the capability stays long after the engagement ends.", size=17),
            ], width=54, gap=18),
            col([
                container([
                    html('<p class="ho-quote">&ldquo;Vision, strategy and excellence &mdash; every step forward.&rdquo;</p>'),
                    para("Our standard is simple: every recommendation must be executable, measurable and owned by "
                         "the people who run the business.", size=16, color="rgba(255,255,255,0.72)"),
                    html('<p class="ho-eyebrow" style="margin:0;color:#d9a441;">The Hackabi standard</p>'),
                ], cls="ho-card ho-card--navy", gap=22, settings={
                    "padding": {"unit": "px", "top": "40", "right": "36", "bottom": "40", "left": "36", "isLinked": False}}),
            ], width=40, gap=0),
        ], gap=64),
    ], bg=WHITE)

    collage = section([
        html(
            '<div class="ho-collage">'
            '<figure class="ho-media ho-media--4x3 ho-media--plain"><img src="%s/card-office-window.jpg" alt="A bright, modern workspace overlooking the city" loading="lazy" decoding="async"></figure>'
            '<figure class="ho-media ho-media--4x3 ho-media--plain"><img src="%s/card-collab.jpg" alt="A small team working through an idea together" loading="lazy" decoding="async"></figure>'
            '<figure class="ho-media ho-media--4x3 ho-media--plain"><img src="%s/hero-operations-sm.jpg" alt="An open-plan office where teams and systems meet" loading="lazy" decoding="async"></figure>'
            '</div>' % (ASSET, ASSET, ASSET)
        ),
    ], bg=WHITE, top=0, bottom=96)

    mvv = section([
        head("What guides us", "Mission, vision and the values behind the work.", center=True),
        row([
            card([card_top("01", "target"),
                  heading("Mission", "h4", size=16, color=GOLD, family=SANS),
                  heading("Make good businesses stronger.", "h3", size=26),
                  para("To help founders and organisations turn ambition into durable performance &mdash; with rigour, "
                       "honesty and a bias for action.", size=16)], width=31.5),
            card([card_top("02", "compass"),
                  heading("Vision", "h4", size=16, color=GOLD, family=SANS),
                  heading("A generation of businesses built to last.", "h3", size=26),
                  para("To be the consulting partner of choice for businesses that want to grow well: profitable, "
                       "resilient and properly run.", size=16)], width=31.5),
            card([card_top("03", "shield"),
                  heading("Promise", "h4", size=16, color=GOLD, family=SANS),
                  heading("Senior-led. Evidence-based. Accountable.", "h3", size=26),
                  para("The people you meet are the people who do the work. We measure ourselves on what changes, "
                       "not on what we recommend.", size=16)], width=31.5),
        ], gap=24, align="stretch"),
    ], bg=SOFT, cls="ho-soft")

    values = section([
        row([
            col([eyebrow("Our values"), heading("How we show up.", size=36, tablet=30, mobile=27),
                 para("These are not posters on a wall. They are the tests we apply to every engagement.", size=17)],
                width=40, gap=16),
            col([
                check_list(["<strong>Clarity</strong> &mdash; plain language, prioritised choices, no noise.",
                            "<strong>Rigour</strong> &mdash; numbers first, assumptions tested, evidence over opinion.",
                            "<strong>Partnership</strong> &mdash; we work with your team, not around it.",
                            "<strong>Integrity</strong> &mdash; independent advice, even when it is uncomfortable.",
                            "<strong>Ownership</strong> &mdash; we stay accountable for outcomes, not activity."]),
            ], width=54, gap=0),
        ], gap=64),
    ], bg=WHITE)

    band = section([
        container([
            heading("Ready to take the next step?", "h2", size=42, color=WHITE, align="center", tablet=34, mobile=28),
            para("A 30-minute conversation is usually enough to see whether we are the right partner.",
                 size=18, color="rgba(255,255,255,0.74)", align="center"),
            buttons([("Book a consultation", "/contact/", "light")]),
        ], cls="ho-head ho-head--center", gap=16),
    ], bg=NAVY, cls="ho-band", top=76, bottom=76)

    return [hero, story, collage, mvv, values, band]


# ---------------------------------------------------------------------------
# SERVICES
# ---------------------------------------------------------------------------

def service_block(num, name, intro, items, outcomes, url, flip=False, image=None, alt=""):
    text_col = col([
        eyebrow("Practice %s" % num),
        heading(name, size=38, tablet=32, mobile=28),
        para(intro, size=17),
        check_list(items),
        buttons([("Explore %s" % name.lower(), url, "primary")]),
    ], width=52, gap=18)

    side_kids = []
    if image:
        side_kids.append(media(image, alt, "16x10"))
    side_kids.append(container([
        heading("Typical outcomes", "h4", size=14, color=GOLD, family=SANS),
        check_list(outcomes),
    ], cls="ho-card ho-card--soft", gap=16, settings={
        "padding": {"unit": "px", "top": "30", "right": "30", "bottom": "30", "left": "30", "isLinked": False}}))

    side = col(side_kids, width=40, gap=18)

    kids = [side, text_col] if flip else [text_col, side]
    return row(kids, gap=56)


def page_services():
    hero = page_hero(
        "Our services",
        "Three practices. One integrated answer.",
        "Hackabi works across IT, Operations and Management Consulting. Engage one practice or all three &mdash; "
        "the point is a solution that fits the whole business, not a slice of it.",
        "hero-services", "A team collaborating around a table with laptops",
        tag="Our services", num="03", label="connected<br>practices")

    intro = section([
        row([
            col([eyebrow("How to use us"),
                 heading("Start with the problem, not the practice.", size=34, tablet=29, mobile=26),
                 para("Most clients arrive with a symptom: slow reporting, rising costs, a stalled raise, a team "
                      "that cannot keep up. We diagnose first, then bring the right mix of technology, operating "
                      "model and management discipline.", size=17),
                 para("That is why our practices share one team, one plan and one measure of success.", size=17)],
                width=56, gap=16),
            col([html('<div class="ho-rule">What we bring</div>'),
                 check_list(["Independent, evidence-based diagnosis",
                             "A prioritised plan with numbers attached",
                             "Hands-on delivery with your team",
                             "Capability transfer, not dependency"]),
                 para('<p><a class="ho-link-arrow" href="/contact/">Not sure where to start? Talk to us &rarr;</a></p>', size=15)],
                width=36, gap=16),
        ], gap=64),
    ], bg=WHITE)

    it = section([
        service_block("01", "IT Consulting",
                      "Technology should carry the business, not slow it down. We help you choose, implement and "
                      "govern the systems that make work faster and decisions clearer.",
                      ["IT strategy and roadmap", "ERP, CRM and core system selection",
                       "Cloud, infrastructure and workplace", "Data, reporting and automation"],
                      ["A systems roadmap the board can fund",
                       "Cleaner data and faster reporting",
                       "Lower technology and vendor risk",
                       "Teams that actually use the tools"],
                      "/it-consulting/",
                      image="card-it-analytics",
                      alt="A laptop showing a live performance dashboard"),
    ], bg=SOFT, cls="ho-soft")

    ops = section([
        service_block("02", "Operations Consulting",
                      "Growth exposes the parts of the operation that were never designed for scale. We map how work "
                      "really flows, remove the friction and build controls that hold.",
                      ["Operating model and organisation design", "Process mapping and redesign",
                       "Cost-to-serve and efficiency", "Quality, controls and operational audit"],
                      ["Shorter cycle times and fewer errors",
                       "Clear ownership and accountability",
                       "Lower cost to serve",
                       "Operations that scale without chaos"],
                      "/operations-consulting/", flip=True,
                      image="hero-operations-sm",
                      alt="An open-plan office with teams working at scale"),
    ], bg=WHITE)

    mgmt = section([
        service_block("03", "Management Consulting",
                      "Direction without discipline is a wish. We help leadership teams choose where to play, "
                      "how to win and how to keep performance visible.",
                      ["Strategy and business planning", "Business model and pricing",
                       "Performance management and KPIs", "Governance and transformation office"],
                      ["A strategy your team can execute",
                       "Decision rights and accountability",
                       "Performance visible in one place",
                       "Confidence in front of investors and boards"],
                      "/management-consulting/",
                      image="hero-management-sm",
                      alt="A leadership discussion around a laptop"),
    ], bg=SOFT, cls="ho-soft")

    band = section([
        container([
            heading("Not sure which practice you need?", "h2", size=40, color=WHITE, align="center", tablet=32, mobile=27),
            para("Start with a conversation. We will tell you what we see and whether we can help.",
                 size=18, color="rgba(255,255,255,0.74)", align="center"),
            buttons([("Book a consultation", "/contact/", "light")]),
        ], cls="ho-head ho-head--center", gap=16),
    ], bg=NAVY, cls="ho-band", top=76, bottom=76)

    return [hero, intro, it, ops, mgmt, band]


# ---------------------------------------------------------------------------
# PRACTICE PAGES
# ---------------------------------------------------------------------------

def practice_page(ebrow, title, lead, cards, expect, outcomes, steps, band_title,
                  hero_image, hero_alt, hero_tag, hero_num, hero_label,
                  middle_image, middle_alt, icons):
    hero = page_hero(ebrow, title, lead, hero_image, hero_alt,
                     tag=hero_tag, num=hero_num, label=hero_label)

    what = section([
        head("What we help with", "Practical, senior support where it matters most.", center=True),
        row([card_head(str(i + 1).zfill(2), t, d, width=31.5,
                       icon_name=icons[i] if i < len(icons) else None)
             for i, (t, d) in enumerate(cards)],
            gap=24, align="stretch"),
    ], bg=WHITE)

    mini = '<div class="ho-mini-steps">' + "".join(
        '<div class="ho-mini-step"><span>%s</span><div><strong>%s</strong><p>%s</p></div></div>' % (n, t, d)
        for n, t, d in steps) + "</div>"

    middle = section([
        row([
            col([eyebrow("What you can expect"),
                 heading("Work that changes the numbers, not just the slides.", size=34, tablet=29, mobile=26),
                 para(expect, size=17),
                 check_list(outcomes),
                 buttons([("Book a consultation", "/contact/", "primary")])],
                width=54, gap=18),
            col([
                media(middle_image, middle_alt, "16x10"),
                container([
                    heading("How an engagement typically runs", "h4", size=14, color=GOLD, family=SANS),
                    html(mini),
                ], cls="ho-card", gap=18, settings={
                    "padding": {"unit": "px", "top": "34", "right": "32", "bottom": "34", "left": "32", "isLinked": False}}),
            ], width=40, gap=18),
        ], gap=64),
    ], bg=SOFT, cls="ho-soft")

    band = section([
        container([
            heading(band_title, "h2", size=40, color=WHITE, align="center", tablet=32, mobile=27),
            para("Tell us what is getting in the way. We will tell you honestly whether we can help.",
                 size=18, color="rgba(255,255,255,0.74)", align="center"),
            buttons([("Book a consultation", "/contact/", "light")]),
        ], cls="ho-head ho-head--center", gap=16),
    ], bg=NAVY, cls="ho-band", top=76, bottom=76)

    return [hero, what, middle, band]


def page_it():
    return practice_page(
        "Services / IT Consulting",
        "Technology that carries the business.",
        "From systems strategy to clean data and secure infrastructure, we help you build a technology estate "
        "that is simpler to run, easier to change and trusted by the people who use it.",
        [("IT strategy &amp; roadmap", "A clear view of what to fix, what to replace and what to leave alone &mdash; sequenced and costed."),
         ("System selection", "Requirements, shortlists and vendor evaluation for ERP, CRM, HR and finance platforms."),
         ("Implementation oversight", "Independent leadership of delivery partners so projects land on time and on value."),
         ("Data &amp; reporting", "Single source of truth, KPI definitions, dashboards and reporting your team trusts."),
         ("Cloud &amp; workplace", "Infrastructure, collaboration and device strategy that fits how your people work."),
         ("Security &amp; continuity", "Practical controls, access discipline and recovery plans proportionate to your risk.")],
        "Most technology problems are business problems wearing a technical coat. We start with how work should flow, "
        "then make the systems serve it &mdash; with a plan your team can afford and actually run.",
        ["A sequenced roadmap with costs and owners",
         "Lower spend on tools that do not earn their keep",
         "Faster, cleaner reporting for decision-making",
         "Reduced delivery and cyber risk",
         "A technology function your business trusts"],
        [("01", "Diagnose", "Systems, data, spend and pain points reviewed with the people who use them."),
         ("02", "Design", "Target architecture, priorities and a funded roadmap."),
         ("03", "Deliver", "Vendor management, implementation support and adoption.")],
        "Let's make technology an advantage.",
        hero_image="hero-it",
        hero_alt="Two colleagues reviewing code and system data on screen",
        hero_tag="IT Consulting", hero_num="01", hero_label="practice,<br>connected",
        middle_image="card-data",
        middle_alt="A performance dashboard showing live business data",
        icons=["map", "layers", "play", "chart", "cloud", "shield"])


def page_ops():
    return practice_page(
        "Services / Operations Consulting",
        "Operations that scale without breaking.",
        "We help growing organisations see how work really flows, remove the friction that slows them down and "
        "build the controls that make performance repeatable.",
        [("Operating model design", "Structure, roles and decision rights aligned to how value is actually created."),
         ("Process improvement", "End-to-end mapping, waste removal and simpler ways of working."),
         ("Operational audit", "Independent review of controls, risk, quality and cost-to-serve."),
         ("Efficiency programme", "Cost and throughput improvement without cutting the muscle out of the business."),
         ("Supply &amp; procurement", "Supplier performance, sourcing discipline and inventory working capital."),
         ("Performance routines", "Daily and weekly management rhythms that surface problems early.")],
        "Efficiency is not a round of cuts. It is the removal of work that does not need doing, done in a way that "
        "makes the business easier to run. We design for scale from the start, so the fix holds.",
        ["Shorter lead times and fewer handoffs",
         "Clear ownership from order to cash",
         "Lower cost to serve and less rework",
         "Controls that satisfy auditors and customers",
         "Capacity released for growth"],
        [("01", "Baseline", "Measure the current operation: volume, flow, cost and failure points."),
         ("02", "Redesign", "Agree the future process, structure and controls with the people who run it."),
         ("03", "Stabilise", "Pilot, measure, train and embed the new routine.")],
        "Let's take the friction out of growth.",
        hero_image="hero-operations",
        hero_alt="An open-plan office with teams working at scale",
        hero_tag="Operations Consulting", hero_num="02", hero_label="operations<br>that scale",
        middle_image="card-planning",
        middle_alt="Hands reviewing plans and numbers at a desk",
        icons=["users", "flow", "search", "gauge", "briefcase", "clock"])


def page_mgmt():
    return practice_page(
        "Services / Management Consulting",
        "Clear strategy, confident decisions.",
        "We help leadership teams choose where to focus, align the organisation behind the choice and keep "
        "performance visible enough to act on.",
        [("Strategy &amp; business planning", "Market view, choices, financial plan and a credible route to execution."),
         ("Business model &amp; pricing", "Value proposition, revenue model and pricing that protects margin."),
         ("Organisation design", "Structure, capability and accountability matched to the strategy."),
         ("Performance management", "A small set of KPIs, clear targets and a cadence that drives action."),
         ("Governance", "Board, management and risk forums that make decisions rather than defer them."),
         ("Transformation office", "Programme governance, benefits tracking and delivery discipline.")],
        "A plan is only useful if it changes what people do on Monday. We work with the leadership team to make "
        "the choices explicit, then build the routines that keep those choices alive.",
        ["A strategy the team can explain without the deck",
         "Fewer, better measures of performance",
         "Faster, cleaner decisions at the top",
         "Alignment between structure and strategy",
         "Investor and board confidence"],
        [("01", "Frame", "Agree the question, the evidence and the decision to be made."),
         ("02", "Choose", "Options, trade-offs and a recommended path with numbers attached."),
         ("03", "Mobilise", "Plan, governance, KPIs and the first 90 days.")],
        "Let's make the next decision a clear one.",
        hero_image="hero-management",
        hero_alt="A leadership discussion around a laptop",
        hero_tag="Management Consulting", hero_num="03", hero_label="clear<br>decisions",
        middle_image="hero-management-sm",
        middle_alt="A leadership conversation, close and candid",
        icons=["compass", "puzzle", "users", "gauge", "scale", "refresh"])


# ---------------------------------------------------------------------------
# STARTUPS
# ---------------------------------------------------------------------------

def page_startups():
    hero = page_hero(
        "For startups",
        "From first idea to first profit.",
        "You do not need more advice. You need a partner who can help you test the idea, build the numbers, "
        "raise with confidence and run the business once the money lands.",
        "hero-startups", "A founding team running a whiteboard session with sticky notes",
        tag="For startups", num="04", label="ideation<br>to profit",
        pills_items=["Ideation", "Planning", "Funding", "Profitability"])

    journey = section([
        head("The journey", "Four stages. The right support at each one.", center=True),
        row([
            card([card_top("01", "lightbulb"),
                  heading("Ideate &amp; validate", "h3", size=24),
                  para("Pressure-test the problem, the customer and the economics before you spend a year building.", size=16),
                  check_list(["Customer and market discovery", "Problem-solution fit", "Competitive position"])],
                 width=23),
            card([card_top("02", "map"),
                  heading("Plan", "h3", size=24),
                  para("Turn the idea into a business: model, milestones, team and the capital you actually need.", size=16),
                  check_list(["Business plan and financial model", "Go-to-market plan", "Milestones and budget"])],
                 width=23),
            card([card_top("03", "briefcase"),
                  heading("Fund", "h3", size=24),
                  para("Build the story and the evidence investors expect, then manage the process with discipline.", size=16),
                  check_list(["Pitch deck and data room", "Investor list and outreach", "Term sheet and diligence support"])],
                 width=23),
            card([card_top("04", "chart"),
                  heading("Grow profitably", "h3", size=24),
                  para("Install the operating rhythm that turns revenue into margin and margin into a durable business.", size=16),
                  check_list(["Unit economics and pricing", "Sales and delivery process", "Reporting and cash discipline"])],
                 width=23),
        ], gap=22, align="stretch"),
    ], bg=WHITE)

    offer = section([
        row([
            col([eyebrow("What you get"),
                 heading("A partner in the room, not a report on the shelf.", size=36, tablet=30, mobile=27),
                 para("We work alongside the founding team. That means helping you make the next decision, not just "
                      "describing it. Engagements can be a focused sprint or an ongoing partnership through a raise.", size=17),
                 check_list(["Founder coaching and decision support",
                             "Financial model you understand and can defend",
                             "Investor-ready materials and diligence preparation",
                             "Hiring and operating plan for the first 12 months"]),
                 buttons([("Talk about your startup", "/contact/", "primary")])],
                width=54, gap=18),
            col([
                media("hero-about-sm", "A team reviewing materials together at a shared table", "16x10"),
                container([
                    heading("Investor-ready means", "h4", size=14, color=GOLD, family=SANS),
                    check_list(["A clear thesis and defensible position",
                                "Numbers that reconcile and assumptions that hold",
                                "A credible path to profitability",
                                "A team and plan that can execute the raise",
                                "Answers before the questions are asked"]),
                    para("We have sat on both sides of the table. We prepare you for the conversation, not just the deck.",
                         size=15, color="rgba(255,255,255,0.7)"),
                ], cls="ho-card ho-card--navy", gap=18, settings={
                    "padding": {"unit": "px", "top": "34", "right": "32", "bottom": "34", "left": "32", "isLinked": False}}),
            ], width=40, gap=18),
        ], gap=64),
    ], bg=SOFT, cls="ho-soft")

    band = section([
        container([
            heading("Building something worth backing?", "h2", size=40, color=WHITE, align="center", tablet=32, mobile=27),
            para("Bring the idea, the numbers or the problem. We will help you find the next step.",
                 size=18, color="rgba(255,255,255,0.74)", align="center"),
            buttons([("Book a consultation", "/contact/", "light")]),
        ], cls="ho-head ho-head--center", gap=16),
    ], bg=NAVY, cls="ho-band", top=76, bottom=76)

    return [hero, journey, offer, band]


# ---------------------------------------------------------------------------
# BUSINESS
# ---------------------------------------------------------------------------

def page_business():
    hero = page_hero(
        "For growing organisations",
        "Scale without the strain.",
        "Growth exposes weak systems, unclear ownership and costs that crept in quietly. We help established "
        "organisations audit what is really happening, improve efficiency and protect profitability.",
        "hero-business", "A busy open-plan office floor with teams at their desks",
        tag="For business", num="04", label="scale,<br>sustainably",
        pills_items=["Scale", "Operational audit", "Efficiency", "Profitability"])

    pillars = section([
        head("Where we help", "Four levers that move the business.", center=True),
        row([
            card_head("01", "Scale with structure",
                      "Organisation design, decision rights and management routines that keep a growing business coherent.",
                      icon_name="users", width=48),
            card_head("02", "Audit operations",
                      "An independent view of controls, risk, quality and cost &mdash; with a prioritised fix list.",
                      icon_name="search", width=48),
            card_head("03", "Improve efficiency",
                      "Process redesign and cost-to-serve work that removes friction without cutting capability.",
                      icon_name="gauge", width=48),
            card_head("04", "Strengthen profitability",
                      "Pricing, mix, margin and cash discipline, with a plan the leadership team can own.",
                      icon_name="chart", width=48),
        ], gap=24, align="stretch"),
    ], bg=WHITE)

    model = section([
        row([
            col([eyebrow("How we engage"),
                 heading("A diagnostic first. Then a plan with numbers.", size=36, tablet=30, mobile=27),
                 para("We start with a short, evidence-based diagnostic: where the value leaks, what it costs and "
                      "what is realistically fixable in the next two quarters. You get a clear view before committing "
                      "to a larger programme.", size=17),
                 para("From there we can run the programme with you, support your team, or hand over a plan your "
                      "people deliver. The choice is yours.", size=17),
                 buttons([("Request a diagnostic", "/contact/", "primary")])],
                width=54, gap=18),
            col([
                media("card-data", "A dashboard of financial and performance metrics", "16x10"),
                container([
                    heading("What a diagnostic covers", "h4", size=14, color=GOLD, family=SANS),
                    check_list(["Financial performance and margin drivers",
                                "Process flow and cost-to-serve",
                                "Organisation and accountability",
                                "Systems, data and reporting",
                                "Controls, risk and continuity",
                                "A prioritised 90-day action plan"]),
                ], cls="ho-card ho-card--soft", gap=16, settings={
                    "padding": {"unit": "px", "top": "32", "right": "30", "bottom": "32", "left": "30", "isLinked": False}}),
            ], width=40, gap=18),
        ], gap=64),
    ], bg=SOFT, cls="ho-soft")

    band = section([
        container([
            heading("Ready to grow properly?", "h2", size=40, color=WHITE, align="center", tablet=32, mobile=27),
            para("Let's find the leaks, fix what matters and build the discipline to scale.",
                 size=18, color="rgba(255,255,255,0.74)", align="center"),
            buttons([("Book a consultation", "/contact/", "light")]),
        ], cls="ho-head ho-head--center", gap=16),
    ], bg=NAVY, cls="ho-band", top=76, bottom=76)

    return [hero, pillars, model, band]


# ---------------------------------------------------------------------------
# TRAINING
# ---------------------------------------------------------------------------

def page_training():
    hero = page_hero(
        "Training",
        "Capability that stays after we leave.",
        "Practical programmes for leadership teams, functions and cohorts &mdash; built around your sector, "
        "your stage and the decisions your people actually have to make.",
        "hero-training", "A facilitated workshop with participants around a table",
        tag="Training", num="02", label="capability<br>that stays",
        pills_items=["In-house", "Virtual", "Blended", "Tailored"])

    programmes = section([
        head("Programmes", "Six areas where teams ask for help most.", center=True),
        row([
            card_head("01", "Strategy &amp; business planning", "From market view to financial plan, with a framework your team can reuse.", icon_name="compass"),
            card_head("02", "Project &amp; programme management", "Scoping, governance, risk and delivery discipline for people who run projects.", icon_name="kanban"),
            card_head("03", "Operations excellence", "Process thinking, waste removal and the routines that sustain improvement.", icon_name="flow"),
        ], gap=24, align="stretch"),
        row([
            card_head("04", "Data, reporting &amp; AI literacy", "Reading numbers, asking better questions and using AI tools responsibly.", icon_name="chart"),
            card_head("05", "Financial literacy for managers", "Margins, cash, budgets and the financial consequences of daily decisions.", icon_name="wallet"),
            card_head("06", "Leadership &amp; performance", "Difficult conversations, feedback and the habits of high-performing teams.", icon_name="users"),
        ], gap=24, align="stretch", extra={"margin": {"unit": "px", "top": "24", "right": "0", "bottom": "0", "left": "0", "isLinked": False}}),
    ], bg=WHITE)

    formats = section([
        row([
            col([eyebrow("How we deliver"), heading("Designed around your calendar, not ours.", size=34, tablet=29, mobile=26),
                 para("Every programme is adapted: we interview a few participants, use your real examples and leave "
                      "behind tools the team can keep using.", size=17),
                 check_list(["Half-day and full-day workshops", "Multi-week cohorts with applied assignments",
                             "Leadership offsites and team retreats", "Train-the-trainer for internal faculty"])],
                width=54, gap=18),
            col([
                media("card-collab", "Participants working through an applied exercise together", "16x10"),
                container([
                    heading("Formats", "h4", size=14, color=GOLD, family=SANS),
                    html('<div class="ho-mini-steps">'
                         '<div class="ho-mini-step"><span>01</span><div><strong>In-house</strong><p>Delivered at your office or a venue, for your team only.</p></div></div>'
                         '<div class="ho-mini-step"><span>02</span><div><strong>Virtual</strong><p>Live sessions online, with tools and templates shared after each module.</p></div></div>'
                         '<div class="ho-mini-step"><span>03</span><div><strong>Blended</strong><p>Self-paced work plus live coaching and applied projects.</p></div></div>'
                         '</div>'),
                ], cls="ho-card", gap=16, settings={
                    "padding": {"unit": "px", "top": "32", "right": "30", "bottom": "32", "left": "30", "isLinked": False}}),
            ], width=40, gap=18),
        ], gap=64),
    ], bg=SOFT, cls="ho-soft")

    band = section([
        container([
            heading("Build the team that can carry it.", "h2", size=40, color=WHITE, align="center", tablet=32, mobile=27),
            para("Tell us the capability gap. We will design a programme around it.",
                 size=18, color="rgba(255,255,255,0.74)", align="center"),
            buttons([("Discuss training", "/contact/", "light")]),
        ], cls="ho-head ho-head--center", gap=16),
    ], bg=NAVY, cls="ho-band", top=76, bottom=76)

    return [hero, programmes, formats, band]


# ---------------------------------------------------------------------------
# CONTACT
# ---------------------------------------------------------------------------

def page_contact():
    hero = page_hero(
        "Contact",
        "Start a conversation.",
        "Tell us where you are and what you are trying to change. We reply within one business day.",
        "hero-contact", "Two people shaking hands in a meeting",
        tag="Contact", num="01", label="one business<br>day")

    body = section([
        row([
            col([
                eyebrow("Talk to us"),
                heading("A short conversation is usually enough.", size=32, tablet=28, mobile=25),
                para("We will ask about the business, the goal and what has been tried. If we are not the right "
                     "partner, we will say so and point you somewhere better.", size=17),
                html('<div class="ho-contact-list">'
                     '<div class="ho-contact-item"><span class="ho-contact-item__icon">%s</span><span>Email</span><a href="mailto:hello@hackabi.com">hello@hackabi.com</a></div>'
                     '<div class="ho-contact-item"><span class="ho-contact-item__icon">%s</span><span>Response</span><p>Within one business day</p></div>'
                     '<div class="ho-contact-item"><span class="ho-contact-item__icon">%s</span><span>Engagements</span><p>Advisory, programme delivery and training</p></div>'
                     '</div>' % (ICONS["mail"], ICONS["clock"], ICONS["briefcase"])),
            ], width=42, gap=18),
            col([
                container([
                    heading("Tell us about your goal", "h3", size=24),
                    para("A few lines are enough. We will come back with the right questions.", size=15, color=MUTED),
                    widget("shortcode", {"shortcode": "%%CF7%%"}),
                ], cls="ho-card ho-form-card", gap=14, settings={
                    "padding": {"unit": "px", "top": "36", "right": "34", "bottom": "36", "left": "34", "isLinked": False}}),
            ], width=52, gap=0),
        ], gap=64, align="flex-start"),
    ], bg=WHITE)

    faq = section([
        head("Good to know", "Questions we are often asked.", center=True),
        row([
            col([html('<div class="ho-faq"><h4>Do you work with early-stage startups?</h4>'
                      '<p>Yes. We work from pre-revenue ideation through to Series A and beyond, and we adapt the '
                      'engagement to your stage and budget.</p></div>')], width=48, gap=0),
            col([html('<div class="ho-faq"><h4>Can you work alongside our existing advisers?</h4>'
                      '<p>Often. We are happy to coordinate with lawyers, accountants, auditors and technology partners, '
                      'and we will be clear about who owns what.</p></div>')], width=48, gap=0),
        ], gap=24, align="flex-start"),
        row([
            col([html('<div class="ho-faq"><h4>Do you offer training without a consulting engagement?</h4>'
                      '<p>Yes. Training can be standalone, and many clients start there before deciding on a wider programme.</p></div>')], width=48, gap=0),
            col([html('<div class="ho-faq"><h4>How quickly can you start?</h4>'
                      '<p>Usually within two to three weeks, depending on scope and the team you need. Diagnostics can often start sooner.</p></div>')], width=48, gap=0),
        ], gap=32, align="flex-start", extra={"margin": {"unit": "px", "top": "32", "right": "0", "bottom": "0", "left": "0", "isLinked": False}}),
    ], bg=SOFT, cls="ho-soft")

    return [hero, body, faq]


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------

PAGES = [
    {"key": "home", "title": "Home", "slug": "home", "builder": page_home},
    {"key": "about", "title": "About", "slug": "about", "builder": page_about},
    {"key": "services", "title": "Services", "slug": "services", "builder": page_services},
    {"key": "it-consulting", "title": "IT Consulting", "slug": "it-consulting", "builder": page_it},
    {"key": "operations-consulting", "title": "Operations Consulting", "slug": "operations-consulting", "builder": page_ops},
    {"key": "management-consulting", "title": "Management Consulting", "slug": "management-consulting", "builder": page_mgmt},
    {"key": "startups", "title": "For Startups", "slug": "startups", "builder": page_startups},
    {"key": "business", "title": "For Business", "slug": "business", "builder": page_business},
    {"key": "training", "title": "Training", "slug": "training", "builder": page_training},
    {"key": "contact", "title": "Contact", "slug": "contact", "builder": page_contact},
]

MENUS = {
    "primary": [
        {"key": "about", "title": "About"},
        {"title": "Services", "key": "services", "children": [
            {"key": "it-consulting", "title": "IT Consulting"},
            {"key": "operations-consulting", "title": "Operations Consulting"},
            {"key": "management-consulting", "title": "Management Consulting"},
        ]},
        {"key": "startups", "title": "For Startups"},
        {"key": "business", "title": "For Business"},
        {"key": "training", "title": "Training"},
        {"key": "contact", "title": "Contact"},
    ],
    "footer_services": [
        {"key": "it-consulting", "title": "IT Consulting"},
        {"key": "operations-consulting", "title": "Operations Consulting"},
        {"key": "management-consulting", "title": "Management Consulting"},
        {"key": "training", "title": "Training"},
    ],
    "footer_company": [
        {"key": "about", "title": "About"},
        {"key": "startups", "title": "For Startups"},
        {"key": "business", "title": "For Business"},
        {"key": "contact", "title": "Contact"},
    ],
}


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "pages")
    os.makedirs(out, exist_ok=True)

    manifest = []
    for page in PAGES:
        data = page["builder"]()
        with open(os.path.join(out, page["key"] + ".json"), "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)
        manifest.append({"key": page["key"], "title": page["title"], "slug": page["slug"]})

    with open(os.path.join(here, "pages.json"), "w", encoding="utf-8") as fh:
        json.dump({"pages": manifest, "menus": MENUS}, fh, ensure_ascii=False, indent=2)

    total = 0
    for page in manifest:
        path = os.path.join(out, page["key"] + ".json")
        total += os.path.getsize(path)
        print("%-24s %6.1f KB" % (page["key"], os.path.getsize(path) / 1024))
    print("total %.1f KB" % (total / 1024))


if __name__ == "__main__":
    main()
