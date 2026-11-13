<?php
/**
 * Plugin Name: Hackabi Mail
 * Description: Delivers WordPress and Contact Form 7 mail through the in-house Stalwart SMTP service.
 * Version: 1.0.0
 *
 * @package Hackabi
 */

defined( 'ABSPATH' ) || exit;

/**
 * Point PHPMailer at the local Stalwart listener.
 *
 * Credentials live in wp-config.php as HACKABI_SMTP_* constants so they are
 * never stored inside the web root.
 */
add_action(
	'phpmailer_init',
	static function ( $phpmailer ) {
		if ( ! defined( 'HACKABI_SMTP_HOST' ) || ! HACKABI_SMTP_HOST ) {
			return;
		}

		$phpmailer->isSMTP();
		$phpmailer->Host = HACKABI_SMTP_HOST;
		$phpmailer->Port = defined( 'HACKABI_SMTP_PORT' ) ? (int) HACKABI_SMTP_PORT : 587;

		$secure = defined( 'HACKABI_SMTP_SECURE' ) ? HACKABI_SMTP_SECURE : 'tls';

		$phpmailer->SMTPSecure  = $secure;
		$phpmailer->SMTPAutoTLS = ( 'none' !== $secure );
		$phpmailer->Timeout     = 20;
		$phpmailer->CharSet     = 'UTF-8';

		$phpmailer->SMTPAuth = defined( 'HACKABI_SMTP_USER' ) && HACKABI_SMTP_USER;
		if ( $phpmailer->SMTPAuth ) {
			$phpmailer->Username = HACKABI_SMTP_USER;
			$phpmailer->Password = defined( 'HACKABI_SMTP_PASS' ) ? HACKABI_SMTP_PASS : '';
		}
	}
);

/**
 * Default sender identity for mail that does not set its own From header.
 */
add_filter(
	'wp_mail_from',
	static function ( $email ) {
		return defined( 'HACKABI_MAIL_FROM' ) ? HACKABI_MAIL_FROM : $email;
	}
);

add_filter(
	'wp_mail_from_name',
	static function ( $name ) {
		return 'Hackabi';
	}
);

/**
 * Keep a record of delivery problems so they are diagnosable from the log.
 */
add_action(
	'wp_mail_failed',
	static function ( $error ) {
		if ( is_wp_error( $error ) ) {
			error_log( '[hackabi-mail] ' . $error->get_error_message() );
		}
	}
);
