# PC Advisor local

## 1. Instalar no Windows

Extraia o ZIP, abra o PowerShell na pasta interna que contém `app.py` e `requirements.txt` e execute:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m src.train gpu cpu
```

Use Python 3.12 como referência. A instalação normalmente baixa os pacotes uma vez. A execução do chat, o treinamento e a consulta ao catálogo funcionam localmente depois da instalação. O comando de treino gera os modelos de desempenho exigidos pelo catálogo de demonstração. O projeto já inclui um catálogo de demonstração e um conjunto de frases em português. Para começar, deixe o arquivo `.env` ausente.

## 2. Abrir a interface

### PHP, HTML e CSS

PHP renderiza as páginas e envia as requisições locais ao Flask. HTML organiza os elementos da página e CSS define sua aparência. Python continua responsável pelo classificador, pelo catálogo e pelo motor. Essa divisão é uma boa opção para manter a interface existente e ter controle do layout.

Com PHP e cURL disponíveis, mantenha dois terminais abertos na pasta do projeto.

**Terminal 1**

```powershell
.\.venv\Scripts\python.exe -m src.api
```

**Terminal 2**

```powershell
php -m | Select-String '^curl$'
php -S 127.0.0.1:8080 -t web
```

Se você já usa XAMPP e o comando `php` estiver fora do PATH, use por exemplo `& 'C:\xampp\php\php.exe' -S 127.0.0.1:8080 -t web`. Se o teste das extensões não listar `curl`, consulte `php --ini` e habilite `extension=curl` no arquivo carregado pelo executável.

Abra [PC Advisor em PHP](http://127.0.0.1:8080) e entre em **Chat**. A API escuta em `127.0.0.1:8000`. A página de diagnóstico da API é [health](http://127.0.0.1:8000/health).

### Carrinhos na interface PHP

Abra **Carrinhos**, disponível também no Streamlit, crie um rascunho com nome, orçamento e perfil, e salve as peças que quer fixar. Você pode manter vários carrinhos no SQLite. **Completar montagem** procura peças para as categorias vazias. Se houver conflito ou estouro do orçamento, a tela mostra o aviso. Os conectores ainda exigem conferência nas fichas técnicas.

### Streamlit

Para a demonstração mais rápida, use um único terminal e abra o endereço que o comando mostrar.

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

A página **Agente** abre por padrão, com histórico, sugestões para começar e cartões de montagem. A barra lateral também dá acesso ao montador, à comparação e ao histórico de preços.

## 3. Experimentar o chat

| Escreva | O que acontece |
|---|---|
| Monte um PC para jogar | O chat pede o orçamento se ele ainda não estiver na sessão. |
| 6 mil | O chat reaproveita o perfil Jogos e tenta montar o PC com esse limite. |
| Quero mais RAM | O motor aumenta o peso da memória e recalcula a última montagem. |
| Liste GPUs até R$ 2.000,50 | O chat filtra placas de vídeo por preço no catálogo. |
| Compare opções para edição de vídeo | O motor procura opções com diferentes relações de custo e desempenho. |

Clique em **Nova conversa** para zerar orçamento, perfil e preferências. Se citar dois perfis juntos, escolha qual será priorizado. As notas são relativas ao catálogo e a faixa expressa a incerteza da estimativa. Os preços de demonstração são fictícios.

## 4. Diagrama de funcionamento

```mermaid
flowchart TD
    UI["Navegador"] --> PHP["Interface PHP"]
    UI --> ST["Interface Streamlit"]
    PHP --> API["API Flask local"]
    API --> NLU["Classificador e regras"]
    ST --> NLU
    CSV["Frases de treino"] --> NLU
    NLU --> F{"Dados suficientes?"}
    F -->|Faltam dados| P["Pedir orçamento, perfil ou categoria"]
    F -->|Dados completos| M["Motor de montagem e catálogo"]
    D["Catálogo CSV e preços SQLite"] --> M
    M --> R["Formatar peças, preços, notas e avisos"]
