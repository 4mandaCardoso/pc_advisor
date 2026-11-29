<?php
/**
 * Chama a API Python. Retorna array(bool $ok, array $dados).
 * Em qualquer falha, $dados['erro'] traz uma mensagem pronta para mostrar ao usuário.
 */
function api_call($method, $path, $data = null) {
    if (!function_exists('curl_init')) {
        return array(false, array('ok' => false,
            'erro' => 'A extensão cURL do PHP não está ativada (habilite extension=curl no php.ini).'));
    }
    $headers = array('Accept: application/json');
    if (API_TOKEN !== '') {
        $headers[] = 'X-API-Token: ' . API_TOKEN;
    }
    $opts = array(
        CURLOPT_URL            => API_URL . $path,
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_TIMEOUT        => API_TIMEOUT,
        CURLOPT_CUSTOMREQUEST  => $method,
    );
    if ($data !== null) {
        $headers[] = 'Content-Type: application/json';
        $opts[CURLOPT_POSTFIELDS] = json_encode($data, JSON_UNESCAPED_UNICODE);
    }
    $opts[CURLOPT_HTTPHEADER] = $headers;

    $ch = curl_init();
    curl_setopt_array($ch, $opts);
    $body   = curl_exec($ch);
    $err    = curl_error($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($body === false) {
        return array(false, array('ok' => false,
            'erro' => 'Não consegui falar com o servidor Python (' . $err . '). '
                    . 'Ele está rodando? No terminal do projeto: python -m src.api'));
    }
    $json = json_decode($body, true);
    if (!is_array($json)) {
        return array(false, array('ok' => false,
            'erro' => 'Resposta inválida do servidor Python (HTTP ' . $status . ').'));
    }
    return array(($status >= 200 && $status < 300), $json);
}

/** Busca metadados; se o servidor estiver fora do ar, mostra uma página de erro e encerra. */
function require_meta() {
    list($ok, $meta) = api_call('GET', '/meta');
    if (!$ok || empty($meta['perfis'])) {
        page_header('Servidor indisponível', '');
        echo '<div class="alert error"><strong>Não foi possível carregar os dados.</strong><br>'
           . h(val($meta, 'erro', 'Erro desconhecido.')) . '</div>';
        page_footer();
        exit;
    }
    return $meta;
}
