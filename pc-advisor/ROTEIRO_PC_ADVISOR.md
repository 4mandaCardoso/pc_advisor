# Roteiro de melhorias do PC Advisor

## O que a versão atual já faz

O PC Advisor monta configurações de desktop a partir de um catálogo local. O chat interpreta pedidos em português, solicita os dados que faltam e encaminha o pedido ao motor. O motor verifica compatibilidade, orçamento e desempenho para o perfil escolhido. O projeto já aceita feedback por texto, como “quero mais RAM”. Esse feedback ajusta pesos da sessão e refaz a última montagem. A função de comparação já oferece opções econômicas, equilibradas e de maior desempenho, sem exigir orçamento.

A escolha de uma montagem por botão, as notas de 1 a 5, a correção de intenção pela interface, o armazenamento dessas avaliações e o retreinamento pela interface são propostas deste roteiro.

## Relação com a disciplina de Inteligência Artificial

| Tema da disciplina | Onde aparece no PC Advisor |
|---|---|
| Agentes inteligentes | `src/agent.py` guarda orçamento e perfil da conversa, pede dados quando necessário e executa ações como montar ou buscar peças. |
| Resolução de problemas | `src/engine.py` representa uma montagem como escolhas de peças. Um estado parcial tem algumas peças selecionadas. A solução precisa preencher as categorias respeitando orçamento, socket, memória, tamanho e potência. |
| Busca | `src/engine.py` oferece força bruta com poda, busca gulosa, subida de encosta e algoritmo genético. `src/evaluate.py` permite comparar métodos por qualidade e tempo. |
| Aprendizagem supervisionada | `src/nlu.py` classifica frases com TF-IDF e SVM linear. `src/perf_model.py` treina regressões para estimar o desempenho de CPU e GPU. |
| K-Means | `src/clustering.py` agrupa peças por características e permite testar uma redução do catálogo usado na busca. |
| Redes neurais | `src/perf_model.py` tem uma rede MLP entre os modelos de regressão candidatos. Consulte o relatório de treino para saber qual modelo venceu para cada peça. |
| Apriori | Pode ser explorado depois que houver escolhas suficientes. Uma regra poderá relacionar perfil e faixa de orçamento com a opção escolhida, usando suporte, confiança e lift. |
| Sala Chinesa | Pode entrar na discussão do relatório. O chat classifica frases e segue regras para agir. Uma demonstração de resposta correta permite avaliar seu comportamento em uma tarefa. |
| IA generativa | Pode ser explorada em um experimento opcional de explicação da montagem. A versão atual produz respostas com modelos de texto e resultados do motor. |

A relação descreve os tópicos listados publicamente na página da disciplina e as funcionalidades encontradas no código.

## Ordem de implementação

### 1. Validar a execução local e criar uma referência

- [ ] Instale as dependências e siga o arquivo `PASSO_A_PASSO.md` do projeto.
- [ ] Treine CPU e GPU com `python -m src.train gpu cpu` e rode `python -m pytest -q`.
- [ ] Rode `python -m src.nlu` e registre precisão, revocação e F1 por intenção. Separe também frases inéditas para testar perguntas que o usuário faria de verdade.
- [ ] Rode `python -m src.evaluate` e anote tempo e nota relativa ao catálogo por algoritmo. Use os mesmos perfis, orçamentos e catálogo para comparar.
- [ ] Teste na interface montagem, orçamento abaixo do mínimo, comparação, busca e feedback “quero mais RAM”.

Os dados distribuídos permitem essa demonstração. Os preços de exemplo são fictícios e os benchmarks de treino são sintéticos.

### 2. Carrinhos de montagem com peças fixadas

A versão PHP agora tem a página **Carrinhos**. Crie um carrinho com nome, orçamento e perfil, escolha uma peça por categoria e salve. Crie outro carrinho para testar uma configuração independente. O SQLite armazena as seleções localmente.

O motor mostra conflitos de socket, tipo de memória, espaço da placa de vídeo, formato da placa-mãe e potência da fonte conforme as categorias presentes. Ele avisa também quando o subtotal supera o orçamento. Ao completar, usa as peças selecionadas e preenche as categorias vazias. A tela indica que a checagem dos conectores da fonte e da GPU depende das fichas técnicas.

- [x] Criar, alternar, trocar e remover peças de carrinhos independentes na interface PHP.
- [x] Mostrar avisos de incompatibilidade e explicar quando não é possível completar a montagem.
- [x] Sugerir uma montagem respeitando os itens fixados e o orçamento.
- [ ] Permitir renomear o carrinho e editar seu perfil e orçamento.
- [ ] Adicionar conectores e requisitos por modelo ao catálogo. Testar com variantes reais de placas e fontes.
- [ ] Integrar o carrinho ativo como contexto do chat.

