<?php
/** Barra de nota (elemento <meter>, sem JavaScript e sem estilos inline). */
function meter_row($label, $value, $max, $text) {
    ?>
    <div class="meter-row">
      <span class="meter-label"><?= h($label) ?></span>
      <meter min="0" max="<?= h($max) ?>" value="<?= h(max(0, min((float)$max, (float)$value))) ?>"></meter>
      <span class="meter-text"><?= h($text) ?></span>
    </div>
    <?php
}

/** Tabela de peças de uma montagem. */
function render_parts_table($pecas) {
    ?>
    <div class="table-wrap">
    <table>
      <thead><tr><th>Categoria</th><th>Peça</th><th>Faixa</th><th class="num">Preço</th><th>Fonte do preço</th><th>Desempenho</th></tr></thead>
      <tbody>
      <?php foreach ($pecas as $p): ?>
        <tr>
          <td><?= h(val($p, 'categoria', '')) ?></td>
          <td><?= h(val($p, 'nome', '')) ?></td>
          <td><?= h(val($p, 'faixa_da_peca', '—')) ?></td>
          <td class="num"><?= h(brl(val($p, 'preco_brl', 0))) ?></td>
          <td><?= h(val($p, 'fonte_preco', '')) ?><?= val($p, 'data_preco') ? ' · ' . h(val($p, 'data_preco')) : '' ?></td>
          <td><?php if (val($p, 'desempenho_indice') !== null): ?>
                <?= h(number_format((float)$p['desempenho_indice'], 0, ',', '.')) ?> (<?= h(val($p, 'origem_desempenho', '')) ?>)
              <?php else: ?>—<?php endif; ?></td>
        </tr>
      <?php endforeach; ?>
      </tbody>
    </table>
    </div>
    <?php
}

/** Resultado completo de uma montagem (resposta de /build ou uma opção de /pareto). */
function render_result($r, $perfis) {
    $faixa  = val($r, 'nota_faixa_provavel', array(0, 0));
    $nota   = (float)val($r, 'nota_do_perfil_0_100', 0);
    $perfil = val($perfis, val($r, 'perfil', ''), val($r, 'perfil', ''));
    $compLabels = array('cpu' => 'Processador', 'gpu' => 'Placa de vídeo', 'vram' => 'VRAM', 'ram' => 'RAM', 'ssd' => 'SSD');
    ?>
    <div class="metrics">
      <div class="metric"><span class="label">Custo total</span>
        <strong><?= h(brl(val($r, 'custo_total_brl', 0))) ?></strong>
        <small>orçamento <?= h(brl(val($r, 'orcamento_brl', 0))) ?></small></div>
      <div class="metric"><span class="label">Nota (<?= h($perfil) ?>)</span>
        <strong><?= h(n($nota)) ?> / 100</strong>
        <small>faixa provável: <?= h(round((float)$faixa[0])) ?> a <?= h(round((float)$faixa[1])) ?></small></div>
      <div class="metric"><span class="label">Classificação</span>
        <strong><?= h(val($r, 'faixa', '—')) ?></strong>
        <small>algoritmo: <?= h(val($r, 'metodo_busca', '—')) ?><?= isset($r['tempo_ms']) ? ' · ' . h($r['tempo_ms']) . ' ms' : '' ?></small></div>
    </div>

    <?php render_parts_table(val($r, 'pecas', array())); ?>

    <div class="grid2">
      <section class="card">
        <h3>Nota desta máquina por tipo de uso</h3>
        <?php foreach (val($r, 'notas_por_perfil', array()) as $k => $v): ?>
          <?php meter_row(val($perfis, $k, $k), $v, 100, n($v)); ?>
        <?php endforeach; ?>
      </section>
      <?php if (isset($r['componentes'])): ?>
      <section class="card">
        <h3>Componentes da nota (0 a 1)</h3>
        <?php foreach ($r['componentes'] as $k => $v): ?>
          <?php meter_row(val($compLabels, $k, $k), $v, 1, number_format((float)$v, 2, ',', '.')); ?>
        <?php endforeach; ?>
        <p class="muted">Equilíbrio CPU/GPU: <?= h(val($r, 'equilibrio_cpu_gpu_0_1', '—')) ?> (1 = equilibrado; valores baixos indicam gargalo).</p>
      </section>
      <?php endif; ?>
    </div>

    <?php foreach (val($r, 'avisos', array()) as $aviso): ?>
      <div class="alert warn"><?= h($aviso) ?></div>
    <?php endforeach; ?>
    <?php
}

/** Gráfico da fronteira de Pareto em SVG puro (custo x nota). */
function svg_front($front) {
    if (!is_array($front) || count($front) < 2) { return; }
    $W = 640; $H = 330; $L = 58; $R = 18; $T = 16; $B = 48;
    $costs = array(); $scores = array();
    foreach ($front as $p) { $costs[] = (float)$p['custo']; $scores[] = (float)$p['nota']; }
    $cmin = min($costs); $cmax = max($costs);
    $span = max($cmax - $cmin, 1e-9);
    $smax = max(100.0, max($scores));
    $x = function ($c) use ($cmin, $span, $L, $W, $R) { return $L + (($c - $cmin) / $span) * ($W - $L - $R); };
    $y = function ($s) use ($smax, $T, $H, $B) { return ($H - $B) - ($s / $smax) * ($H - $T - $B); };

    $pts = array();
    foreach ($front as $p) { $pts[] = n($x((float)$p['custo'])) . ',' . n($y((float)$p['nota'])); }
    ?>
    <svg class="chart" viewBox="0 0 <?= (int)$W ?> <?= (int)$H ?>" role="img" aria-label="Fronteira de Pareto: custo versus nota">
      <?php foreach (array(0, 25, 50, 75, 100) as $s): ?>
        <line class="grid" x1="<?= n($L) ?>" x2="<?= n($W - $R) ?>" y1="<?= n($y($s)) ?>" y2="<?= n($y($s)) ?>"/>
        <text class="tick" x="<?= n($L - 8) ?>" y="<?= n($y($s) + 4) ?>" text-anchor="end"><?= (int)$s ?></text>
      <?php endforeach; ?>
      <?php for ($i = 0; $i <= 4; $i++): $c = $cmin + $span * $i / 4; ?>
        <text class="tick" x="<?= n($x($c)) ?>" y="<?= n($H - $B + 20) ?>" text-anchor="middle"><?= h(number_format($c, 0, ',', '.')) ?></text>
      <?php endfor; ?>
      <text class="axis" x="<?= n(($L + $W - $R) / 2) ?>" y="<?= n($H - 6) ?>" text-anchor="middle">Custo (R$)</text>
      <text class="axis" x="14" y="<?= n(($T + $H - $B) / 2) ?>" text-anchor="middle" transform="rotate(-90 14 <?= n(($T + $H - $B) / 2) ?>)">Nota (0 a 100)</text>
      <polyline class="line" points="<?= h(implode(' ', $pts)) ?>"/>
      <?php foreach ($front as $p): ?>
        <circle class="dot" cx="<?= n($x((float)$p['custo'])) ?>" cy="<?= n($y((float)$p['nota'])) ?>" r="3.5"/>
      <?php endforeach; ?>
    </svg>
    <?php
}
