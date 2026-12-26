# opendoc-share: HTTP/WS proxy in front of the pinned per-document opendoc-relay.
# The image bundles the relay binary (pinned); the journal directory is a volume.
FROM node:22-bookworm-slim
ENV DEBIAN_FRONTEND=noninteractive
RUN useradd -r -u 10010 share && mkdir -p /var/lib/opendoc-rooms && chown -R share:share /var/lib/opendoc-rooms
WORKDIR /opt/opendoc-share
COPY opendoc-relay /usr/local/bin/opendoc-relay
COPY app.mjs atomic.mjs ./
COPY lib ./lib
RUN chown -R share:share /opt/opendoc-share && chmod 755 /usr/local/bin/opendoc-relay
USER share
VOLUME /var/lib/opendoc-rooms
EXPOSE 8100
CMD ["node", "app.mjs"]
