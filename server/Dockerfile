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

# Toolchain pins from apps.json (T0.1). The base image owns Python/Frappe; we
# verify the major version here and record the full `bench version` output in
# the image so the release manifest can prove which runtime was shipped.
ARG PYTHON_VERSION=3.14.10
ARG FRAPPE_VERSION=16.64.0
ARG NODE_VERSION=24.14.0
ARG MARIADB_VERSION=11.8
ARG REDIS_VERSION=8.6
ARG TRAEFIK_VERSION=3.7
# Reproducible timestamps (T0.1). The caller MUST pass the commit timestamp:
# docker build --build-arg SOURCE_DATE_EPOCH=<git log -1 --format=%ct> .
# No default is given on purpose: a hardcoded 0 would hide a missing argument.
ARG SOURCE_DATE_EPOCH
ENV SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH}

USER root

# ERPNext and Helpdesk are not part of the Home Office stack (not installed on
# any site); strip the unused upstream apps inherited from the Frappe base so
# bench version, sites/apps.txt and migrate never see them.
RUN rm -rf /home/frappe/frappe-bench/apps/erpnext \
          /home/frappe/frappe-bench/apps/helpdesk \
          /home/frappe/frappe-bench/assets/erpnext \
          /home/frappe/frappe-bench/assets/helpdesk

