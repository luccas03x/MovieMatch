<h1 align="center">MovieMatch</h1>
<p align="center"><i>Recomendação de filmes a partir do seu gosto, com dados reais e inteligência artificial</i></p>

<p align="center">
  <img src="img/web.png" alt="Versão web do MovieMatch recomendando filmes para quem gosta de Cate Blanchett, Alfonso Cuarón e Clube da Luta" width="100%">
</p>

<p align="center">
  <a href="https://luccas03x.github.io/MovieMatch/"><b>🔗 Abrir o MovieMatch no navegador</b></a>
</p>

---

## 📌 Sobre o projeto

O **MovieMatch** recomenda filmes a partir do gosto de cada pessoa. Ele foi feito como **projeto de A3** na **Universidade São Judas Tadeu**, em **2026**. A ideia era mostrar como a inteligência artificial pode personalizar o consumo de conteúdo, juntando uma base de dados real com um modelo de linguagem.

Você informa um **ator ou atriz**, um **diretor ou diretora** e um **filme** de que gosta (basta um dos três), e ele devolve **3 filmes** com:

- Título em português e título original
- Ano, gêneros, nota e número de votos
- Direção
- Uma explicação de por que o filme combina com você
- Links para a página do filme

A busca é tolerante: aceita título em português ou no original, nome sem acento e o ano junto com o título (ex: `Matrix 1999`). Na tela aparece como cada campo foi entendido, e se algo não for encontrado o programa avisa.

