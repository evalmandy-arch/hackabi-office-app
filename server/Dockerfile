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

# bench's raven install builds blurhash-python's C extension; gcc and libc6-dev
# are not in the base image (gcc without libc6-dev can't find assert.h).
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev && rm -rf /var/lib/apt/lists/*

# Frappe Raven: the chat app, serving the suite at /raven. Baked into the
# image so recreation picks it up; the bench then installs it onto both sites
# once (docker exec ... bench --site <site> install-app raven).
USER frappe
RUN bench get-app https://github.com/frappe/raven --branch v3.2.0 --skip-assets \
 && bench build --app raven \
 && rm -rf /home/frappe/.cache/pip
USER root
RUN ln -sfn /home/frappe/frappe-bench/apps/raven/raven/public /home/frappe/frappe-bench/assets/raven

# Unified Office (`server/unified_office`) is the integration app that renders
# the office workspace on its own site (office.hackabi.com).
#
# It cannot be `pip install -e`'d: the bench env runs Python 3.14 without
# setuptools, so the editable backend (`setuptools.build_meta`) is unavailable
# and the install fails. A .pth file on the env's site-packages path makes
# `import unified_office` resolve to the app directory with no build backend,
# no network and no egg-info.
COPY --chown=frappe:0 unified_office/ /home/frappe/frappe-bench/apps/unified_office/
RUN mkdir -p /home/frappe/frappe-bench/apps/unified_office/unified_office/public \
 && SP=$(/home/frappe/frappe-bench/env/bin/python -c "import site; print(site.getsitepackages()[0])") \
 && echo /home/frappe/frappe-bench/apps/unified_office > "$SP/unified_office.pth" \
 && chown -R frappe:0 "$SP/unified_office.pth" \
 && ln -sfn /home/frappe/frappe-bench/apps/unified_office/unified_office/public /home/frappe/frappe-bench/assets/unified_office \
 && /home/frappe/frappe-bench/env/bin/python -c "import unified_office; print('unified_office', unified_office.__version__)"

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
