<?php
/**
 * Site footer.
 *
 * @package Hackabi
 */
?>
</main>

<footer class="site-footer">
	<div class="ho-container">
		<div class="footer-grid">
			<div class="footer-brand">
				<span class="footer-logo-plate">
					<img src="<?php echo esc_url( get_template_directory_uri() . '/assets/img/logo.png' ); ?>" alt="<?php echo esc_attr( get_bloginfo( 'name' ) ); ?>" width="698" height="336" loading="lazy">
				</span>
				<p>We help founders turn ideas into profitable businesses, and help established organisations scale with sharper operations, better technology and clear strategy.</p>
				<p class="footer-slogan">Every step forward!</p>
			</div>

			<div>
				<h4>Services</h4>
				<?php
				wp_nav_menu(
					array(
						'theme_location' => 'footer_services',
						'container'      => false,
						'menu_class'     => '',
						'fallback_cb'    => false,
						'depth'          => 1,
					)
				);
				?>
			</div>

			<div>
				<h4>Company</h4>
				<?php
				wp_nav_menu(
					array(
						'theme_location' => 'footer_company',
						'container'      => false,
						'menu_class'     => '',
						'fallback_cb'    => false,
						'depth'          => 1,
					)
				);
				?>
			</div>

			<div class="footer-contact">
				<h4>Start a conversation</h4>
				<a href="mailto:hello@hackabi.com">hello@hackabi.com</a>
				<p>Working across Africa and beyond.</p>
				<a class="ho-btn ho-btn--primary ho-btn--sm" href="<?php echo esc_url( home_url( '/contact/' ) ); ?>">Book a consultation</a>
			</div>
		</div>

		<div class="footer-bottom">
			<span>&copy; <?php echo esc_html( gmdate( 'Y' ) ); ?> Hackabi. All rights reserved.</span>
			<span>Vision &middot; Strategy &middot; Excellence</span>
		</div>
	</div>
</footer>

<?php wp_footer(); ?>
</body>
</html>
