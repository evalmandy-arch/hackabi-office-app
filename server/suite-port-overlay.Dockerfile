# syntax=docker/dockerfile:1
# Thin overlay with selective ports from upstream frappe/suite v0.1.0:
#   - suite version aligned with the 16.64 stack (16.64.0)
#   - after_job hook to close Mail HTTP pools after background jobs
# Build context: ./server
ARG BASE_IMAGE=ghcr.io/evalmandy-arch/hackabi-office-backend@sha256:11300bbe90069652dd7e062dbcc0f900c95358d3eca0f09a12b40ded93959071
FROM ${BASE_IMAGE}

COPY --chown=frappe:0 suite/__init__.py /home/frappe/frappe-bench/apps/suite/suite/__init__.py
COPY --chown=frappe:0 suite/hooks.py /home/frappe/frappe-bench/apps/suite/suite/hooks.py
COPY --chown=frappe:0 suite/mail/framework.py /home/frappe/frappe-bench/apps/suite/suite/mail/framework.py