```

O classificador usa **TF-IDF de sequências de caracteres** para representar a frase e **SVM linear** para estimar a intenção. As regras reconhecem valores como `6 mil` e `R$ 6.000,50`, além de perfis, peças e feedback. O agente mantém informações da sessão e escolhe a operação. A resposta é composta por modelos de texto preenchidos com os dados do motor e do catálogo. O escopo é montar PCs de mesa, comparar configurações, buscar peças e ajustar a última montagem.

## 5. Treinar e avaliar o classificador

1. Abra `data/train/intencoes.csv` como texto UTF-8. Cada linha contém a intenção e uma frase.
2. Adicione diferentes formas de pedir a mesma ação. Use os rótulos `montar`, `comparar`, `buscar`, `ajustar`, `ajuda` e `outro`. Coloque frases que tenham vírgula entre aspas.
3. Execute a avaliação local:

```powershell
.\.venv\Scripts\python.exe -m src.nlu
```

4. Confira precisão, revocação e F1 por intenção. O relatório usa validação cruzada estratificada. Com um conjunto pequeno, experimente também frases novas que ficaram fora do CSV.
5. Reinicie a interface Streamlit ou a API Flask. No primeiro uso, cada processo treina o classificador com o CSV atualizado e o reutiliza nas conversas seguintes.

O classificador de frases e os modelos de desempenho de hardware são treinamentos independentes.

## 6. Treinar desempenho e atualizar preços offline

O treino de CPU e GPU foi feito na etapa 1. Para avaliar o motor com os modelos locais, rode:

```powershell
.\.venv\Scripts\python.exe -m src.evaluate
```

Para usar benchmarks reais, coloque os arquivos em `data/raw/`, inspecione as colunas com `python -m src.inspect_csv caminho.csv` e consulte `python -m src.prepare_training --help` para converter os dados. Confira as origens e licenças antes de usar os resultados no relatório.

Para atualizar os preços sem internet, prepare um CSV com `id,price_brl,source`, usando os IDs de `data/catalog.csv` e ponto como separador decimal. Importe com:

```powershell
.\.venv\Scripts\python.exe -m src.update_prices --from-csv precos.csv
```

Reinicie a interface ou a API após a importação. O preço atualizado fica no SQLite. O comando de coleta online do projeto é opcional e fica fora do fluxo local.

## 7. Executar os testes

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Veja também o [roteiro de melhorias e fontes de dados](ROTEIRO_PC_ADVISOR.md).


## Consultor de montagem e preços atuais

Abra **Agente** pelo Streamlit. Experimente “Bom dia”, “O que é RAM?”, “Como instalo ela?” ou “Como montar um PC?”. Depois de gerar uma configuração, pergunte “Quanto ficou?” ou “Como montar esse PC?”. Use **Essa resposta ajudou?** para dar uma nota e, se quiser, ensinar uma resposta. A correção é guardada no SQLite e indexada com TF-IDF para recuperar respostas em perguntas iguais ou suficientemente parecidas. A nota pode ser usada para avaliação e o treinamento dos modelos continua separado.

Para consultar preços atuais no Mercado Livre:

1. Obtenha um token válido pela autenticação da plataforma. Coloque `ML_ACCESS_TOKEN=seu_token` no seu `.env` ou defina `$env:ML_ACCESS_TOKEN = 'seu_token'` no terminal antes de iniciar o Streamlit.
2. Copie `data/anuncios.exemplo.csv` para `data/anuncios.csv`. Mantenha o cabeçalho `part_id,item_id`. Para cada peça que quiser cotar, associe seu ID em `data/catalog.csv` ao ID de um anúncio brasileiro ativo do mesmo modelo. Use, por exemplo, `gpu_rx7600` para a Radeon RX 7600 8 GB. O ID do anúncio é aceito com ou sem hífen depois de MLB.
3. No Streamlit, clique em **Consultar preços agora** no cartão da montagem. O cartão da cotação mostra preço sem frete, horário, foto quando disponível e link do anúncio. O total da montagem continua usando os preços do catálogo.
4. Se aparecer um aviso de token rejeitado, atualize `ML_ACCESS_TOKEN` e reinicie o Streamlit. Se faltar vínculo, confira se a montagem contém a peça cadastrada e se o anúncio está ativo.

A consulta depende de rede e de um token aceito pela API. As funções de conversa e montagem usam os dados locais. [Documentação de preços do Mercado Livre](https://developers.mercadolivre.com.br/pt_br/api-de-precos)

## Conversa ampliada com Ollama local

Com o Ollama aberto, use `ollama list` para ver os modelos baixados. No PowerShell, informe o nome e a tag exatos de um modelo **local** e rode o app no mesmo terminal:

```text
$env:PC_ADVISOR_OLLAMA_MODEL = 'nome:tag'
.\.venv\Scripts\python.exe -m streamlit run app.py
```

O modelo local recebe o histórico recente, a última montagem e a referência técnica encontrada pelo índice, quando disponível. A busca e o cálculo das montagens continuam com as ferramentas do projeto. Para dúvidas cobertas pela base, a busca local continua disponível quando o Ollama está desligado.

### Fotos dos anúncios e carrinhos no Streamlit

Após configurar o token e os IDs dos anúncios, **Consultar preços agora** mostra os cartões com o preço, a foto fornecida pelo anúncio, quando disponível, e o link para a oferta. A foto aparece por peça; o diagrama do gabinete fica no guia de montagem. Crie um carrinho pela barra lateral. Depois, em uma montagem sugerida, abra **Adicionar peça ao carrinho** e escolha a peça e o carrinho. A página **Carrinhos** exibe os avisos e completa a configuração com as peças fixadas.
