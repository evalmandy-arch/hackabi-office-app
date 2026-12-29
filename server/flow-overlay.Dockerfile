# syntax=docker/dockerfile:1
# Thin overlay on the verified Frappe 16.64 backend image: installs only `procps`
# (`ps`), which Frappe 16.64's `bench flow-server serve` requires for its
# daemon-liveness check. No base image, apps or SPA assets are rebuilt.
ARG BASE_IMAGE=ghcr.io/evalmandy-arch/hackabi-office-backend@sha256:e6ee8b5bca65d22e3d3b0a2ee00c0f6e8e29649fd6ff620e781f26a441b90b99
FROM ${BASE_IMAGE}

USER root
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends procps \
 && rm -rf /var/lib/apt/lists/*
USER frappe
