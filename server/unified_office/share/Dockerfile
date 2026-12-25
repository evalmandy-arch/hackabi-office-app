# SPDX-License-Identifier: Apache-2.0
# opendoc-share: Node gate in front of the pinned opendoc-relay binary.
# Built in CI from server/unified_office/share/app.mjs + the relay binary
# built from CasualOffice/opendoc @ 5ac261ce + all 37 host patches.
FROM node:22-bookworm-slim
ENV DEBIAN_FRONTEND=noninteractive
RUN useradd -r -u 10010 share && mkdir -p /var/lib/opendoc-rooms && chown -R share:share /var/lib/opendoc-rooms
WORKDIR /opt/opendoc-share
COPY opendoc-relay /usr/local/bin/opendoc-relay
COPY app.mjs .
RUN chown -R share:share /opt/opendoc-share && chmod 755 /usr/local/bin/opendoc-relay
USER share
VOLUME /var/lib/opendoc-rooms
EXPOSE 8100
CMD ["node", "app.mjs"]
