/*
 * Conversa com as APIs (TMDB e Groq) e monta a recomendação completa.
 */
(function () {
  "use strict";
  const MM = (window.MM = window.MM || {});
  const TMDB = "https://api.themoviedb.org/3";
  const GROQ = "https://api.groq.com/openai/v1/chat/completions";

  class ErroTMDB extends Error {}
  MM.ErroTMDB = ErroTMDB;

  async function tmdb(chave, caminho, params) {
    const url = new URL(TMDB + caminho);
    url.searchParams.set("api_key", chave);
    url.searchParams.set("language", "pt-BR");
    Object.entries(params || {}).forEach(([k, v]) => url.searchParams.set(k, v));
    let resp;
    try {
      resp = await fetch(url);
    } catch (e) {
      throw new ErroTMDB("Não foi possível falar com o TMDB. Confira a sua conexão.");
    }
    if (resp.status === 401) throw new ErroTMDB("A chave do TMDB é inválida.");
    if (resp.status === 429) throw new ErroTMDB("Muitas buscas seguidas no TMDB. Espere alguns segundos.");
    if (!resp.ok) throw new ErroTMDB("O TMDB respondeu com erro (" + resp.status + ").");
    return resp.json();
  }

  const buscarPessoa = async (chave, texto, departamento) =>
    texto ? MM.escolherPessoa((await tmdb(chave, "/search/person", { query: texto, include_adult: "false" })).results, departamento) : null;

  async function buscarFilme(chave, texto) {
    if (!texto) return null;
    const { titulo } = MM.separarAno(texto);
    let r = (await tmdb(chave, "/search/movie", { query: texto, include_adult: "false" })).results;
    if (!r.length && titulo !== texto.trim()) r = (await tmdb(chave, "/search/movie", { query: titulo, include_adult: "false" })).results;
    return MM.escolherFilme(r, texto);
  }

  const creditos = (chave, idPessoa) => tmdb(chave, "/person/" + idPessoa + "/movie_credits");
  const detalhes = (chave, idFilme, extra) =>
    tmdb(chave, "/movie/" + idFilme, { append_to_response: extra || "credits" });

  /** Chama a IA da Groq com a chave da própria pessoa. */
  async function perguntarIA(chaveIA, modelo, prompt) {
    const resp = await fetch(GROQ, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: "Bearer " + chaveIA },
      body: JSON.stringify({
        model: modelo,
        temperature: 0.6,
        messages: [
          { role: "system", content: "Você é um curador de cinema que faz recomendações personalizadas e responde sempre em JSON válido." },
          { role: "user", content: prompt },
        ],
      }),
    });
    if (resp.status === 401) throw new Error("chave da Groq inválida");
    if (!resp.ok) throw new Error("erro " + resp.status);
    const dados = await resp.json();
    return dados.choices[0].message.content;
  }

  /**
   * Faz a recomendação completa.
   * entradas = { ator, diretor, filme } (textos digitados)
   * opcoes = { chaveTMDB, chaveIA, modelo, avisar(texto) }
   */
  MM.recomendar = async function (entradas, opcoes) {
    const chave = opcoes.chaveTMDB;
    const avisar = opcoes.avisar || (() => {});
    const ator = entradas.ator.trim(), diretor = entradas.diretor.trim(), filme = entradas.filme.trim();

    avisar("Procurando no TMDB...");
    const [pAtor, pDiretor, fFilme] = await Promise.all([
      buscarPessoa(chave, ator, "Acting"),
      buscarPessoa(chave, diretor, "Directing"),
      buscarFilme(chave, filme),
    ]);
    const naoEncontrados = [];
    if (ator && !pAtor) naoEncontrados.push(["ator", ator]);
    if (diretor && !pDiretor) naoEncontrados.push(["diretor", diretor]);
    if (filme && !fFilme) naoEncontrados.push(["filme", filme]);
    if (!pAtor && !pDiretor && !fFilme) return { naoEncontrados, entendidos: [], recomendacoes: [] };

    avisar("Montando o seu perfil...");
    const [credAtor, credDiretor, detFav] = await Promise.all([
      pAtor ? creditos(chave, pAtor.id) : null,
      pDiretor ? creditos(chave, pDiretor.id) : null,
      fFilme ? detalhes(chave, fFilme.id, "credits,recommendations,similar") : null,
    ]);
    const filmesAtor = credAtor ? credAtor.cast || [] : [];
    const filmesDiretor = MM.filmesDirigidos(credDiretor);

    // Diretores e atores principais do filme favorito: os outros filmes deles viram candidatos.
    let diretoresFav = [], elencoFav = [];
    if (detFav) {
      const dirs = MM.diretoresDe(detFav).filter((d) => !pDiretor || d.id !== pDiretor.id).slice(0, 2);
      const elenco = ((detFav.credits && detFav.credits.cast) || []).slice(0, 2).filter((a) => !pAtor || a.id !== pAtor.id);
      const [credDirs, credElenco] = await Promise.all([
        Promise.all(dirs.map((d) => creditos(chave, d.id))),
        Promise.all(elenco.map((a) => creditos(chave, a.id))),
      ]);
      diretoresFav = dirs.map((d, i) => ({ pessoa: d, filmes: MM.filmesDirigidos(credDirs[i]) }));
      elencoFav = elenco.map((a, i) => ({ pessoa: a, filmes: credElenco[i].cast || [] }));
      // Quem dirigiu o favorito também conta, mesmo que seja o diretor escolhido.
      if (pDiretor && MM.diretoresDe(detFav).some((d) => d.id === pDiretor.id)) {
        diretoresFav.push({ pessoa: pDiretor, filmes: filmesDiretor });
      }
    }

    const perfil = MM.montarPerfil({
      filme: detFav, ator: pAtor, diretor: pDiretor,
      filmesAtor, filmesDiretor, diretoresFav, elencoFav,
      recomendadosFav: detFav && detFav.recommendations ? detFav.recommendations.results : [],
    });

    // Filmes parecidos pelos gêneros principais, para trazer descobertas.
    const generosTop = Object.keys(perfil.pesos).sort((a, b) => perfil.pesos[b] - perfil.pesos[a]).slice(0, 2);
    const descobrir = generosTop.length
      ? await Promise.all([
          tmdb(chave, "/discover/movie", { with_genres: generosTop.join(","), sort_by: "vote_count.desc", "vote_average.gte": "6.5", include_adult: "false" }),
          tmdb(chave, "/discover/movie", { with_genres: generosTop[0], sort_by: "vote_average.desc", "vote_count.gte": "2000", include_adult: "false" }),
        ])
      : [];

    const listas = [
      filmesAtor, filmesDiretor,
      detFav && detFav.recommendations ? detFav.recommendations.results : [],
      detFav && detFav.similar ? detFav.similar.results : [],
      ...diretoresFav.map((x) => x.filmes), ...elencoFav.map((x) => x.filmes),
      ...descobrir.map((d) => d.results || []),
    ];
    const todos = MM.candidatos(listas, perfil);

    avisar("Separando os melhores candidatos...");
    const topo = todos.slice(0, 18);
    const det = await Promise.all(topo.map((c) => detalhes(chave, c.filme.id)));
    const detalhesPorId = {};
    det.forEach((d) => { detalhesPorId[d.id] = d; });
    if (detFav) detalhesPorId[detFav.id] = detFav;
    // Tira o que for curto demais para ser longa-metragem (especiais de TV, curtas).
    const longas = topo.filter((c) => !(detalhesPorId[c.filme.id].runtime > 0 && detalhesPorId[c.filme.id].runtime < 70));
    const candidatos = MM.variar(longas, detalhesPorId, 2, MM.N_CANDIDATOS_IA);

    let escolhas = [];
    let aviso = null;
    if (opcoes.chaveIA && candidatos.length) {
      avisar("Consultando a IA...");
      try {
        const conhecidos = (lista) => [...lista].sort((a, b) => (b.vote_count || 0) - (a.vote_count || 0)).slice(0, 5).map((f) => f.title);
        const prompt = MM.montarPrompt(perfil, candidatos, detalhesPorId, {
          conhecidosAtor: conhecidos(filmesAtor), conhecidosDiretor: conhecidos(filmesDiretor),
        });
        const texto = await perguntarIA(opcoes.chaveIA, opcoes.modelo, prompt);
        escolhas = MM.lerRespostaIA(texto, new Set(candidatos.map((c) => c.filme.id)));
        if (!escolhas.length) aviso = "A IA respondeu num formato inesperado. Mostrando a seleção automática.";
      } catch (e) {
        aviso = "Não foi possível usar a IA (" + e.message + "). Mostrando a seleção automática.";
      }
    }
    const porIA = escolhas.length > 0;
    if (escolhas.length < MM.N_RECOMENDACOES) escolhas = MM.escolherSemIA(candidatos, detalhesPorId, perfil, escolhas);

    const entendidos = [];
    if (pAtor) entendidos.push(["ator", pAtor.name]);
    if (pDiretor) entendidos.push(["diretor", pDiretor.name]);
    if (detFav) entendidos.push(["filme", detFav.title + (MM.ano(detFav) ? " (" + MM.ano(detFav) + ")" : "")]);

    return {
      naoEncontrados, entendidos, porIA, aviso,
      recomendacoes: escolhas.map((e) => ({ detalhes: detalhesPorId[e.id], motivo: e.motivo })),
    };
  };
})();