### 3. Mostrar até três opções dentro do orçamento

- [ ] Reaproveite `src/pareto.py` e inclua o teto de preço e as peças fixadas do carrinho ativo na geração e na filtragem das opções.
- [ ] Valide as montagens no motor antes de exibir. Elimine duplicatas pelos IDs das peças e mostre apenas as configurações disponíveis.
- [ ] Mostre preço, nota relativa, peças principais e o motivo de cada posição. Quando houver alternativas suficientes, apresente Econômica, Equilibrada e Maior desempenho.
- [ ] Teste três casos. Um orçamento que permite várias montagens, um que permite uma só e um abaixo do mínimo.

### 4. Registrar escolha, avaliação e correção

- [ ] Na interface PHP, ofereça “Escolher esta montagem” nas opções, “Avaliar” nas respostas e “Corrigir interpretação” quando o pedido tiver sido entendido incorretamente.
- [ ] No SQLite, associe a avaliação a um identificador de resposta e registre, quando aplicável, perfil, orçamento, opções mostradas, escolha, nota, motivo e data. Guarde a frase original para treinamento apenas quando houver uma correção enviada.
- [ ] Trate cada sinal conforme o que ele representa. A escolha ajuda a personalizar o ranking. A nota mede utilidade. O motivo pode acionar um ajuste de preferência. A intenção corrigida fornece um exemplo rotulado para o classificador.
- [ ] Crie uma tela local para revisar correções, adicionar exemplos e retreinar. Antes de ativar a nova versão do classificador, compare-a com a anterior usando o mesmo conjunto de avaliação.
- [ ] Teste que avaliações sobre respostas diferentes ficam vinculadas corretamente e continuam disponíveis após reiniciar o aplicativo.

### 5. Melhorar os dados de hardware

| Fonte | Uso no projeto | Licença informada |
|---|---|---|
| [Blender Open Data](https://opendata.blender.org/download/) | Benchmark de renderização para CPU e GPU. Escolha uma versão do Blender e uma cena comparável, filtre por tipo de dispositivo e agregue repetições por modelo. | CC0 |
| [GPU Ark](https://gpuark.com/datasets/) | Especificações de GPU e resultados de vários testes em CSV. Una os dados pelo ID da GPU, usando o ID da tabela de especificações e o campo `gpu_id` dos benchmarks. | CC BY 4.0, com atribuição |

Coloque os dados originais em `data/raw/`. Rode `python -m src.inspect_csv caminho.csv` para conferir os cabeçalhos. Antes de converter com `python -m src.prepare_training --help` como referência, padronize os nomes e unidades das características exigidas em `config.py`. O Blender fornece o resultado de renderização. As especificações de CPU devem vir de uma tabela complementar ligada pelo modelo do processador.

Use um teste e uma unidade por alvo. Por exemplo, treine um modelo para prever o resultado de uma cena específica do Blender. Mantenha CPU e GPU separadas e reserve modelos de hardware inteiros para validação. Uma nota de renderização sozinha descreve aquela tarefa. Para medir jogos, use benchmarks de jogos em um experimento separado.

As fontes foram pesquisadas e o download direto no ambiente de desenvolvimento falhou. Os CSVs de demonstração continuam sendo usados até a importação e validação dos dados reais.

- [ ] Separe as fontes usadas para **especificações**, **preço** e **benchmark**. Registre fonte, data e condições da medição quando disponíveis.
- [ ] Escolha uma referência consistente de benchmark para cada categoria. Reserve modelos de peças distintos para o teste de regressão e compare MAE com uma previsão simples de referência. Avalie CPU e GPU separadamente.
- [ ] Importe os preços por CSV com `python -m src.update_prices --from-csv precos.csv` e mantenha a origem visível na recomendação.

### 6. Experimentos opcionais

- **Apriori**. Depois de reunir escolhas suficientes em diferentes situações, transforme cada escolha em itens como perfil de jogos, faixa de orçamento e opção econômica. Relate suporte, confiança e lift. Use poucas regras interpretáveis e confira se o padrão aparece também em dados novos.
- **Ollama**. O aplicativo já roda com Python e pode funcionar sem LLM. Se quiser estudar a parte de IA generativa, use um modelo explicitamente local via Ollama só para explicar a recomendação. Entregue ao modelo o resultado estruturado do motor, preserve peças, valores e notas na interface a partir do resultado original e use o texto atual se o Ollama estiver indisponível. Compare clareza, tempo de resposta e fidelidade ao catálogo com as mesmas perguntas nas duas versões.

## Fontes

- [Álvaro Degas — Inteligência Artificial 2026.2](https://sites.google.com/site/alvarodegas/degas-home-page/acad%C3%AAmico/disciplinas/2026-2/26_2_ia)
- [Documentação do Ollama](https://docs.ollama.com/quickstart)

