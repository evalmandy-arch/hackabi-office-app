# syntax=docker/dockerfile:1
#
# Patched Suite backend image.
#
# The bulky application base (Frappe + ERPNext + the `suite` app + Helpdesk,
# Telephony and Teams/Gameplan, ~9 GB, linux/arm64) is published as
# `hackabi-suite-base:v3`. This image only re-applies the Suite source files on
# top of it, so CI builds stay small and quick: the base layers already exist in
# the registry and are reused.
#
# Rebuild/publish the base only when the bench itself changes (new app, new
# system package, Node/Python upgrade). The recipe is server/base-v3.Dockerfile
# and is built natively on the arm64 host:
#   docker build -f base-v3.Dockerfile -t hackabi-suite-base:v3 .
#   docker tag hackabi-suite-base:v3 ghcr.io/evalmandy-arch/hackabi-suite-base:v3
#   docker push ghcr.io/evalmandy-arch/hackabi-suite-base:v3

ARG BASE_IMAGE=ghcr.io/evalmandy-arch/hackabi-suite-base:v3
FROM ${BASE_IMAGE}

USER root

# reportlab draws the fillable PDF forms; wkhtmltopdf cannot create AcroForm
# fields. It must be installed with the bench interpreter so it lands in the
# env site-packages the app actually imports from (a plain `pip install` writes
# to /usr/local and is invisible to bench, whose sys.prefix is frappe-bench/env).
RUN /home/frappe/frappe-bench/env/bin/python -m pip install --no-cache-dir "reportlab>=4.0,<5" \
 && chown -R frappe:0 /home/frappe/frappe-bench/env/lib

COPY --chown=frappe:0 suite/ /home/frappe/frappe-bench/apps/suite/suite/

# Unified Office (`server/unified_office`) is the integration app that renders
# the office workspace on its own site (office.hackabi.com). It is installed as
# an editable package so `import unified_office` resolves for every bench
# process, exactly like the apps baked into the base image.
COPY --chown=frappe:0 unified_office/ /home/frappe/frappe-bench/apps/unified_office/
RUN /home/frappe/frappe-bench/env/bin/python -m pip install --no-cache-dir --no-deps --no-build-isolation \
      -e /home/frappe/frappe-bench/apps/unified_office \
 && chown -R frappe:0 /home/frappe/frappe-bench/env/lib \
 && mkdir -p /home/frappe/frappe-bench/apps/unified_office/unified_office/public \
 && ln -sfn /home/frappe/frappe-bench/apps/unified_office/unified_office/public /home/frappe/frappe-bench/assets/unified_office

# Image-level branding and serving fixes: immutable caching for the hashed
# bundles (the frontend container serves /assets itself) and the suite
# stylesheet on the Teams SPA page. See image_setup.py.
COPY image_setup.py /tmp/image_setup.py
RUN /home/frappe/frappe-bench/env/bin/python /tmp/image_setup.py && rm -f /tmp/image_setup.py

# Fail the build instead of publishing a broken image.
COPY check.py /tmp/check.py
RUN /home/frappe/frappe-bench/env/bin/python /tmp/check.py && rm -f /tmp/check.py

USER frappe

LABEL org.opencontainers.image.source="https://github.com/evalmandy-arch/hackabi-suite-app"
LABEL org.opencontainers.image.description="Hackabi Suite backend: Frappe + ERPNext + suite app (patched)"
LABEL org.opencontainers.image.licenses="proprietary"
