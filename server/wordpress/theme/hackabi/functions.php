<?php
/**
 * Hackabi theme setup.
 *
 * @package Hackabi
 */

add_action(
	'after_setup_theme',
	function () {
		add_theme_support( 'title-tag' );
		add_theme_support( 'post-thumbnails' );
		add_theme_support( 'custom-logo' );
		add_theme_support( 'html5', array( 'search-form', 'comment-form', 'comment-list', 'gallery', 'caption', 'style', 'script' ) );
		add_theme_support( 'responsive-embeds' );
		add_theme_support( 'align-wide' );

		register_nav_menus(
			array(
				'primary'         => __( 'Primary menu', 'hackabi' ),
				'footer_services' => __( 'Footer: services', 'hackabi' ),
				'footer_company'  => __( 'Footer: company', 'hackabi' ),
			)
		);
	}
);

add_action(
	'wp_enqueue_scripts',
	function () {
		wp_enqueue_style(
			'hackabi-fonts',
			'https://fonts.googleapis.com/css2?family=Zilla+Slab:wght@400;500;600;700&family=Source+Sans+3:wght@300;400;500;600;700&display=swap',
			array(),
			null
		);

		wp_enqueue_style( 'hackabi-style', get_stylesheet_uri(), array(), '2.0.0' );

		wp_enqueue_script( 'hackabi-nav', get_template_directory_uri() . '/assets/nav.js', array(), '2.0.0', true );
	}
);

/**
 * Add a scrolled class target and keep the admin bar spacing tidy.
 */
add_filter(
	'body_class',
	function ( $classes ) {
		$classes[] = 'hackabi';
		return $classes;
	}
);

/**
 * Sensible excerpt length.
 */
add_filter(
	'excerpt_length',
	function () {
		return 26;
	}
);

/**
 * Force the front page to use the full-width page template when set to a static page.
 */
add_filter(
	'template_include',
	function ( $template ) {
		return $template;
	}
);

/**
 * Remove the default WordPress emoticon script for a leaner page.
 */
add_action(
	'init',
	function () {
		remove_action( 'wp_head', 'print_emoji_detection_script', 7 );
		remove_action( 'wp_print_styles', 'print_emoji_styles' );
	}
);

/**
 * The theme already enqueues Zilla Slab + Source Sans 3; stop Elementor
 * printing its own Google Fonts URL (which requests every weight).
 */
add_filter( 'elementor/frontend/print_google_fonts', '__return_false' );
