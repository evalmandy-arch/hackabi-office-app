# Reproducible release entry points (T0.1).
# VERSION is the immutable release tag; cells must reference v$(VERSION), never latest.
VERSION ?= 0.1.0
PYTHON ?= python3

.PHONY: release verify test help

help:
	@echo "make release VERSION=x.y.z  - build assets + release-manifest.json (BUILD_IMAGE=1 also builds the image)"
	@echo "make verify                 - two clean builds, compare hashes"
	@echo "make test                   - unit tests for the release helpers"

release:
	bash scripts/release.sh $(VERSION)

verify:
	bash scripts/verify_reproducible.sh

test:
	$(PYTHON) -m unittest discover -s tests -v
