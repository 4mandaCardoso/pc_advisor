<?php
function page_header($title, $active, $meta = null) {
    $nav = array(
        'index.php'  => 'Montador',
        'pareto.php' => 'Opções (Pareto)',
        'carts.php'  => 'Carrinhos',
        'chat.php'   => 'Chat',
    );
    header('Content-Type: text/html; charset=utf-8');
    ?>
<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title><?= h($title) ?> · PC Advisor</title>
  <link rel="stylesheet" href="assets/style.css">
</head>
<body>
<header class="topbar">
  <div class="wrap">
    <a class="brand" href="index.php">🖥️ PC Advisor</a>
    <nav>
      <?php foreach ($nav as $file => $label): ?>
        <a href="<?= h($file) ?>"<?= $file === $active ? ' class="active" aria-current="page"' : '' ?>><?= h($label) ?></a>
      <?php endforeach; ?>
    </nav>
  </div>
</header>
<main class="wrap">
<?php if (is_array($meta) && !empty($meta['precos_de_exemplo'])): ?>
  <div class="alert warn">⚠️ Os preços exibidos são de <strong>exemplo</strong> (fictícios). Atualize os preços no servidor antes de confiar nos valores.</div>
<?php endif; ?>
<?php
}

function page_footer() {
    ?>
</main>
<footer class="wrap foot">
  As notas (0 a 100) são um <strong>índice relativo ao catálogo</strong>, não FPS. Preços são um retrato de uma data e mudam o tempo todo.
</footer>
</body>
</html>
<?php
}
