# syntax=docker/dockerfile:1
#
# Base image v3: v2 plus Frappe Gameplan v0.1.24, published as Teams.
#
# Gameplan is a Node/Vite SPA with a Python backend. Building it in CI under
# QEMU took several minutes per push, so it is baked here once, natively on
# the arm64 host, exactly like Helpdesk in v2. The app image (server/Dockerfile)
# then only re-applies the suite sources on top.
#
# Gameplan keeps its app id and module name (`gameplan`): roles, doctypes and
# the `/g` route depend on them, and the suite launcher links to that page as
# "Teams". Only the visible strings, logo and icons are Home Office branded.

FROM ghcr.io/evalmandy-arch/hackabi-suite-base:v2
# The v2 layer is the last image built with the older bench; v3's own content
# (gameplan) is added below and published as :v3 by the recipe at the top of
# server/Dockerfile.

USER frappe
WORKDIR /home/frappe/frappe-bench

# v0.1.24 is the release that matches Frappe 16 (`>=16.0.0-dev`). The commit is
# pinned (apps.json) because a branch/tag name alone can be moved upstream.
# Skip the asset build for now: the branding patch below edits the frontend
# sources, so the bundle must be compiled after it.
RUN --mount=type=cache,target=/home/frappe/.cache/yarn,sharing=locked,uid=1000,gid=0 \
    --mount=type=cache,target=/home/frappe/.cache/pip,sharing=locked,uid=1000,gid=0 \
    bench get-app https://github.com/frappe/gameplan --branch v0.1.24 --skip-assets \
 && git -C /home/frappe/frappe-bench/apps/gameplan checkout a3ea329b8e41d71ab62b698aa8f892e4f09fcb5d

USER root
COPY gameplan_brand.py /tmp/gameplan_brand.py
RUN cd /home/frappe/frappe-bench/apps/gameplan \
 && /home/frappe/frappe-bench/env/bin/python /tmp/gameplan_brand.py \
 && rm /tmp/gameplan_brand.py

USER frappe
# Compile the Teams-branded SPA. The pyproject's [tool.bench.assets] entry
# writes the bundle to gameplan/public/frontend and the page to www/g.html.
RUN --mount=type=cache,target=/home/frappe/.cache/yarn,sharing=locked,uid=1000,gid=0 \
    --mount=type=cache,target=/home/frappe/.cache/pip,sharing=locked,uid=1000,gid=0 \
    cd /home/frappe/frappe-bench \
 && bench build --app gameplan

USER root
# Serve /assets/gameplan/... from the app's public directory, the same way
# helpdesk and telephony are exposed in v2.
RUN ln -sfn /home/frappe/frappe-bench/apps/gameplan/gameplan/public /home/frappe/frappe-bench/assets/gameplan

USER frappe

LABEL org.opencontainers.image.description="Hackabi Suite base v3: Frappe + ERPNext + suite + helpdesk + telephony + Teams (Gameplan)"
