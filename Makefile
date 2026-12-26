# Reproducible release entry points (T0.1).
# VERSION is the immutable release tag; cells must reference v$(VERSION), never latest.
VERSION ?= 0.1.0
PYTHON ?= python3

.PHONY: release verify test local-verify collab-verify help

# Local gate environment: uv-managed Python 3.14 + a cached scratch bench.
HO_LOCAL_CACHE ?= $(HOME)/.cache/ho-verify
UV ?= $(HOME)/.local/bin/uv
LOCAL_VENV := $(HO_LOCAL_CACHE)/venv

help:
	@echo "make release VERSION=x.y.z  - build assets + release-manifest.json (BUILD_IMAGE=1 also builds the image)"
	@echo "make verify                 - two clean builds, compare hashes"
	@echo "make test                   - unit tests for the release helpers"
	@echo "make local-verify           - the T0.3 tenant gate on this machine (compose services)"
	@echo "make collab-verify          - the T0.4 collaboration gate (no services needed)"

# Same script and checks as the CI tenant-verify job; only the services differ
# (compose here, the job's service containers in CI).
local-verify:
	@command -v make >/dev/null && test -x $(UV) || { echo "make needs uv at $(UV) (install uv first)"; exit 1; }
	@test -x $(LOCAL_VENV)/bin/python || ($(UV) venv --seed --python 3.14 $(LOCAL_VENV) && $(UV) pip install --python $(LOCAL_VENV)/bin/python frappe-bench)
	PATH=$(LOCAL_VENV)/bin:$$PATH PYTHON=$(LOCAL_VENV)/bin/python \
	BENCH_DIR=$(HO_LOCAL_CACHE)/frappe-bench VERIFY_SERVICES=compose \
	bash scripts/ci/tenant_verify.sh

# Same script as the CI collab-verify job; needs node and python 3.14 only.
collab-verify:
	bash scripts/ci/collab_verify.sh

release:
	bash scripts/release.sh $(VERSION)

verify:
	bash scripts/verify_reproducible.sh

test:
	$(PYTHON) -m unittest discover -s tests -v
