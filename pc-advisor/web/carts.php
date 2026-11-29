<?php
require __DIR__ . '/inc/bootstrap.php';
$meta = require_meta();
$perfis = $meta['perfis'];
$labels = array('cpu'=>'Processador', 'gpu'=>'Placa de vídeo', 'motherboard'=>'Placa-mãe',
    'ram'=>'Memória RAM', 'case'=>'Gabinete', 'psu'=>'Fonte', 'ssd'=>'SSD');
$id = filter_input(INPUT_GET, 'id', FILTER_VALIDATE_INT);
$path = '/carts/' . (int)$id;
$error = '';
$cart = array();
if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    $action = post_str('action');
    if ($action === 'create') {
        list($ok, $payload) = api_call('POST', '/carts', array('name'=>post_str('name'),
            'budget'=>parse_money(post_str('budget')), 'profile'=>post_str('profile')));
        if ($ok) {
            header('Location: carts.php?id=' . (int)$payload['id']);
            exit;
        }
        $error = val($payload, 'erro', 'Falha ao criar carrinho.');
    } elseif ($id && in_array($action, array('save', 'complete'), true)) {
        $category = post_str('category');
        $part = post_str('part_id');
        $data = $action === 'complete' ? array('action'=>'complete') : array(
            'action'=>$part === '' ? 'remove' : 'add', 'category'=>$category, 'part_id'=>$part);
        list($ok, $payload) = api_call('POST', $path, $data);
        if ($ok && $action === 'save') {
            header('Location: carts.php?id=' . (int)$id);
            exit;
        }
        if ($ok) {
            $cart = $payload;
        } else {
            $error = val($payload, 'erro', 'Falha ao atualizar carrinho.');
        }
    }
}
list($listed, $listing) = api_call('GET', '/carts');
if (!$listed) { $error = val($listing, 'erro', 'Falha ao listar carrinhos.'); }
if ($id && !$cart) {
    list($ok, $payload) = api_call('GET', $path);
    if ($ok) { $cart = $payload; }
    elseif ($error === '') { $error = val($payload, 'erro', 'Carrinho indisponível.'); }
}
page_header('Carrinhos', 'carts.php', $meta);
?>
<h1>Carrinhos de montagem</h1>
<?php if ($error): ?><div class="alert error" role="alert"><?= h($error) ?></div><?php endif; ?>
<section class="card">
  <h2>Meus carrinhos</h2>
  <ul>
    <?php foreach (val($listing, 'carts', array()) as $entry): ?>
      <li><a href="carts.php?id=<?= (int)$entry['id'] ?>"<?= $id === $entry['id'] ? ' aria-current="page"' : '' ?>><?= h($entry['name']) ?></a>
      · <?= h(brl($entry['budget'])) ?></li>
    <?php endforeach; ?>
  </ul>
  <form method="post" class="form">
    <?= csrf_field() ?>
    <input type="hidden" name="action" value="create">
    <label>Nome do novo carrinho<input name="name" maxlength="80" required></label>
    <label>Orçamento em reais<input name="budget" inputmode="decimal" required></label>
    <label>Uso principal<select name="profile">
      <?php foreach ($perfis as $key => $label): ?>
        <option value="<?= h($key) ?>"><?= h($label) ?></option>
      <?php endforeach; ?>
    </select></label>
    <button type="submit">Criar carrinho</button>
  </form>
</section>
<?php if ($cart): ?>
<section class="card">
  <h2><?= h($cart['name']) ?></h2>
  <p>Fixado <strong><?= h(brl($cart['subtotal'])) ?></strong> · Restante <strong><?= h(brl($cart['remaining'])) ?></strong></p>
  <?php foreach ($cart['errors'] as $message): ?>
    <div class="alert error" role="alert"><?= h($message) ?></div>
  <?php endforeach; ?>
  <?php foreach ($cart['pending'] as $message): ?>
    <div class="alert warn"><?= h($message) ?></div>
  <?php endforeach; ?>
  <?php foreach ($labels as $category => $label): ?>
    <?php $selected = val($cart['selected'], $category, ''); ?>
    <form method="post" class="form">
      <?= csrf_field() ?>
      <input type="hidden" name="action" value="save">
      <input type="hidden" name="category" value="<?= h($category) ?>">
      <label><?= h($label) ?><select name="part_id">
        <option value="">Deixar sem peça fixada</option>
        <?php foreach (val($cart['options'], $category, array()) as $part): ?>
          <option value="<?= h($part['id']) ?>"<?= $selected === $part['id'] ? ' selected' : '' ?>><?= h($part['name'] . ' · ' . brl($part['price'])) ?></option>
        <?php endforeach; ?>
      </select></label>
      <button type="submit" class="secondary">Salvar seleção</button>
    </form>
  <?php endforeach; ?>
  <form method="post" class="form">
    <?= csrf_field() ?>
    <input type="hidden" name="action" value="complete">
    <button type="submit"<?= $cart['errors'] ? ' disabled' : '' ?>>Completar montagem</button>
  </form>
</section>
<?php if (isset($cart['result']['erro'])): ?>
  <div class="alert error" role="alert"><?= h($cart['result']['erro']) ?></div>
<?php elseif (isset($cart['result'])): ?>
  <h2>Montagem sugerida</h2>
  <?php render_result($cart['result'], $perfis); ?>
<?php endif; ?>
<?php endif; ?>
<?php page_footer(); ?>
