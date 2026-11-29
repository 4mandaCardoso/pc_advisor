<?php
// Cabeçalhos de segurança: sem scripts, estilos só do próprio site, formulários só para o próprio site.
header("Content-Security-Policy: default-src 'none'; style-src 'self'; img-src 'self' data:; "
     . "form-action 'self'; base-uri 'none'; frame-ancestors 'none'");
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: no-referrer');

require_once __DIR__ . '/../config.php';
require_once __DIR__ . '/helpers.php';
require_once __DIR__ . '/api.php';
require_once __DIR__ . '/layout.php';
require_once __DIR__ . '/components.php';
start_session_once();
