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

USER frappe
WORKDIR /home/frappe/frappe-bench

# v0.1.24 is the release that matches Frappe 16 (`>=16.0.0-dev`); this bench
# runs 16.53.0. Skip the asset build for now: the branding patch below edits
# the frontend sources, so the bundle must be compiled after it.
RUN bench get-app https://github.com/frappe/gameplan --branch v0.1.24 --skip-assets \
 && yarn cache clean \
 && rm -rf /home/frappe/.cache/pip

USER root
COPY gameplan_brand.py /tmp/gameplan_brand.py
RUN cd /home/frappe/frappe-bench/apps/gameplan \
 && /home/frappe/frappe-bench/env/bin/python /tmp/gameplan_brand.py \
 && rm /tmp/gameplan_brand.py

USER frappe
# Compile the Teams-branded SPA. The pyproject's [tool.bench.assets] entry
# writes the bundle to gameplan/public/frontend and the page to www/g.html.
RUN cd /home/frappe/frappe-bench \
 && bench build --app gameplan \
 && yarn cache clean

USER root
# Serve /assets/gameplan/... from the app's public directory, the same way
# helpdesk and telephony are exposed in v2.
RUN ln -sfn /home/frappe/frappe-bench/apps/gameplan/gameplan/public /home/frappe/frappe-bench/assets/gameplan

USER frappe

LABEL org.opencontainers.image.description="Hackabi Suite base v3: Frappe + ERPNext + suite + helpdesk + telephony + Teams (Gameplan)"
