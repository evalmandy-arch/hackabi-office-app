<?php
/**
 * Site header.
 *
 * @package Hackabi
 */
?>
<!doctype html>
<html <?php language_attributes(); ?>>
<head>
	<meta charset="<?php bloginfo( 'charset' ); ?>">
	<meta name="viewport" content="width=device-width, initial-scale=1">
	<meta name="theme-color" content="#071f3a">
	<link rel="preconnect" href="https://fonts.googleapis.com">
	<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
	<?php if ( is_front_page() ) : ?>
		<link rel="preload" as="image" href="<?php echo esc_url( get_template_directory_uri() . '/assets/img/hero-boardroom.jpg' ); ?>" fetchpriority="high">
	<?php endif; ?>
	<script>document.documentElement.classList.add('ho-anim');</script>
	<?php wp_head(); ?>
</head>
<body <?php body_class(); ?>>
<?php wp_body_open(); ?>

<header class="site-header" id="site-header">
	<div class="ho-container header-inner">
		<a class="brand" href="<?php echo esc_url( home_url( '/' ) ); ?>" aria-label="<?php echo esc_attr( get_bloginfo( 'name' ) ); ?> — home">
			<img src="<?php echo esc_url( get_template_directory_uri() . '/assets/img/logo.png' ); ?>" alt="<?php echo esc_attr( get_bloginfo( 'name' ) ); ?>" width="698" height="336">
		</a>

		<nav class="primary-nav" id="primary-nav" aria-label="<?php esc_attr_e( 'Primary', 'hackabi' ); ?>">
			<?php
			wp_nav_menu(
				array(
					'theme_location' => 'primary',
					'container'      => false,
					'menu_class'     => 'nav-list',
					'fallback_cb'    => false,
					'depth'          => 2,
				)
			);
			?>
		</nav>

		<div class="header-actions">
			<a class="ho-btn ho-btn--primary ho-btn--sm" href="<?php echo esc_url( home_url( '/contact/' ) ); ?>">Book a consultation</a>
			<button class="nav-toggle" type="button" aria-expanded="false" aria-controls="primary-nav" aria-label="<?php esc_attr_e( 'Open menu', 'hackabi' ); ?>">
				<span></span><span></span><span></span>
			</button>
		</div>
	</div>
</header>

<main class="site-main">
