#!/bin/bash
# Recreates opendoc-share against the office bench.
# The only functional change: FRAPPE_BASE=http://office-backend:8000 (was
# http://backend:8000, i.e. the shared desk bench). Labels, volume, port and
# network are copied verbatim from the running container so /collab routing is
# unchanged.
set -euo pipefail

docker stop opendoc-share
docker rm opendoc-share

docker run -d \
  --name opendoc-share \
  --network frappe_default \
  --restart unless-stopped \
  -v /var/lib/opendoc-rooms:/var/lib/opendoc-rooms \
  -e PORT=8100 \
  -e ROOMS_DIR=/var/lib/opendoc-rooms \
  -e RELAY_BIN=/usr/local/bin/opendoc-relay \
  -e PUBLIC_BASE=https://office.hackabi.com \
  -e COLLAB_PREFIX=/collab \
  -e FRAPPE_BASE=http://office-backend:8000 \
  --label 'traefik.enable=true' \
  --label 'traefik.docker.network=frappe_default' \
  --label 'traefik.http.routers.opendoc-share.entrypoints=websecure' \
  --label 'traefik.http.routers.opendoc-share.middlewares=opendoc-share-strip' \
  --label 'traefik.http.routers.opendoc-share.rule=(Host(`office.hackabi.com`)) && PathPrefix(`/collab`)' \
  --label 'traefik.http.routers.opendoc-share.priority=490' \
  --label 'traefik.http.routers.opendoc-share.tls.certresolver=main-resolver' \
  --label 'traefik.http.middlewares.opendoc-share-strip.stripprefix.prefixes=/collab' \
  --label 'traefik.http.services.opendoc-share.loadbalancer.server.port=8100' \
  opendoc-share:v1

sleep 2
docker ps --filter name=opendoc-share --format '{{.Status}}'
