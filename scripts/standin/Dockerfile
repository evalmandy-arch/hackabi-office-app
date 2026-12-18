# TEST ONLY — clearly labelled stand-in for the private base image.
# NEVER PUBLISH. This image exists so T0.1's Dockerfile pipeline can be built,
# timed and verified where ghcr.io/evalmandy-arch/hackabi-suite-base:v3 cannot
# be pulled. It supplies the paths the production Dockerfile and check.py
# require, plus a fake bench CLI (bench.sh) that does not run Frappe.
FROM python:3.14-slim-bookworm
LABEL org.opencontainers.image.description="TEST-ONLY stand-in base for T0.1 pipeline verification; not a production image"

RUN apt-get update && apt-get install -y --no-install-recommends \
      git ca-certificates nginx-light procps \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -u 1000 -m frappe \
 && mkdir -p /home/frappe/frappe-bench/env/bin \
             /home/frappe/frappe-bench/env/lib \
             /home/frappe/frappe-bench/apps \
             /home/frappe/frappe-bench/sites \
             /home/frappe/frappe-bench/assets \
             /home/frappe/frappe-bench/apps/gameplan/gameplan/www \
             /etc/nginx/conf.d /templates/nginx \
 && ln -s "$(command -v python)" /home/frappe/frappe-bench/env/bin/python \
 && ln -s "$(command -v pip)" /home/frappe/frappe-bench/env/bin/pip \
 && printf 'server { listen 80;\n\tlocation /assets { try_files $uri =404; }\n}\n' > /etc/nginx/conf.d/frappe.conf \
 && printf '<html><head></head><body>stand-in Teams page</body></html>\n' > /home/frappe/frappe-bench/apps/gameplan/gameplan/www/g.html \
 && chown -R frappe:0 /home/frappe/frappe-bench /usr/local/lib/python3.14/site-packages

# TEST-ONLY import stubs: check.py imports raven, which needs frappe.model,
# frappe.utils and werkzeug. None exist in this stripped base.
COPY stubs/ /usr/local/lib/python3.14/site-packages/

COPY bench.sh /usr/local/bin/bench
RUN chmod 755 /usr/local/bin/bench
USER frappe
WORKDIR /home/frappe/frappe-bench
