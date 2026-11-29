<?php
/** Escapa texto para HTML (use SEMPRE que imprimir dados vindos de fora). */
function h($s) {
    return htmlspecialchars((string)$s, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

/** 3450.5 -> "R$ 3.450,50" */
function brl($v) {
    return 'R$ ' . number_format((float)$v, 2, ',', '.');
}

/** Número com ponto decimal, seguro para atributos de SVG (independe de locale). */
function n($v) {
    return number_format((float)$v, 1, '.', '');
}

/** Valor -> porcentagem inteira (0 a 100) de $max. */
function pct($v, $max) {
    $max = (float)$max;
    if ($max <= 0) { return 0; }
    return (int)round(max(0, min(100, ((float)$v / $max) * 100)));
}

/** Aceita "6000", "6.000", "6.000,50", "R$ 6000". Retorna float ou null. */
function parse_money($text) {
    $t = trim(str_ireplace(array('R$', ' '), '', (string)$text));
    if ($t === '') { return null; }
    if (strpos($t, ',') !== false) {
        $t = str_replace('.', '', $t);
        $t = str_replace(',', '.', $t);
    } elseif (preg_match('/^\d{1,3}(\.\d{3})+$/', $t)) {
        $t = str_replace('.', '', $t);
    }
    return is_numeric($t) ? (float)$t : null;
}

function text_len($s) {
    return function_exists('mb_strlen') ? mb_strlen($s, 'UTF-8') : strlen($s);
}

function post_str($key, $default = '') {
    return (isset($_POST[$key]) && is_string($_POST[$key])) ? $_POST[$key] : $default;
}

function val($arr, $key, $default = null) {
    return (is_array($arr) && array_key_exists($key, $arr) && $arr[$key] !== null) ? $arr[$key] : $default;
}

function start_session_once() {
    if (session_status() === PHP_SESSION_NONE) {
        session_start();
    }
}

function csrf_token() {
    start_session_once();
    if (empty($_SESSION['csrf'])) {
        $_SESSION['csrf'] = bin2hex(random_bytes(16));
    }
    return $_SESSION['csrf'];
}

/** Interrompe se o formulário não trouxe o token da sessão (proteção contra CSRF). */
function csrf_check() {
    start_session_once();
    $sent = isset($_POST['csrf']) ? (string)$_POST['csrf'] : '';
    $real = isset($_SESSION['csrf']) ? (string)$_SESSION['csrf'] : '';
    if ($real === '' || !hash_equals($real, $sent)) {
        http_response_code(400);
        exit('Requisição inválida (token CSRF). Volte, recarregue a página e tente de novo.');
    }
}

function csrf_field() {
    return '<input type="hidden" name="csrf" value="' . h(csrf_token()) . '">';
}
