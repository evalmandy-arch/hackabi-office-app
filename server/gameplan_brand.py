"""Brand Frappe Gameplan as Home Office Teams, in place.

Run at base-image build time, after `bench get-app gameplan` downloaded the
pinned tag and before `bench build --app gameplan`. The Vite bundle carries the
visible name, so the text and logo patches must land first and the assets must
be rebuilt afterwards.

    /home/frappe/frappe-bench/env/bin/python gameplan_brand.py [app_dir]

Every replacement asserts that its source string exists. A tag bump should fail
the build loudly rather than publish an app that still says "Gameplan" in one
corner.

The app id stays `gameplan`: Frappe hooks, doctypes, roles and API routes carry
that name, and the suite links to its page at `/g`.
"""

from __future__ import annotations

import sys
from pathlib import Path

APP_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else "/home/frappe/frappe-bench/apps/gameplan")

BLUE = "#4682B4"
AMBER = "#FFBF00"
WHITE = "#FFFFFF"

TEAMS_LOGO = """<template>
  <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 48 48">
    <rect width="48" height="48" rx="12" fill="#4682B4" />
    <circle cx="18.5" cy="18" r="4.5" fill="#FFFFFF" />
    <path d="M10 34.5C10 29.8 13.8 26 18.5 26C23.2 26 27 29.8 27 34.5Z" fill="#FFFFFF" />
    <circle cx="31" cy="20" r="3.6" fill="#FFBF00" />
    <path d="M26 33.5C26 29.9 28.9 27 32.5 27C36.1 27 39 29.9 39 33.5Z" fill="#FFBF00" />
    <path
      d="M31 9.5H39C40.1 9.5 41 10.4 41 11.5V15.5C41 16.6 40.1 17.5 39 17.5H36.5L33.5 20V17.5H31C29.9 17.5 29 16.6 29 15.5V11.5C29 10.4 29.9 9.5 31 9.5Z"
      fill="#FFFFFF"
    />
  </svg>
</template>
"""


def edit(relative: str, old: str, new: str, count: int = 1) -> None:
    path = APP_DIR / relative
    text = path.read_text(encoding="utf-8")
    found = text.count(old)
    if found < count:
        raise SystemExit(
            f"branding: expected {count} occurrence(s) of {old!r} in {relative}, found {found}"
        )
    path.write_text(text.replace(old, new), encoding="utf-8")
    print(f"patched {relative}: {old.splitlines()[0][:70]!r}")


def write(relative: str, content: str) -> None:
    (APP_DIR / relative).write_text(content, encoding="utf-8")
    print(f"wrote {relative}")


def brand_text() -> None:
    edit("frontend/index.html", "<title>Gameplan</title>", "<title>Teams</title>")

    write("frontend/src/components/GameplanLogo.vue", TEAMS_LOGO)

    edit(
        "frontend/src/components/AboutDialog.vue",
        '<h3 class="text-2xl-semibold text-ink-gray-9">Gameplan</h3>',
        '<h3 class="text-2xl-semibold text-ink-gray-9">Teams</h3>',
    )
    edit("frontend/src/components/AppDropdown.vue", 'aria-label="Gameplan menu"', 'aria-label="Teams menu"')
    edit("frontend/src/pages/Onboarding.vue", "Welcome to Gameplan", "Welcome to Teams")
    edit(
        "frontend/src/pages/ProfileCustomize.vue",
        "Customize Profile | Gameplan",
        "Customize Profile | Teams",
    )
    edit(
        "frontend/src/components/Settings/MembersSettings.vue",
        "sign in to Gameplan.",
        "sign in to Teams.",
    )
    edit(
        "frontend/src/pages/NoCommunities.vue",
        "Ask a Gameplan Admin to create or unarchive a community so you can start collaborating.",
        "Ask a Teams admin to create or unarchive a community so you can start collaborating.",
    )
    edit(
        "frontend/src/pages/Configure/CommunitiesList.vue",
        "A Gameplan Admin creates communities. Ask for one, or for an invite to a private community.",
        "A Teams admin creates communities. Ask for one, or for an invite to a private community.",
    )

    edit("gameplan/hooks.py", 'app_title = "Gameplan"', 'app_title = "Teams"')
    edit("gameplan/hooks.py", 'app_icon_title = "Gameplan"', 'app_icon_title = "Teams"')
    edit("gameplan/hooks.py", '\t\t"title": "Gameplan",', '\t\t"title": "Teams",')

    edit(
        "gameplan/www/g.py",
        "You do not have access to Gameplan. Ask an admin to invite you.",
        "You do not have access to Teams. Ask an admin to invite you.",
    )

    edit(
        "gameplan/gameplan/doctype/gp_invitation/gp_invitation.py",
        'title = "Gameplan"',
        'title = "Teams"',
    )
    edit(
        "gameplan/gameplan/doctype/gp_invitation/gp_invitation.py",
        'subject="You now have access to Gameplan",',
        'subject="You now have access to Teams",',
    )

    edit(
        "gameplan/email_digest.py",
        'return f"Your {profile.email_digest_frequency} Gameplan digest"',
        'return f"Your {profile.email_digest_frequency} Teams digest"',
    )

    edit("gameplan/config/desktop.py", '"label": _("Gameplan")', '"label": _("Teams")')
    edit("gameplan/config/docs.py", 'context.brand_html = "Gameplan"', 'context.brand_html = "Teams"')

    edit(
        "gameplan/templates/emails/email_digest.html",
        ">Gameplan</span>",
        ">Teams</span>",
    )
    edit(
        "gameplan/templates/emails/email_digest.html",
        ">Open Gameplan</a>",
        ">Open Teams</a>",
    )
    edit(
        "gameplan/templates/emails/email_digest.html",
        "email digests are enabled in Gameplan.",
        "email digests are enabled in Teams.",
    )
    edit(
        "gameplan/templates/emails/email_digest.txt",
        "Open Gameplan:",
        "Open Teams:",
    )
    edit(
        "gameplan/templates/emails/email_digest.txt",
        "email digests are enabled in Gameplan.",
        "email digests are enabled in Teams.",
    )
    edit(
        "gameplan/templates/emails/gameplan_access_granted.html",
        "You now have access to Gameplan",
        "You now have access to Teams",
    )
    edit(
        "gameplan/templates/emails/gameplan_access_granted.html",
        ">Open Gameplan</a>",
        ">Open Teams</a>",
    )
    edit(
        "gameplan/templates/emails/gameplan_invitation.html",
        "You have been invited to join Gameplan",
        "You have been invited to join Teams",
    )

    edit(
        "gameplan/public/manifest/site.webmanifest",
        '{\n  "display": "standalone",\n  "short_name": "Gameplan",',
        '{\n  "name": "Teams",\n  "display": "standalone",\n  "short_name": "Teams",',
    )


