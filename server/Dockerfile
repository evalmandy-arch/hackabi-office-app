# syntax=docker/dockerfile:1
#
# Patched Suite backend image.
#
# The bulky application base (Frappe + ERPNext + the `suite` app, ~6.5 GB,
# linux/arm64) is published once as `hackabi-suite-base:v1`. This image only
# re-applies the Suite source files on top of it, so CI builds stay small and
# quick: the base layers already exist in the registry and are reused.
#
# Rebuild/publish the base only when the bench itself changes (new app, new
# system package, Node/Python upgrade):
#   docker tag frappe-combo:v1 ghcr.io/evalmandy-arch/hackabi-suite-base:v1
#   docker push ghcr.io/evalmandy-arch/hackabi-suite-base:v1

ARG BASE_IMAGE=ghcr.io/evalmandy-arch/hackabi-suite-base:v1
FROM ${BASE_IMAGE}

USER root

# reportlab draws the fillable PDF forms; wkhtmltopdf cannot create AcroForm
# fields. It must be installed with the bench interpreter so it lands in the
# env site-packages the app actually imports from (a plain `pip install` writes
# to /usr/local and is invisible to bench, whose sys.prefix is frappe-bench/env).
RUN /home/frappe/frappe-bench/env/bin/python -m pip install --no-cache-dir "reportlab>=4.0,<5" \
 && chown -R frappe:frappe /home/frappe/frappe-bench/env/lib

COPY --chown=frappe:0 suite/ /home/frappe/frappe-bench/apps/suite/suite/

# Fail the build instead of publishing a broken image.
COPY check.py /tmp/check.py
RUN /home/frappe/frappe-bench/env/bin/python /tmp/check.py && rm -f /tmp/check.py

USER frappe

LABEL org.opencontainers.image.source="https://github.com/evalmandy-arch/hackabi-suite-app"
LABEL org.opencontainers.image.description="Hackabi Suite backend: Frappe + ERPNext + suite app (patched)"
LABEL org.opencontainers.image.licenses="proprietary"
