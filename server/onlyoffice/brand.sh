#!/bin/bash
# Replace ONLYOFFICE's own marks and titles with Home Office ones, inside an
# existing Document Server tree. Run as root in the image (Dockerfile) or in a
# running container:
#
#   docker cp brand-assets frappe-onlyoffice-1:/tmp/ho-brand
#   docker cp brand.sh frappe-onlyoffice-1:/tmp/ho-brand.sh
#   docker exec frappe-onlyoffice-1 bash /tmp/ho-brand.sh
#
# Idempotent: it only overwrites files that are already part of the document
# server, and regenerates the pre-compressed sibling nginx serves when
# gzip_static is on.
set -euo pipefail

WEBAPPS="${1:-/var/www/onlyoffice/documentserver/web-apps}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -n "${HO_BRAND_ASSETS:-}" ]; then
	ASSETS="$HO_BRAND_ASSETS"
elif [ -d "$HERE/brand-assets" ]; then
	ASSETS="$HERE/brand-assets"
else
	ASSETS="/tmp/ho-brand"
fi
APPS="$WEBAPPS/apps"
COMMON="$APPS/common/main/resources/img"
EMBED="$APPS/common/embed/resources/img"

white="$ASSETS/wordmark-white.svg"
navy="$ASSETS/wordmark-navy.svg"
mark="$ASSETS/mark.svg"

copy_svg() {
	local source="$1"
	local target="$2"
	[ -d "$(dirname "$target")" ] || return 0
	cp "$source" "$target"
	if [ -f "$target.gz" ]; then
		gzip -9 -n -c "$target" > "$target.gz"
	fi
}

# Desktop editor header and dialogs.
copy_svg "$white" "$COMMON/header/header-logo_s.svg"
copy_svg "$navy" "$COMMON/header/dark-logo_s.svg"
copy_svg "$navy" "$COMMON/about/logo_s.svg"
copy_svg "$white" "$COMMON/about/logo-white_s.svg"
copy_svg "$navy" "$EMBED/logo.svg"

# Phone editor navigation bar: the compact colour mark, which is legible in
# the 100x20 logo slot and needs no plate behind it.
for app in documenteditor spreadsheeteditor presentationeditor pdfeditor visioeditor; do
	dir="$APPS/$app/mobile/resources/img"
	[ -d "$dir/header" ] || continue
	copy_svg "$mark" "$dir/header/logo-ios.svg"
	copy_svg "$mark" "$dir/header/logo-android.svg"
	copy_svg "$mark" "$dir/header/header-logo-ios.svg"
	copy_svg "$mark" "$dir/header/header-logo-android.svg"
	copy_svg "$navy" "$dir/about/logo_s.svg"
	copy_svg "$white" "$dir/about/logo-white_s.svg"
	copy_svg "$navy" "$dir/about/logo-new.svg"
	copy_svg "$white" "$dir/about/logo-new-white.svg"
done

# Titles are the last ONLYOFFICE words still served from the document server.
for page in "$APPS"/*/main/index.html "$APPS"/*/mobile/index.html "$APPS"/*/mobile/index_loader.html; do
	[ -f "$page" ] || continue
	sed -i -E 's#<title>[^<]*ONLYOFFICE[^<]*</title>#<title>Home Office</title>#g' "$page"
	if [ -f "$page.gz" ]; then
		gzip -9 -n -c "$page" > "$page.gz"
	fi
done

echo "Home Office branding applied to $WEBAPPS"
