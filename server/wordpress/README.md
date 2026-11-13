# hackabi.com — WordPress site

The marketing site for Hackabi runs as its own Docker Compose project (`wordpress`)
on the Mandy1 server and is published by the existing Traefik proxy.

## What runs

| Service | Image | Purpose |
| --- | --- | --- |
| `wordpress-wordpress-1` | `wordpress:php8.3-apache` | WordPress 7.1 + Elementor 4.4 |
| `wordpress-db-1` | `mariadb:11.8` | Database (alias `wpdb` on the compose network) |

Both live on the external network `frappe_default`, which is how Traefik reaches
the site and how WordPress reaches the in-house mail server (`suite-mail`).

## Domain and certificates

Traefik labels in `docker-compose.yml`:

- `hackabi.com` → the WordPress container (Let's Encrypt via `main-resolver`).
- `www.hackabi.com` → permanent redirect to the apex domain.

DNS: `hackabi.com` and `www.hackabi.com` A records point at the server.

## Theme and content

- Theme: `theme/hackabi` (custom, standalone). Hello Elementor stays installed but inactive.
- Brand imagery lives in `theme/hackabi/assets/img/` — the original `Hbb.png` wordmark
  (`logo.png`), a 512px icon (`icon-512.png`, also the WordPress site icon), and
  Unsplash photography used across pages (heroes, cards, collage, CTA band).
- Headings use Zilla Slab, body uses Source Sans 3. Elementor's own Google Fonts
  enqueue is disabled (`elementor/frontend/print_google_fonts`); the theme enqueues
  exactly the weights it needs.
- Animations are CSS + a small IntersectionObserver reveal in `assets/nav.js`
  (fade-and-rise, `prefers-reduced-motion` safe; content shows without JS).
- Pages are Elementor containers generated from `content/build_site.py`.
- `content/build-pages.php` creates/updates pages, menus, the contact form and the front page.
- `content/mu-plugins/hackabi-mail.php` sends WordPress mail through Stalwart.
- `content/mu-plugins/hackabi-seo.php` adds page descriptions and Open Graph tags.

To regenerate page JSON after editing `build_site.py`:

```bash
python server/wordpress/content/build_site.py
```

Then rebuild on the server (see below).

## Rebuilding the site on the server

```bash
# from the workstation, in the repo root
scp -r server/wordpress/theme/hackabi      ubuntu@SERVER:/tmp/hackabi-theme
scp -r server/wordpress/content            ubuntu@SERVER:/tmp/hackabi-content
ssh ubuntu@SERVER 'sudo -n bash /tmp/wp-build.sh'
```

`/tmp/wp-build.sh` copies the theme and build files into the container, runs
`build-pages.php`, flushes permalinks and the Elementor cache.

## WordPress mail

Contact form submissions are sent by `website@hackabi.com` through the Stalwart
mail server and delivered to `hello@hackabi.com` (a catch-all on the domain that
lands in `admin@hackabi.com`).

- SMTP: `mail.hackabi.com:587`, STARTTLS, authenticated.
- Credentials: `/root/wordpress/mail-credentials.txt` on the server (mode 600).
- Constants are defined in `wp-config.php` (`HACKABI_SMTP_*`) so the password is
  never inside the web root. The compose file reads them from `.env`
  (`WP_MAIL_PASSWORD`) when a container is recreated from scratch.
- Every enquiry is also stored in WordPress under **Flamingo → Inbound Messages**,
  so nothing is lost if mail delivery fails.

## wp-cli

`/root/wordpress/wp.sh` (symlinked as `/usr/local/bin/wpx`) runs wp-cli in a
throwaway `wordpress:cli` container with the database environment set.

```bash
wpx plugin list
wpx post list --post_type=page
wpx elementor flush-css
```
