# syntax=docker/dockerfile:1
# Thin SPA overlay on the verified Frappe 16.64 + procps image: replaces only
# the Vite-built launcher assets with the current frontend-dist artifact from
# CI. No base, apps or Python layers are rebuilt.
# Build context is the extracted frontend-dist artifact directory.
ARG BASE_IMAGE=ghcr.io/evalmandy-arch/hackabi-office-backend@sha256:1b7b689a6f1110e9d3891cde3cf9664d8c1496a5d8065a531a51d3080b790c73
FROM ${BASE_IMAGE}

COPY --chown=frappe:0 suite/public/frontend/ /home/frappe/frappe-bench/apps/suite/suite/public/frontend/
COPY --chown=frappe:0 suite/www/suite.html /home/frappe/frappe-bench/apps/suite/suite/www/suite.html
COPY --chown=frappe:0 suite/www/service-worker.js /home/frappe/frappe-bench/apps/suite/suite/www/service-worker.js
COPY --chown=frappe:0 unified_office/unified_office/public/frontend/ /home/frappe/frappe-bench/apps/unified_office/unified_office/public/frontend/
