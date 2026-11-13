<?php
/**
 * Fallback template.
 *
 * @package Hackabi
 */

get_header();
?>

<div class="ho-container" style="padding-top:72px;padding-bottom:72px;max-width:820px;">
	<?php if ( have_posts() ) : ?>
		<?php while ( have_posts() ) : the_post(); ?>
			<article <?php post_class(); ?>>
				<h1><?php the_title(); ?></h1>
				<div class="entry-content"><?php the_content(); ?></div>
			</article>
		<?php endwhile; ?>
	<?php else : ?>
		<h1>Nothing found</h1>
		<p>Try another page or return to the <a href="<?php echo esc_url( home_url( '/' ) ); ?>">home page</a>.</p>
	<?php endif; ?>
</div>

<?php get_footer(); ?>
