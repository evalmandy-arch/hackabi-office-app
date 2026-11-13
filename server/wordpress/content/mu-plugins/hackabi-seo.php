<?php
/**
 * Plugin Name: Hackabi SEO
 * Description: Page descriptions, canonical URLs and Open Graph tags for the Hackabi site.
 * Version: 1.0.0
 *
 * @package Hackabi
 */

defined( 'ABSPATH' ) || exit;

/**
 * Short, human descriptions keyed by page slug.
 *
 * @return array<string, string>
 */
function hackabi_page_descriptions() {
	return array(
		'home'                   => 'Hackabi is a consulting firm for founders and leadership teams: IT, operations and management consulting from first idea to profitable scale.',
		'about'                  => 'Hackabi is a consulting firm with three connected practices — IT, Operations and Management Consulting — built for the whole business journey.',
		'services'               => 'IT, operations and management consulting from one team. Hackabi helps startups and established organisations build, fix and scale with discipline.',
		'it-consulting'          => 'Technology strategy, system selection, data and security advisory. Hackabi makes technology carry the business instead of slowing it down.',
		'operations-consulting'  => 'Operating models, process redesign, operational audits and efficiency programmes. Hackabi takes the friction out of growth.',
		'management-consulting'  => 'Strategy, business planning, organisation design and performance management. Hackabi helps leadership teams choose and execute.',
		'startups'               => 'From ideation to planning, funding and profitability. Hackabi works alongside founders to test the idea, build the numbers and raise with confidence.',
		'business'               => 'Scaling, operational audits and efficiency for established organisations. Hackabi finds the leaks, fixes what matters and builds the discipline to grow.',
		'training'               => 'Practical in-house, virtual and blended training in strategy, project management, operations excellence, data and financial literacy.',
		'contact'                => 'Tell Hackabi about your goal. A short conversation is usually enough to see whether we are the right consulting partner.',
	);
}

/**
 * The description for the current request.
 */
function hackabi_current_description() {
	if ( is_front_page() ) {
		$slug = 'home';
	} elseif ( is_page() ) {
		$slug = get_post_field( 'post_name', get_queried_object_id() );
	} else {
		$slug = '';
	}

	$map = hackabi_page_descriptions();

	if ( isset( $map[ $slug ] ) ) {
		return $map[ $slug ];
	}

	return get_bloginfo( 'description' );
}

add_action(
	'wp_head',
	static function () {
		if ( is_404() ) {
			return;
		}

		$description = hackabi_current_description();
		$title       = wp_get_document_title();
		$url         = is_front_page() ? home_url( '/' ) : get_permalink();

		if ( $description ) {
			printf( '<meta name="description" content="%s">' . "\n", esc_attr( $description ) );
		}

		printf( '<meta property="og:site_name" content="%s">' . "\n", esc_attr( get_bloginfo( 'name' ) ) );
		printf( '<meta property="og:type" content="website">' . "\n" );
		printf( '<meta property="og:title" content="%s">' . "\n", esc_attr( $title ) );
		printf( '<meta property="og:description" content="%s">' . "\n", esc_attr( $description ) );
		printf( '<meta property="og:url" content="%s">' . "\n", esc_url( $url ) );
		printf( '<meta name="twitter:card" content="summary_large_image">' . "\n" );
	},
	2
);

/**
 * Keep the front page out of the "page" schema noise and set a clean title.
 */
add_filter(
	'document_title_parts',
	static function ( $parts ) {
		if ( is_front_page() ) {
			$parts['title'] = 'Hackabi — Consulting for every step forward';
			unset( $parts['tagline'] );
		}
		return $parts;
	}
);
