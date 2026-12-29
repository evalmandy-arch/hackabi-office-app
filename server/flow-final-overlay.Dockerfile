# syntax=docker/dockerfile:1
# Thin final overlay on the verified Frappe 16.64 release image:
#  1. removes unused upstream apps (ERPNext, Helpdesk)
#  2. replaces the Vite-built launcher SPA with the current frontend-dist
#     artifact (GET is_enabled fix -> Assistant tile visible)
# No base bench, Python env or other apps are rebuilt.
# Build context is the extracted frontend-dist artifact directory.
ARG BASE_IMAGE=ghcr.io/evalmandy-arch/hackabi-office-backend@sha256:d5f66ccb4eafe54345999a103bd383bfb8fb9571f3f19b520becb33ec56dbc5c
FROM ${BASE_IMAGE}

USER root
RUN rm -rf /home/frappe/frappe-bench/apps/erpnext \
          /home/frappe/frappe-bench/apps/helpdesk \
          /home/frappe/frappe-bench/apps/telephony \
          /home/frappe/frappe-bench/apps/unified_office \
          /home/frappe/frappe-bench/assets/erpnext \
          /home/frappe/frappe-bench/assets/helpdesk \
          /home/frappe/frappe-bench/assets/telephony \
          /home/frappe/frappe-bench/assets/unified_office \
          /home/frappe/frappe-bench/env/lib/python3.14/site-packages/unified_office.pth

COPY --chown=frappe:0 suite/public/frontend/ /home/frappe/frappe-bench/apps/suite/suite/public/frontend/
COPY --chown=frappe:0 suite/www/suite.html /home/frappe/frappe-bench/apps/suite/suite/www/suite.html
COPY --chown=frappe:0 suite/www/service-worker.js /home/frappe/frappe-bench/apps/suite/suite/www/service-worker.js
COPY --chown=frappe:0 unified_office/unified_office/public/frontend/ /home/frappe/frappe-bench/apps/unified_office/unified_office/public/frontend/

USER frappe
