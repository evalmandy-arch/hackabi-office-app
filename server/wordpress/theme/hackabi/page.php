<?php
/**
 * Page template.
 *
 * @package Hackabi
 */

get_header();

while ( have_posts() ) :
	the_post();

	$built_with_elementor = false;
	if ( class_exists( '\Elementor\Plugin' ) ) {
		$document = \Elementor\Plugin::$instance->documents->get( get_the_ID() );
		if ( $document ) {
			$built_with_elementor = $document->is_built_with_elementor();
		}
	}

	if ( ! $built_with_elementor ) {
		echo '<div class="ho-container" style="padding-top:72px;padding-bottom:72px;max-width:820px;">';
		the_title( '<h1>', '</h1>' );
	}

	the_content();

	if ( ! $built_with_elementor ) {
		echo '</div>';
	}

endwhile;

get_footer();