> ⚠️ **Projeto do A3 de 2026, revisado depois da entrega.** Na versão apresentada, a base do IMDb era carregada mas quase não era usada, e a IA recomendava só com o que "sabia". Alguns erros também travavam o programa. Na revisão, que fiz com a ajuda do Claude, a IA da Anthropic, a parte de dados e de recomendação foi reescrita para usar a base de verdade, esses problemas foram corrigidos e o projeto ganhou testes e uma versão web. Detalhes em [Uso de IA no desenvolvimento](#-uso-de-ia-no-desenvolvimento).

## 🖥️ Programa em Python e versão web

O projeto original é um **programa de mesa em Python** (Tkinter), que abre uma janela no computador e usa os **dados abertos do IMDb**. Esse tipo de programa não roda no navegador, então não dava para publicá-lo no GitHub Pages.

Por isso eu fiz uma **versão web** (pasta `docs/`), em HTML, CSS e JavaScript, com a mesma lógica de perfil e pontuação. Ela tem duas diferenças, as duas por causa de o site ser público:

- **Dados do TMDB em vez do IMDb.** O IMDb libera os dados para uso pessoal e não comercial, mas não para republicar. A versão web busca os filmes na hora pela API do [TMDB](https://www.themoviedb.org/), que também traz os cartazes.
- **IA opcional, com a chave de quem usa.** Uma chave de API colocada num site público pode ser copiada por qualquer pessoa. Por isso o site funciona sem IA, e quem tiver uma chave da Groq pode colar a própria. Ela fica salva só no navegador dessa pessoa.

<p align="center">
  <img src="img/moviematch.png" alt="Janela do programa em Python com três filmes recomendados para quem gosta de Cate Blanchett, Alfonso Cuarón e Clube da Luta" width="420">
  <br>
  <sub>O programa em Python (Tkinter)</sub>
</p>

## 🧠 Como funciona

1. **Encontrar o que você digitou.** O programa procura o ator, o diretor e o filme na base. No Python, a busca também aceita só o sobrenome (`Nolan`) e pequenos erros de digitação (`Tarantno`).
2. **Perfil de gosto.** Com isso ele monta um perfil: os gêneros do seu filme favorito, os gêneros mais comuns nos filmes do ator e do diretor, a época e as pessoas envolvidas.
3. **Pontuação.** Cada filme candidato recebe uma nota de afinidade com o perfil: gêneros em comum, mesmo diretor ou ator, elenco em comum com o filme favorito, época parecida, nota e popularidade. Os melhores, com variedade de diretores, vão para a próxima etapa.
4. **Escolha pela IA.** O perfil e os candidatos vão para o modelo de linguagem (pela API da Groq), que escolhe 3 filmes **só dessa lista** e explica cada escolha. A resposta é conferida: um filme que não está na lista é descartado e trocado.
5. **Sem IA também funciona.** Sem chave da API, ou se a IA falhar, o programa usa os 3 melhores da pontuação, com diretores diferentes, e monta a explicação a partir dos próprios dados.

No Python, os candidatos são todos os filmes da base do IMDb. Na versão web, são os filmes do ator e do diretor, dos diretores e atores do filme favorito, os parecidos que o TMDB indica e os mais bem avaliados dos gêneros do perfil.

## 🛠️ Tecnologias

**Programa em Python**

- Python 3
- Tkinter (interface gráfica, já vem com o Python)
- pandas (leitura e filtragem dos arquivos do IMDb)
- [IMDb Non-Commercial Datasets](https://developer.imdb.com/non-commercial-datasets/) (base de filmes)
- `unittest` (testes)

**Versão web**

- HTML5, CSS3 e JavaScript puro, sem frameworks
- [API do TMDB](https://developer.themoviedb.org/) (filmes, pessoas e cartazes)
- GitHub Pages para publicar

**Nas duas:** [Groq](https://console.groq.com/) com o modelo `openai/gpt-oss-20b` (IA opcional)

## 📁 Estrutura

```
MovieMatch/
├── moviematch.py       # interface do programa (Tkinter)
├── recomendador.py     # busca, perfil, pontuação e conversa com a IA
├── base_imdb.py        # download dos dados do IMDb e montagem da base
├── requirements.txt
├── .env.example        # modelo do arquivo com a chave da API
├── tests/
│   ├── base_teste.py      # mini base no formato do IMDb, para os testes
│   └── test_moviematch.py # testes automatizados
├── docs/               # versão web (GitHub Pages)
│   ├── index.html
│   ├── style.css
│   ├── config.js          # chave do TMDB do site
│   ├── img/tmdb.svg       # logo do TMDB (exigido pelos termos de uso)
│   └── js/
│       ├── recomendador.js  # perfil, pontuação e escolha
│       ├── servicos.js      # chamadas ao TMDB e à Groq
│       └── app.js           # interface
└── img/                # imagens do README
```

## ▶️ Como executar

### Versão web

É só abrir o [link do site](https://luccas03x.github.io/MovieMatch/). Para usar a IA, abra "Usar IA nas recomendações" e cole uma chave gratuita da [Groq](https://console.groq.com/keys).

Para rodar localmente, basta abrir o `docs/index.html` no navegador. Se o `docs/config.js` estiver sem a chave do TMDB, o site pede uma.

### Programa em Python

1. Instale o **Python 3.9 ou superior**. No Linux, o Tkinter pode precisar ser instalado à parte (no Ubuntu: `sudo apt install python3-tk`).
2. Clone o repositório, entre na pasta e instale as dependências:
   ```bash
   git clone https://github.com/luccas03x/MovieMatch.git
   cd MovieMatch
   pip install -r requirements.txt
   ```
3. Monte a base de filmes (só na primeira vez):
   ```bash
   python base_imdb.py
   ```
   Ele baixa mais de 1 GB de arquivos do IMDb para a pasta `dados/` e leva alguns minutos. No fim, a base compacta fica em `dados/base.pkl` e o programa passa a abrir em poucos segundos. Para liberar espaço depois, use `python base_imdb.py --apagar-brutos`. Para incluir filmes menos conhecidos, diminua o mínimo de votos: `python base_imdb.py --refazer --min-votos 500`.
4. **(Opcional) Configure a IA.** Crie uma chave gratuita em [console.groq.com/keys](https://console.groq.com/keys), copie o arquivo `.env.example` com o nome `.env` e coloque a chave nele:
   ```
   GROQ_API_KEY=sua_chave_aqui
   ```
   Sem a chave, o programa funciona no modo sem IA.
5. Execute:
   ```bash
   python moviematch.py
   ```

**Testes:**

```bash
python -m unittest
```

Os testes usam uma mini base no mesmo formato dos arquivos do IMDb, então rodam sem baixar nada. Eles conferem a leitura e os filtros da base, a busca por títulos e nomes, a pontuação, a resposta da IA (inclusive quando ela inventa um filme ou fica fora do ar) e o modo sem IA.

### Publicar a versão web

1. Crie uma conta no [TMDB](https://www.themoviedb.org/signup) e peça uma chave de API em [Configurações > API](https://www.themoviedb.org/settings/api). Use a "Chave da API" (v3).
2. Coloque a chave em `docs/config.js`, no campo `TMDB_KEY`. Ela fica visível para quem abrir o site, mas só dá acesso de leitura a dados públicos de filmes. **Nunca** coloque a chave da Groq nesse arquivo.
3. Baixe um dos logos oficiais na [página de logos do TMDB](https://www.themoviedb.org/about/logos-attribution) e salve como `docs/img/tmdb.svg`.
4. No GitHub, vá em **Settings > Pages** e escolha publicar a partir da branch `main`, pasta `/docs`.

## 🔧 O que mudou na revisão

Estes eram os problemas da versão entregue e o que foi feito com cada um:

- **A base do IMDb quase não era usada.** O programa lia só as primeiras 1.000 linhas de quatro arquivos e mandava para a IA uma lista de 10 títulos quaisquer. Três dos quatro arquivos eram lidos e nunca usados. Agora a base inteira é filtrada e usada para encontrar o que a pessoa digitou, montar o perfil e escolher os candidatos.
- **A IA podia recomendar qualquer coisa.** Como ela não recebia dados úteis, recomendava de cabeça, sem nota, ano ou garantia de que o filme existia. Agora ela só escolhe entre candidatos tirados da base, e a resposta é conferida.
- **Erro na API travava a tela.** Quando a chamada à IA dava erro, a mensagem era montada com a variável do `except` depois que o Python já a tinha apagado. Isso gerava outro erro, e a barra de progresso ficava girando para sempre. Agora qualquer erro aparece na tela, e o programa cai para o modo sem IA.
- **Sem chave da API, o programa nem abria.** O cliente da Groq era criado assim que o arquivo era carregado. Agora a falta da chave é tratada e o programa funciona sem IA, avisando na tela.
- **Interface mexida por outra thread.** O Tkinter só pode ser atualizado pela thread principal. Agora as threads colocam o resultado numa fila, e a interface lê essa fila.
- **Janela travada ao abrir.** Os arquivos eram lidos antes de a janela aparecer. Agora a base carrega em segundo plano, com aviso na tela.
- **Os arquivos do IMDb não estavam no repositório** e não havia instrução de onde baixá-los. Agora o `base_imdb.py` baixa e prepara tudo.
- **Títulos em português não eram encontrados.** O próprio exemplo da tela, "Clube da Luta", não existia na base em inglês. Agora a busca usa também os títulos do Brasil, aceita nomes sem acento e pequenos erros de digitação.
- **Integração com o TMDB pela metade.** A chave e o endereço do TMDB estavam no código, mas nunca eram usados. No programa em Python eu removi; o TMDB passou a ser a fonte de dados da versão web.
- **Rodapé desatualizado.** Ele dizia "LLaMA 3.1", mas o modelo já tinha sido trocado. Agora o rodapé mostra o modelo em uso, que pode ser trocado pela variável `GROQ_MODEL` se for descontinuado de novo.
- **Avisos escondidos.** O `warnings.filterwarnings("ignore")` escondia todos os avisos do Python. Removi.
- **Cores que não apareciam no macOS.** O `tk.Button` ignora a cor de fundo no macOS. Os botões passaram a ser `Label`s com clique.
- **Sem `requirements.txt`, sem testes e README incompleto.** Criei os três, além do `.gitignore` e do `.env.example`.
- **Não dava para ver o projeto sem instalar nada.** Fiz a versão web para o GitHub Pages.

## 🤖 Uso de IA no desenvolvimento

A revisão deste projeto foi feita com a ajuda do **[Claude](https://claude.ai)**, a IA da Anthropic. Ele me ajudou a:

- revisar o código original e encontrar os problemas listados em [O que mudou na revisão](#-o-que-mudou-na-revisão);
- fazer a parte das APIs: o download e a preparação dos dados do IMDb e as chamadas ao TMDB na versão web;
- fazer a integração com a IA da Groq: o pedido enviado ao modelo, a conferência da resposta e o modo sem IA;
- escrever os testes e montar a versão web.

Da minha parte, eu decidi o que o projeto deveria fazer e como ele deveria ficar, testei o programa e o site, pedi os ajustes, criei as chaves das APIs e publiquei o site no GitHub Pages.

O Claude foi só uma ferramenta de desenvolvimento e não faz parte do programa. A IA que o MovieMatch usa para escolher e explicar os filmes é o modelo `gpt-oss-20b`, da OpenAI, pela API da Groq.

## 📄 Dados e créditos

<a href="https://www.themoviedb.org/"><img src="docs/img/tmdb.svg" alt="TMDB" height="14"></a>

A versão web usa o TMDB e as APIs do TMDB, mas não é endossada, certificada ou aprovada pelo TMDB.

O programa em Python usa os [conjuntos de dados não comerciais do IMDb](https://developer.imdb.com/non-commercial-datasets/), que podem ser usados apenas para fins pessoais e não comerciais. Por isso eles não ficam no repositório: cada pessoa baixa a sua cópia com o `base_imdb.py`. A imagem do programa em Python neste README foi gerada com a mini base de testes.
