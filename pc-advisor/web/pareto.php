<?php
require __DIR__ . '/inc/bootstrap.php';
$meta = require_meta();

$profile = 'gaming';
$data    = null;
$error   = null;

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    csrf_check();
    $profile = post_str('profile');
    if (!isset($meta['perfis'][$profile])) {
        $error = 'Tipo de uso inválido.';
        $profile = 'gaming';
    } else {
        list($ok, $resp) = api_call('POST', '/pareto', array('profile' => $profile));
        if (!$ok || empty($resp['ok'])) { $error = val($resp, 'erro', 'Não foi possível calcular a fronteira.'); }
        else { $data = $resp; }
    }
}

$titles = array('economica' => 'Econômica', 'equilibrada' => 'Equilibrada', 'maxima' => 'Máxima');
page_header('Opções (Pareto)', 'pareto.php', $meta);
?>
<h1>Opções sem orçamento definido</h1>
<p class="muted">A <strong>fronteira de Pareto</strong> reúne as montagens em que não existe outra mais barata e melhor ao mesmo tempo. Abaixo, 3 pontos dela: econômica, equilibrada e máxima.</p>

<form method="post" class="card form">
  <?= csrf_field() ?>
  <label>Uso principal
    <select name="profile">
      <?php foreach ($meta['perfis'] as $key => $label): ?>
        <option value="<?= h($key) ?>"<?= $profile === $key ? ' selected' : '' ?>><?= h($label) ?></option>
      <?php endforeach; ?>
    </select>
  </label>
  <button type="submit">Calcular fronteira</button>
</form>

<?php if ($error): ?><div class="alert error"><?= h($error) ?></div><?php endif; ?>
<?php if ($data): ?>
  <section class="card">
    <h2>Custo × nota (<?= h(val($meta['perfis'], $profile, $profile)) ?>)</h2>
    <?php svg_front(val($data, 'fronteira', array())); ?>
  </section>
  <?php foreach (val($data, 'opcoes', array()) as $key => $opt): ?>
    <details class="card">
      <summary><strong><?= h(val($titles, $key, $key)) ?></strong> — <?= h(brl(val($opt, 'custo_total_brl', 0))) ?> · nota <?= h(n(val($opt, 'nota_do_perfil_0_100', 0))) ?></summary>
      <?php render_result($opt, $meta['perfis']); ?>
    </details>
  <?php endforeach; ?>
<?php endif; ?>
<?php page_footer(); ?>
