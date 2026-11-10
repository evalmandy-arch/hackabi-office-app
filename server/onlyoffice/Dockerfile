# Home Office Document Server
#
# ONLYOFFICE's image, with its own marks and page titles replaced by Home
# Office's. The editor's JavaScript still calls itself ONLYOFFICE internally;
# nothing user-visible does.
#
# Build (arm64, matching the server):
#   docker build --platform linux/arm64 -t hackabi-onlyoffice:branded .
#
# The running server uses a locally committed image of the same files. Rebuild
# and retag this way after a Document Server update.
FROM onlyoffice/documentserver:latest

COPY brand-assets /tmp/ho-brand
COPY brand.sh /tmp/ho-brand.sh
RUN bash /tmp/ho-brand.sh
