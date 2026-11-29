<?php
require __DIR__ . '/inc/bootstrap.php';
$meta = require_meta();

$form   = array('budget' => '6000', 'profile' => 'gaming', 'method' => 'genetic', 'cautious' => false);
$result = null;
$error  = null;

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    $form['budget']   = trim(post_str('budget'));
    $form['profile']  = post_str('profile');
    $form['method']   = post_str('method', 'genetic');
    $form['cautious'] = isset($_POST['cautious']);

    $budget = parse_money($form['budget']);
    if ($budget === null || $budget <= 0 || $budget > 1000000) {
        $error = 'Informe um orçamento válido em reais (ex.: 6000 ou 6.000,00).';
    } elseif (!isset($meta['perfis'][$form['profile']])) {
        $error = 'Tipo de uso inválido.';
    } elseif (!in_array($form['method'], $meta['metodos'], true)) {
        $error = 'Algoritmo inválido.';
    } else {
        list($ok, $data) = api_call('POST', '/build', array(
            'budget'   => $budget,
            'profile'  => $form['profile'],
            'method'   => $form['method'],
            'cautious' => $form['cautious'],
        ));
        if (!$ok || empty($data['ok'])) {
            $error = val($data, 'erro', 'Não foi possível montar o PC.');
        } else {
            $result = $data;
        }
    }
}

page_header('Montador', 'index.php', $meta);
?>
<h1>Montador de PC</h1>
<p class="muted">Escolha o orçamento e o uso. O motor escolhe peças compatíveis dentro do orçamento e estima o desempenho com um modelo treinado nos dados.
Catálogo: <?= h($meta['n_pecas']) ?> peças · montagem completa mais barata: <?= h(brl($meta['custo_minimo_brl'])) ?>.</p>

<form method="post" class="card form" autocomplete="off">
  <?= csrf_field() ?>
  <label>Orçamento (R$)
    <input type="text" name="budget" inputmode="decimal" value="<?= h($form['budget']) ?>" required>
  </label>
  <label>Uso principal
    <select name="profile">
      <?php foreach ($meta['perfis'] as $key => $label): ?>
        <option value="<?= h($key) ?>"<?= $form['profile'] === $key ? ' selected' : '' ?>><?= h($label) ?></option>
      <?php endforeach; ?>
    </select>
  </label>
  <label>Algoritmo de busca
    <select name="method">
      <?php foreach ($meta['metodos'] as $m): ?>
        <option value="<?= h($m) ?>"<?= $form['method'] === $m ? ' selected' : '' ?>><?= h($m) ?></option>
      <?php endforeach; ?>
    </select>
  </label>
  <label class="check">
    <input type="checkbox" name="cautious" value="1"<?= $form['cautious'] ? ' checked' : '' ?>>
    Evitar risco (priorizar o pior cenário da nota; a nota prevista tem incerteza)
  </label>
  <button type="submit">Montar PC</button>
</form>

<?php if ($error): ?><div class="alert error"><?= h($error) ?></div><?php endif; ?>
<?php if ($result): ?><?php render_result($result, $meta['perfis']); ?><?php endif; ?>
<?php page_footer(); ?>