# Frappe 16.64's `bench flow-server serve` checks daemon liveness with `ps`
# (procps); without it the supervised Flow daemon crashes on startup.
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends procps \
 && rm -rf /var/lib/apt/lists/*

# reportlab draws the fillable PDF forms; wkhtmltopdf cannot create AcroForm
# fields. It must be installed with the bench interpreter so it lands in the
# env site-packages the app actually imports from (a plain `pip install` writes
# to /usr/local and is invisible to bench, whose sys.prefix is frappe-bench/env).
# Exact pin + BuildKit pip cache (T0.1): the cache lives outside the image.
RUN --mount=type=cache,target=/root/.cache/pip,sharing=locked \
    /home/frappe/frappe-bench/env/bin/python -m pip install "reportlab==4.5.1" \
 && chown -R frappe:0 /home/frappe/frappe-bench/env/lib

RUN /home/frappe/frappe-bench/env/bin/python -c \
      "import sys; assert sys.version_info[:2] == (3, 14), sys.version" \
 && (bench version || echo "bench version unavailable at build time") \
      > /etc/home-office-image-versions.txt \
 && cat /etc/home-office-image-versions.txt

# Apply owned source patches (Flow launcher None-response guard). The same
# script runs in the CI bench so image and CI never diverge (B amendment).
COPY --chown=root:0 patches/apply_patches.sh patches/patch_flow_launcher.py /tmp/
RUN bash /tmp/apply_patches.sh /home/frappe/frappe-bench \
 && rm -f /tmp/apply_patches.sh /tmp/patch_flow_launcher.py

COPY --chown=frappe:0 suite/ /home/frappe/frappe-bench/apps/suite/suite/

# bench's raven install builds blurhash-python's C extension; gcc and libc6-dev
# are not in the base image (gcc without libc6-dev can't find assert.h).
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev

# Frappe Raven: the chat app, serving the suite at /raven. Baked into the
# image so recreation picks it up; the bench then installs it onto both sites
# once (docker exec ... bench --site <site> install-app raven).
USER frappe
# Pin the app by commit SHA, not just a mutable branch name (apps.json is the
# source of truth; keep this line in sync with it).
# Network flake guard (T0.3): the registry can time out mid-install. A long
# yarn timeout plus bounded retries keeps one bad connection from failing the
# whole image build.
# `yarn` is not on PATH in this stage; yarn reads the timeout from the env.
RUN YARN_NETWORK_TIMEOUT=600000 \
 && for attempt in 1 2 3; do \
      if bench get-app https://github.com/frappe/raven --branch v3.2.0 --skip-assets; then break; fi; \
      echo "raven get-app failed (attempt $attempt), retrying"; sleep 15; \
    done \
 && test -d /home/frappe/frappe-bench/apps/raven \
 && git -C /home/frappe/frappe-bench/apps/raven checkout 5a5e4c48e477831d82943ba241e20cc9fb6ce578 \
 && rm -rf /home/frappe/.cache/pip

# Live Home Office customizations baked into the image: Raven Teams merge and
# native task UI, consolidated Gameplan/Raven profile + shared theme, and the
# Frappe OAuth2 HTTPS redirect behind the TLS-terminating proxy. See
# customizations/README.md.
USER root
COPY --chown=root:0 customizations /tmp/customizations
RUN bash /tmp/customizations/apply_customizations.sh /home/frappe/frappe-bench \
 && rm -rf /tmp/customizations

# Build the patched Raven app assets with the bench's own build pipeline.
USER frappe
RUN for attempt in 1 2 3; do \
      if bench build --app raven; then break; fi; \
      echo "raven build failed (attempt $attempt), retrying"; sleep 15; \
    done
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

# Tenant runtime app (T0.3): HO Tenant Settings, public/private config and the
# signed apply_config endpoint. Same .pth install as unified_office above; it is
# installed onto a site by adoption (T1.8), not by this image.
# Option B Flow adapter (stdlib-only HTTP face on the site's own Flow daemon).
COPY --chown=frappe:0 flow_ai_adapter /opt/flow-ai-adapter/flow_ai_adapter
ENV PYTHONPATH=/opt/flow-ai-adapter

COPY --chown=frappe:0 ho_tenant/ /home/frappe/frappe-bench/apps/ho_tenant/
RUN SP=$(/home/frappe/frappe-bench/env/bin/python -c "import site; print(site.getsitepackages()[0])") \
 && echo /home/frappe/frappe-bench/apps/ho_tenant > "$SP/ho_tenant.pth" \
 && chown -R frappe:0 "$SP/ho_tenant.pth" \
 && /home/frappe/frappe-bench/env/bin/python -c "import ho_tenant; print('ho_tenant', ho_tenant.__version__)"

# Image-level branding and serving fixes: immutable caching for the hashed
# bundles (the frontend container serves /assets itself) and the suite
# stylesheet on the Teams SPA page. See image_setup.py.
COPY image_setup.py /tmp/image_setup.py
RUN /home/frappe/frappe-bench/env/bin/python /tmp/image_setup.py && rm -f /tmp/image_setup.py



# The base image carries an older `apps/suite/frontend` Vite source tree;
# without refreshing it, `bench build` below silently rebuilds a stale SPA
# (missing newer launcher tiles) over the frontend-dist artifact from CI.
COPY --chown=frappe:0 frontend/ /home/frappe/frappe-bench/apps/suite/frontend/

# Assets must match the code in this image (base Frappe + suite sources).
# The frontend container serves its own /assets, so assets built only at
# runtime would diverge from the manifest the site uses (broken CSS).
USER frappe
RUN --mount=type=cache,target=/home/frappe/.cache/yarn,sharing=locked,uid=1000,gid=0 \
    bench build
USER root

# Publish deterministic versioned build directories + current.json beside the
# root engine trees so returning browsers resolve the build they already cache.
COPY --chown=root:0 publish_engine_builds.py /tmp/publish_engine_builds.py
RUN /home/frappe/frappe-bench/env/bin/python /tmp/publish_engine_builds.py \
      /home/frappe/frappe-bench/apps/suite/suite/public/unified \
 && rm -f /tmp/publish_engine_builds.py

# Fail the build instead of publishing a broken image.
COPY check.py /tmp/check.py
RUN /home/frappe/frappe-bench/env/bin/python /tmp/check.py && rm -f /tmp/check.py

USER frappe

LABEL org.opencontainers.image.source="https://github.com/evalmandy-arch/hackabi-suite-app"
LABEL org.opencontainers.image.description="Hackabi Suite backend: Frappe + ERPNext + suite app (patched)"
LABEL org.opencontainers.image.licenses="proprietary"
