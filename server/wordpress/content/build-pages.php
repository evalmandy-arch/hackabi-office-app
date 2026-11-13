<?php
/**
 * Build the Hackabi site: pages, Elementor data, menus and contact form.
 * Run inside the WordPress container with wp-cli:
 *   wp eval-file /var/www/html/wp-content/hackabi-build/build-pages.php
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

$dir = __DIR__;
$manifest = json_decode( file_get_contents( $dir . '/pages.json' ), true );

if ( ! $manifest || empty( $manifest['pages'] ) ) {
	WP_CLI::error( 'pages.json missing or invalid' );
}

/* -------------------------------------------------------------------------
 * Pages
 * ---------------------------------------------------------------------- */
$ids = array();

foreach ( $manifest['pages'] as $page ) {
	$existing = get_page_by_path( $page['slug'], OBJECT, 'page' );

	$postarr = array(
		'post_title'   => $page['title'],
		'post_name'    => $page['slug'],
		'post_type'    => 'page',
		'post_status'  => 'publish',
		'post_content' => '',
	);

	if ( $existing ) {
		$postarr['ID'] = $existing->ID;
		$id = wp_update_post( $postarr, true );
	} else {
		$id = wp_insert_post( $postarr, true );
	}

	if ( is_wp_error( $id ) ) {
		WP_CLI::warning( 'Failed to create ' . $page['key'] . ': ' . $id->get_error_message() );
		continue;
	}

	$ids[ $page['key'] ] = $id;

	$json = file_get_contents( $dir . '/pages/' . $page['key'] . '.json' );

	// Contact page form shortcode is injected after the CF7 form is created.
	if ( 'contact' === $page['key'] ) {
		$form_id = hackabi_ensure_form();
		$json = str_replace( '%%CF7%%', '[contact-form-7 id=' . $form_id . ']', $json );
	}

	update_post_meta( $id, '_elementor_data', wp_slash( $json ) );
	update_post_meta( $id, '_elementor_edit_mode', 'builder' );
	update_post_meta( $id, '_elementor_template_type', 'wp-page' );
	update_post_meta( $id, '_elementor_version', '4.4.0' );
	update_post_meta( $id, '_wp_page_template', 'default' );
	update_post_meta( $id, '_hackabi_key', $page['key'] );

	// Make sure Elementor rebuilds its generated CSS for this page.
	delete_post_meta( $id, '_elementor_css' );

	WP_CLI::log( sprintf( 'page %-24s id=%d', $page['key'], $id ) );
}

/* -------------------------------------------------------------------------
 * Front page
 * ---------------------------------------------------------------------- */
if ( isset( $ids['home'] ) ) {
	update_option( 'show_on_front', 'page' );
	update_option( 'page_on_front', $ids['home'] );
	update_option( 'page_for_posts', 0 );
}

/* -------------------------------------------------------------------------
 * Menus
 * ---------------------------------------------------------------------- */
$locations = get_theme_mod( 'nav_menu_locations', array() );

foreach ( $manifest['menus'] as $location => $items ) {
	$menu_name = 'Hackabi ' . ucwords( str_replace( '_', ' ', $location ) );
	$menu = wp_get_nav_menu_object( $menu_name );

	if ( $menu ) {
		wp_delete_nav_menu( $menu->term_id );
	}

	$menu_id = wp_create_nav_menu( $menu_name );
	if ( is_wp_error( $menu_id ) ) {
		WP_CLI::warning( 'Menu failed: ' . $menu_name );
		continue;
	}

	foreach ( $items as $item ) {
		$parent_id = 0;

		if ( isset( $item['key'] ) && isset( $ids[ $item['key'] ] ) ) {
			$parent_id = wp_update_nav_menu_item( $menu_id, 0, array(
				'menu-item-title'     => $item['title'],
				'menu-item-object'    => 'page',
				'menu-item-object-id' => $ids[ $item['key'] ],
				'menu-item-type'      => 'post_type',
				'menu-item-status'    => 'publish',
			) );
		}

		if ( ! empty( $item['children'] ) ) {
			foreach ( $item['children'] as $child ) {
				if ( ! isset( $ids[ $child['key'] ] ) ) {
					continue;
				}
				wp_update_nav_menu_item( $menu_id, 0, array(
					'menu-item-title'     => $child['title'],
					'menu-item-object'    => 'page',
					'menu-item-object-id' => $ids[ $child['key'] ],
					'menu-item-type'      => 'post_type',
					'menu-item-status'    => 'publish',
					'menu-item-parent-id' => $parent_id,
				) );
			}
		}
	}

	$locations[ $location ] = $menu_id;
}

