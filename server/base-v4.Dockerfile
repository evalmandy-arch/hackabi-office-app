# syntax=docker/dockerfile:1
#
# Base image v4: v3 upgraded to the pinned Frappe (16.64.0, d5559331).
#
# The v1/v2 recipes are not in this repository, and the published v3 has no
# .git in apps/frappe, so the pinned source is overlaid from the GitHub archive
# instead of a checkout. The app image (server/Dockerfile) then re-applies the
# suite sources on top as usual.

ARG BASE_IMAGE=ghcr.io/evalmandy-arch/hackabi-suite-base:v3
FROM ${BASE_IMAGE}

ARG FRAPPE_SHA=d55593311f2767abf58c3ed588f69f0a24b249d8
ARG FRAPPE_VERSION=16.64.0

USER frappe
WORKDIR /home/frappe/frappe-bench

# Overlay exactly the pinned commit's source (the base's tree has no .git).
# A heredoc ends the RUN instruction, so the download and the extraction are
# two steps.
RUN /home/frappe/frappe-bench/env/bin/python - "$FRAPPE_SHA" <<'PY'
import sys
import urllib.request

sha = sys.argv[1]
url = f"https://github.com/frappe/frappe/archive/{sha}.tar.gz"
urllib.request.urlretrieve(url, "/tmp/frappe.tgz")
print("downloaded", url)
PY

RUN cd apps/frappe \
 && tar xzf /tmp/frappe.tgz --strip-components=1 -C . \
 && rm /tmp/frappe.tgz \
 && grep -m1 '__version__' frappe/__init__.py

RUN test "$(grep -m1 '__version__' apps/frappe/frappe/__init__.py | cut -d'"' -f2)" = "$FRAPPE_VERSION"

# The base's env has root-owned packages (PIL): hand them to the bench user
# before pip writes there.
USER root
RUN chown -R frappe:0 /home/frappe/frappe-bench/env/lib /home/frappe/frappe-bench/apps/frappe
USER frappe

# The pinned Frappe's own Python dependencies into the bench environment.
RUN --mount=type=cache,target=/home/frappe/.cache/pip,sharing=locked,uid=1000,gid=0 \
    env/bin/pip install -e apps/frappe

# Frappe's assets must match the new version.
RUN --mount=type=cache,target=/home/frappe/.cache/yarn,sharing=locked,uid=1000,gid=0 \
    bench build --app frappe

USER root
LABEL org.opencontainers.image.description="Hackabi Suite base v4: v3 with Frappe pinned to 16.64.0"
