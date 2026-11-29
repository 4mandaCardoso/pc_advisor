<?php
require __DIR__ . '/inc/bootstrap.php';
$meta = require_meta();

if (empty($_SESSION['chat_sid'])) { $_SESSION['chat_sid'] = bin2hex(random_bytes(12)); }
if (!isset($_SESSION['chat']) || !is_array($_SESSION['chat'])) { $_SESSION['chat'] = array(); }

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    $action = post_str('action');
    if ($action === 'reset') {
        api_call('POST', '/chat/reset', array('session_id' => $_SESSION['chat_sid']));
        $_SESSION['chat'] = array();
        $_SESSION['chat_sid'] = bin2hex(random_bytes(12));
    } elseif ($action === 'send') {
        $msg = trim(post_str('message'));
        if ($msg === '') {
            $_SESSION['flash'] = 'Digite uma mensagem.';
        } elseif (text_len($msg) > 2000) {
            $_SESSION['flash'] = 'Mensagem longa demais (máximo 2000 caracteres).';
        } else {
            list($ok, $d) = api_call('POST', '/chat', array('session_id' => $_SESSION['chat_sid'], 'message' => $msg));
            $_SESSION['chat'][] = array('role' => 'user', 'text' => $msg);
            if ($ok && isset($d['resposta'])) {
                $_SESSION['chat'][] = array(
                    'role'  => 'assistant',
                    'text'  => (string)$d['resposta'],
                    'alert' => val($d, 'alerta_valores_brl', array()),
                    'tools' => val($d, 'ferramentas', array()),
                );
            } else {
                $_SESSION['flash'] = val($d, 'erro', 'Erro desconhecido ao falar com o agente.');
            }
        }
    }
    $_SESSION['chat'] = array_slice($_SESSION['chat'], -40);
    header('Location: chat.php');   // padrão POST/Redirect/GET: evita reenvio ao atualizar a página
    exit;
}

$flash = isset($_SESSION['flash']) ? $_SESSION['flash'] : null;
unset($_SESSION['flash']);

page_header('Chat', 'chat.php', $meta);
?>
<h1>Chat com o agente</h1>

<?php if (empty($meta['chat_ativo'])): ?>
  <div class="alert warn">Confira se a API Python local está rodando.</div>
<?php else: ?>
  <p class="muted">Experimente “Monte um PC para jogar até R$ 6.000”. Você também pode pedir para comparar configurações ou listar peças.</p>

  <section class="chat card" aria-live="polite">
    <?php if (!$_SESSION['chat']): ?><p class="muted">Nenhuma mensagem ainda.</p><?php endif; ?>
    <?php foreach ($_SESSION['chat'] as $m): ?>
      <div class="msg <?= $m['role'] === 'user' ? 'user' : 'assistant' ?>">
        <span class="who"><?= $m['role'] === 'user' ? 'Você' : 'Agente' ?></span>
        <div class="bubble"><?= h($m['text']) ?></div>
        <?php if (!empty($m['alert'])): ?>
          <div class="alert warn">⚠️ Esta resposta citou valores em R$ que não vieram das ferramentas de cálculo (<?= h(implode(', ', array_map('brl', $m['alert']))) ?>). Desconfie deles.</div>
        <?php endif; ?>
        <?php if (!empty($m['tools'])): ?><small class="muted">ferramentas usadas: <?= h(implode(', ', $m['tools'])) ?></small><?php endif; ?>
      </div>
    <?php endforeach; ?>
  </section>

  <?php if ($flash): ?><div class="alert error"><?= h($flash) ?></div><?php endif; ?>

  <form method="post" class="card form chat-form">
    <?= csrf_field() ?>
    <input type="hidden" name="action" value="send">
    <label>Sua mensagem
      <textarea name="message" rows="3" maxlength="2000" required></textarea>
    </label>
    <button type="submit">Enviar</button>
  </form>
  <form method="post">
    <?= csrf_field() ?>
    <input type="hidden" name="action" value="reset">
    <button type="submit" class="secondary">Nova conversa</button>
  </form>
<?php endif; ?>
<?php page_footer(); ?>