set_theme_mod( 'nav_menu_locations', $locations );

/* -------------------------------------------------------------------------
 * Clean up WordPress starter content
 * ---------------------------------------------------------------------- */
$sample = get_page_by_path( 'sample-page' );
if ( $sample ) {
	wp_delete_post( $sample->ID, true );
}

$hello = get_page_by_path( 'hello-world', OBJECT, 'post' );
if ( $hello ) {
	wp_delete_post( $hello->ID, true );
}

/* -------------------------------------------------------------------------
 * Site identity
 * ---------------------------------------------------------------------- */
update_option( 'blogname', 'Hackabi' );
update_option( 'blogdescription', 'Vision Strategy Excellence, Every Step Forward!' );

/* -------------------------------------------------------------------------
 * Permalinks and Elementor cache
 * ---------------------------------------------------------------------- */
flush_rewrite_rules( false );

if ( class_exists( '\Elementor\Plugin' ) ) {
	try {
		\Elementor\Plugin::$instance->files_manager->clear_cache();
	} catch ( \Throwable $e ) {
		WP_CLI::warning( 'Elementor cache clear: ' . $e->getMessage() );
	}
}

WP_CLI::success( 'Hackabi site built.' );

/* -------------------------------------------------------------------------
 * Contact form helper (declared last so it is available above).
 * ---------------------------------------------------------------------- */
function hackabi_ensure_form() {
	$existing = get_posts( array(
		'post_type'      => 'wpcf7_contact_form',
		'post_status'    => 'any',
		'posts_per_page' => 1,
		'title'          => 'Hackabi contact form',
	) );

	if ( $existing ) {
		return $existing[0]->ID;
	}

	$form_id = wp_insert_post( array(
		'post_type'   => 'wpcf7_contact_form',
		'post_title'  => 'Hackabi contact form',
		'post_status' => 'publish',
	) );

	if ( is_wp_error( $form_id ) ) {
		WP_CLI::error( 'Could not create contact form: ' . $form_id->get_error_message() );
	}

	$form = <<<'FORM'
<div class="ho-form-grid">
<p><label>Your name<br />
    [text* your-name autocomplete:name placeholder "Full name"]</label></p>
<p><label>Work email<br />
    [email* your-email autocomplete:email placeholder "you@company.com"]</label></p>
</div>
<p><label>Organisation<br />
    [text your-org placeholder "Company or project"]</label></p>
<p><label>What can we help with?<br />
    [select service include_blank "IT consulting" "Operations consulting" "Management consulting" "Training" "Something else"]</label></p>
<p><label>Tell us about your goal<br />
    [textarea* your-message placeholder "A few lines is enough."]</label></p>
<p>[submit "Send message"]</p>
FORM;

	update_post_meta( $form_id, '_form', $form );
	update_post_meta( $form_id, '_mail', array(
		'subject'            => 'New enquiry from [your-name] — hackabi.com',
		'sender'             => 'Hackabi <noreply@hackabi.com>',
		'body'               => "Name: [your-name]\nEmail: [your-email]\nOrganisation: [your-org]\nService: [service]\n\n[your-message]\n\n--\nSent from hackabi.com",
		'recipient'          => 'hello@hackabi.com',
		'additional_headers' => 'Reply-To: [your-name] <[your-email]>',
		'attachments'        => '',
		'use_html'           => 0,
		'exclude_blank'      => 1,
	) );
	update_post_meta( $form_id, '_mail_2', array( 'active' => false ) );
	update_post_meta( $form_id, '_messages', array(
		'mail_sent_ok'         => 'Thank you — your message is with us. We reply within one business day.',
		'mail_sent_ng'         => 'Something went wrong. Please email hello@hackabi.com directly.',
		'validation_error'     => 'Please check the highlighted fields and try again.',
		'spam'                 => 'There was an error sending your message. Please try again later.',
		'accept_terms'         => 'Please accept the terms before sending.',
		'invalid_required'     => 'Please fill in the required field.',
		'invalid_too_long'     => 'This field is too long.',
		'invalid_too_short'    => 'This field is too short.',
		'upload_failed'        => 'There was an error uploading the file.',
		'upload_file_type_invalid' => 'This file type is not allowed.',
		'upload_file_too_large'    => 'This file is too large.',
		'upload_failed_php_error'  => 'There was an error uploading the file.',
	) );
	update_post_meta( $form_id, '_additional_settings', "flamingo_subject: \"Enquiry from [your-name] — [service]\"\nflamingo_name: \"[your-name]\"\nflamingo_email: \"[your-email]\"\n" );
	update_post_meta( $form_id, '_locale', 'en_US' );

	return $form_id;
}
