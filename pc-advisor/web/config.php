<?php
// Configuração da interface. Prioridade: config.local.php > variáveis de ambiente > padrões.
if (file_exists(__DIR__ . '/config.local.php')) {
    require __DIR__ . '/config.local.php';
}
if (!defined('API_URL'))     { define('API_URL', rtrim(getenv('PCADV_API_URL') ?: 'http://127.0.0.1:8000', '/')); }
if (!defined('API_TOKEN'))   { define('API_TOKEN', getenv('PCADV_API_TOKEN') ?: ''); }
if (!defined('API_TIMEOUT')) { define('API_TIMEOUT', 90); } // segundos