def brand_icons() -> None:
    from PIL import Image, ImageDraw

    def mark(image: Image.Image, origin: float, side: float) -> None:
        """Draw the Teams mark into a square region, in 0..48 units."""
        draw = ImageDraw.Draw(image)
        scale = side / 48.0

        def x(value: float) -> float:
            return origin + value * scale

        def y(value: float) -> float:
            return origin + value * scale

        # The white member, then the amber member joining the conversation.
        draw.ellipse([x(14), y(13.5), x(23), y(22.5)], fill=WHITE)
        draw.pieslice([x(10), y(26), x(27), y(43)], 180, 360, fill=WHITE)
        draw.ellipse([x(27.4), y(16.4), x(34.6), y(23.6)], fill=AMBER)
        draw.pieslice([x(26), y(27), x(39), y(40)], 180, 360, fill=AMBER)
        # A speech bubble: Teams is a place to talk as well as share files.
        draw.rounded_rectangle(
            [x(29), y(9.5), x(41), y(17.5)], radius=2 * scale, fill=WHITE
        )
        draw.polygon(
            [(x(36.5), y(17)), (x(33.5), y(20)), (x(33.5), y(17))], fill=WHITE
        )

    def icon(size: int, maskable: bool = False) -> Image.Image:
        # Draw at 4x and downsample: PIL has no antialiasing on shapes.
        work = size * 4
        image = Image.new("RGBA", (work, work), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        if maskable:
            # Full-bleed background; keep the mark inside the 80% safe zone.
            draw.rectangle([0, 0, work, work], fill=BLUE)
            side = work * 0.70
            origin = (work - side) / 2
        else:
            draw.rounded_rectangle(
                [0, 0, work - 1, work - 1], radius=work * 12 / 48, fill=BLUE
            )
            side = work * 0.84
            origin = (work - side) / 2
        mark(image, origin, side)
        return image.resize((size, size), Image.LANCZOS)

    icons = {
        "gameplan/public/manifest/apple-icon-180.png": (180, False),
        "gameplan/public/manifest/favicon-196.png": (196, False),
        "gameplan/public/manifest/icon-any-192.png": (192, False),
        "gameplan/public/manifest/icon-any-512.png": (512, False),
        "gameplan/public/manifest/icon-maskable-192.png": (192, True),
        "gameplan/public/manifest/icon-maskable-512.png": (512, True),
        "gameplan/public/gameplan_logo_256.png": (256, False),
    }
    for relative, (size, maskable) in icons.items():
        icon(size, maskable).save(APP_DIR / relative, optimize=True)
        print(f"icon {relative} ({size}px{', maskable' if maskable else ''})")


if __name__ == "__main__":
    if not (APP_DIR / "gameplan").is_dir():
        raise SystemExit(f"branding: {APP_DIR} is not a Gameplan checkout")
    brand_text()
    brand_icons()
    print("Teams branding applied.")
