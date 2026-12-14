/*
 * Lógica de recomendação da versão web (a mesma ideia do recomendador.py).
 *
 * Aqui não tem interface nem chamadas à internet: só funções que recebem
 * dados de filmes e devolvem perfil, pontuação e escolhas.
 */
(function () {
  "use strict";
  const MM = (window.MM = window.MM || {});

  MM.N_CANDIDATOS_IA = 12;   // quantos filmes vão para a IA escolher
  MM.N_RECOMENDACOES = 3;
  MM.NOTA_MINIMA = 6.0;
  MM.VOTOS_MINIMOS = 200;    // votos no TMDB

  // Gêneros do TMDB (os ids são fixos na API)
  MM.GENEROS = {
    28: "Ação", 12: "Aventura", 16: "Animação", 35: "Comédia", 80: "Crime",
    99: "Documentário", 18: "Drama", 10751: "Família", 14: "Fantasia",
    36: "História", 27: "Terror", 10402: "Música", 9648: "Mistério",
    10749: "Romance", 878: "Ficção científica", 10770: "Filme de TV",
    53: "Suspense", 10752: "Guerra", 37: "Faroeste",
  };

  MM.normalizar = function (texto) {
    return String(texto || "")
      .toLowerCase()
      .normalize("NFKD").replace(/[̀-ͯ]/g, "")
      .replace(/&/g, " e ")
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
  };

  MM.nomesGeneros = (ids) => (ids || []).map((g) => MM.GENEROS[g]).filter(Boolean);

  MM.listaNatural = function (itens) {
    itens = itens.filter(Boolean);
    if (itens.length <= 1) return itens.join("");
    return itens.slice(0, -1).join(", ") + " e " + itens[itens.length - 1];
  };

  MM.ano = (filme) => {
    const a = parseInt((filme.release_date || "").slice(0, 4), 10);
    return Number.isFinite(a) ? a : null;
  };

  MM.formatarNota = (n) => Number(n || 0).toFixed(1).replace(".", ",");

  MM.formatarVotos = function (v) {
    if (v >= 1_000_000) return (v / 1_000_000).toFixed(1).replace(".", ",").replace(",0", "") + " mi votos";
    if (v >= 1000) return Math.floor(v / 1000) + " mil votos";
    return v + " votos";
  };

  /** Separa um ano no fim do texto: "Matrix (1999)" -> { titulo: "Matrix", ano: 1999 } */
  MM.separarAno = function (texto) {
    const m = String(texto).trim().match(/^(.*?)[\s(]*((?:18|19|20)\d\d)\)?\s*$/);
    if (m && m[1].trim()) return { titulo: m[1].trim(), ano: parseInt(m[2], 10) };
    return { titulo: String(texto).trim(), ano: null };
  };

  /** Escolhe o filme certo entre os resultados da busca do TMDB. */
  MM.escolherFilme = function (resultados, texto) {
    if (!resultados || !resultados.length) return null;
    const { titulo, ano } = MM.separarAno(texto);
    const chave = MM.normalizar(titulo);
    let lista = resultados;
    if (ano) {
      const doAno = lista.filter((f) => MM.ano(f) === ano);
      if (doAno.length) lista = doAno;
    }
    const exatos = lista.filter((f) =>
      MM.normalizar(f.title) === chave || MM.normalizar(f.original_title) === chave);
    const pool = exatos.length ? exatos : lista.slice(0, 5);
    return pool.reduce((a, b) => ((b.vote_count || 0) > (a.vote_count || 0) ? b : a));
  };

  /** Escolhe a pessoa certa: prefere quem trabalha na área pedida (atuação ou direção). */
  MM.escolherPessoa = function (resultados, departamento) {
    if (!resultados || !resultados.length) return null;
    const daArea = resultados.filter((p) => p.known_for_department === departamento);
    const pool = daArea.length ? daArea : resultados;
    return pool.reduce((a, b) => ((b.popularity || 0) > (a.popularity || 0) ? b : a));
  };

  /** Filmes dirigidos por alguém, a partir dos créditos do TMDB. */
  MM.filmesDirigidos = (creditos) => (creditos ? creditos.crew || [] : []).filter((c) => c.job === "Director");

  /**
   * Monta o perfil de gosto.
   * dados = { filme, ator, diretor, filmesAtor, filmesDiretor, diretoresFav, elencoFav }
   *   filme: detalhes do filme favorito (com credits) ou null
   *   filmesAtor / filmesDiretor: listas de filmes do TMDB
   *   diretoresFav: [{ pessoa, filmes }] diretores do filme favorito
   *   elencoFav: [{ pessoa, filmes }] atores principais do filme favorito
   *   recomendadosFav: filmes que o TMDB indica para quem gostou do favorito
   */
  MM.montarPerfil = function (dados) {
    const pesos = {};
    const anos = [];
    const somar = (g, v) => { pesos[g] = (pesos[g] || 0) + v; };

    if (dados.filme) {
      (dados.filme.genres || []).forEach((g) => somar(g.id, 3));
      anos.push(MM.ano(dados.filme));
    }
    for (const filmes of [dados.filmesAtor, dados.filmesDiretor]) {
      if (!filmes || !filmes.length) continue;
      const top = [...filmes].sort((a, b) => (b.vote_count || 0) - (a.vote_count || 0)).slice(0, 15);
      const contagem = {};
      top.forEach((f) => (f.genre_ids || []).forEach((g) => { contagem[g] = (contagem[g] || 0) + 1; }));
      Object.entries(contagem).forEach(([g, n]) => somar(Number(g), (2 * n) / top.length));
      top.slice(0, 5).forEach((f) => anos.push(MM.ano(f)));
    }
    const maior = Math.max(0, ...Object.values(pesos));
    const normal = {};
    if (maior) Object.entries(pesos).forEach(([g, v]) => { normal[g] = v / maior; });
    const anosOk = anos.filter(Boolean).sort((a, b) => a - b);

    const ids = (lista) => new Set((lista || []).map((f) => f.id));
    const porFilme = (grupos) => {
      const mapa = new Map();
      (grupos || []).forEach(({ pessoa, filmes }) =>
        (filmes || []).forEach((f) => {
          if (!mapa.has(f.id)) mapa.set(f.id, []);
          if (!mapa.get(f.id).includes(pessoa.name)) mapa.get(f.id).push(pessoa.name);
        }));
      return mapa;
    };

    return {
      ator: dados.ator || null,
      diretor: dados.diretor || null,
      filme: dados.filme || null,
      pesos: normal,
      anoReferencia: anosOk.length ? anosOk[Math.floor(anosOk.length / 2)] : null,
      filmesDoAtor: ids(dados.filmesAtor),
      filmesDoDiretor: ids(dados.filmesDiretor),
      diretoresFav: porFilme(dados.diretoresFav), // id do filme -> nomes
      elencoFav: porFilme(dados.elencoFav),
      recomendadosFav: ids(dados.recomendadosFav), // o que o TMDB indica para quem gostou do favorito
    };
  };

  /** Nota de afinidade de um filme com o perfil, e os motivos. */
  MM.pontuar = function (f, p) {
    const motivos = [];
    const gens = f.genre_ids || [];
    // Semelhança de cosseno entre os gêneros do filme e o perfil: um filme marcado
    // só como "Drama" não ganha nota máxima só por ter um gênero.
    const norma = Math.sqrt(Object.values(p.pesos).reduce((s, v) => s + v * v, 0)) || 1;
    const sim = gens.length ? gens.reduce((s, g) => s + (p.pesos[g] || 0), 0) / (Math.sqrt(gens.length) * norma) : 0;
    let pontos = 0.45 * sim;

    if (p.ator && p.filmesDoAtor.has(f.id)) {
      pontos += 0.30;
      motivos.push("Tem " + p.ator.name + " no elenco.");
    }
    if (p.diretor && p.filmesDoDiretor.has(f.id)) {
      pontos += 0.30;
      motivos.push("Dirigido por " + p.diretor.name + ".");
    }
    if (p.filme) {
      const titulo = p.filme.title;
      const dirs = (p.diretoresFav.get(f.id) || []).filter((n) => !p.diretor || n !== p.diretor.name);
      if (dirs.length) {
        pontos += 0.15;
        motivos.push("É de " + MM.listaNatural(dirs) + ", o mesmo diretor de " + titulo + ".");
      }
      const elenco = (p.elencoFav.get(f.id) || []).filter((n) => !p.ator || n !== p.ator.name);
      if (elenco.length) {
        pontos += 0.07 * Math.min(elenco.length, 2);
        motivos.push("Tem " + MM.listaNatural(elenco.slice(0, 2)) + ", também de " + titulo + ".");
      }
      if (p.recomendadosFav.has(f.id)) {
        pontos += 0.12;
        motivos.push("Costuma agradar quem gosta de " + titulo + ".");
      }
    }
    const comuns = gens.filter((g) => (p.pesos[g] || 0) >= 0.5);
    if (comuns.length) motivos.push("Mesma linha de " + MM.listaNatural(MM.nomesGeneros(comuns)).toLowerCase() + ".");
    const ano = MM.ano(f);
    if (p.anoReferencia && ano) pontos += 0.08 * Math.exp(-Math.abs(ano - p.anoReferencia) / 20);
    pontos += 0.20 * Math.min(Math.max(((f.vote_average || 0) - 6) / 3, 0), 1);
    pontos += 0.10 * Math.min(Math.max((Math.log10(Math.max(f.vote_count || 1, 1)) - 2.3) / 2.5, 0), 1);
    return { filme: f, pontos, motivos };
  };

  /** Junta os filmes, tira repetidos e os que não servem, e ordena pela pontuação. */
  MM.candidatos = function (listas, perfil) {
    const vistos = new Map();
    listas.flat().forEach((f) => { if (f && f.id && !vistos.has(f.id)) vistos.set(f.id, f); });
    const idFav = perfil.filme ? perfil.filme.id : null;
    const hoje = new Date().toISOString().slice(0, 10);
    const querDoc = (perfil.pesos[99] || 0) >= 0.5;
    return [...vistos.values()]
      .filter((f) => f.id !== idFav)
      .filter((f) => (f.vote_average || 0) >= MM.NOTA_MINIMA && (f.vote_count || 0) >= MM.VOTOS_MINIMOS)
      .filter((f) => f.release_date && f.release_date <= hoje)
      .filter((f) => querDoc || !(f.genre_ids || []).includes(99))
      .filter((f) => !(f.genre_ids || []).includes(10770)) // filmes e especiais de TV
      .filter((f) => !f.adult)
      .map((f) => MM.pontuar(f, perfil))
      .sort((a, b) => b.pontos - a.pontos);
  };

  /** Diretores de um filme detalhado (com credits). */
  MM.diretoresDe = (detalhes) =>
    ((detalhes && detalhes.credits && detalhes.credits.crew) || []).filter((c) => c.job === "Director");

  /** Limita quantos filmes do mesmo diretor entram na lista. */
  MM.variar = function (candidatos, detalhesPorId, maxPorDiretor, n) {
    const conta = {};
    const saida = [];
    for (const c of candidatos) {
      const dirs = MM.diretoresDe(detalhesPorId[c.filme.id]).map((d) => d.id);
      if (dirs.some((d) => (conta[d] || 0) >= maxPorDiretor)) continue;
      dirs.forEach((d) => { conta[d] = (conta[d] || 0) + 1; });
      saida.push(c);
      if (saida.length === n) break;
    }
    return saida;
  };

  MM.motivoAutomatico = function (c) {
    const f = c.filme;
    const partes = c.motivos.slice(0, 2);
    if (!partes.length) partes.push("Um dos destaques de " + MM.listaNatural(MM.nomesGeneros(f.genre_ids).slice(0, 2)).toLowerCase() + ".");
    return partes.join(" ") + " Nota " + MM.formatarNota(f.vote_average) + " no TMDB.";
  };

  /** Quais pessoas favoritas (ator, diretor) estão neste filme. */
  const favoritosEm = (id, perfil) =>
    (perfil.ator && perfil.filmesDoAtor.has(id) ? ["ator"] : [])
      .concat(perfil.diretor && perfil.filmesDoDiretor.has(id) ? ["diretor"] : []);

  /**
   * Os 3 melhores da pontuação. Na primeira passada: diretores diferentes e no
   * máximo 2 filmes da mesma pessoa favorita, para misturar com descobertas.
   * Se faltar filme, afrouxa as regras.
   */
  MM.escolherSemIA = function (candidatos, detalhesPorId, perfil, jaEscolhidos) {
    const escolhidos = [...(jaEscolhidos || [])];
    const usados = new Set(escolhidos.map((e) => e.id));
    const contaDir = {}, contaFav = {};
    const somar = (id) => {
      MM.diretoresDe(detalhesPorId[id]).forEach((d) => { contaDir[d.id] = (contaDir[d.id] || 0) + 1; });
      favoritosEm(id, perfil).forEach((f) => { contaFav[f] = (contaFav[f] || 0) + 1; });
    };
    escolhidos.forEach((e) => somar(e.id));
    for (const [limDir, limFav] of [[1, 2], [MM.N_RECOMENDACOES, MM.N_RECOMENDACOES]]) {
      for (const c of candidatos) {
        if (escolhidos.length === MM.N_RECOMENDACOES) return escolhidos;
        const id = c.filme.id;
        const dirs = MM.diretoresDe(detalhesPorId[id]).map((d) => d.id);
        // O diretor favorito é limitado por limFav, não por limDir.
        const idDirFav = perfil.diretor ? perfil.diretor.id : null;
        if (usados.has(id) || dirs.some((d) => d !== idDirFav && (contaDir[d] || 0) >= limDir)
            || favoritosEm(id, perfil).some((f) => (contaFav[f] || 0) >= limFav)) continue;
        escolhidos.push({ id, motivo: MM.motivoAutomatico(c) });
        usados.add(id);
        somar(id);
      }
    }
    return escolhidos;
  };

  /** Lê a resposta da IA e descarta filmes que não estavam na lista. */
  MM.lerRespostaIA = function (texto, idsValidos) {
    if (!texto) return [];
    let dados = null;
    try {
      dados = JSON.parse(texto);
    } catch (e) {
      const m = String(texto).match(/\{[\s\S]*\}/);
      if (!m) return [];
      try { dados = JSON.parse(m[0]); } catch (e2) { return []; }
    }
    const itens = Array.isArray(dados) ? dados : (dados && dados.recomendacoes) || [];
    const saida = [];
    const vistos = new Set();
    for (const item of Array.isArray(itens) ? itens : []) {
      if (!item || typeof item !== "object") continue;
      const id = Number(item.id);
      const motivo = String(item.motivo || "").trim();
      if (idsValidos.has(id) && !vistos.has(id) && motivo) {
        saida.push({ id, motivo });
        vistos.add(id);
      }
    }
    return saida.slice(0, MM.N_RECOMENDACOES);
  };

  /** Texto enviado para a IA: perfil e candidatos, com os dados do TMDB. */
  MM.montarPrompt = function (perfil, candidatos, detalhesPorId, extras) {
    const desc = (f) => {
      const d = detalhesPorId[f.id] || f;
      const nome = d.title === d.original_title ? d.title : d.title + " (" + d.original_title + ")";
      const dirs = MM.diretoresDe(d).map((x) => x.name).slice(0, 2).join(" e ") || "?";
      const elenco = ((d.credits && d.credits.cast) || []).slice(0, 3).map((x) => x.name).join(", ") || "?";
      const gens = d.genres ? d.genres.map((g) => MM.GENEROS[g.id] || g.name) : MM.nomesGeneros(d.genre_ids);
      return nome + ", " + (MM.ano(d) || "ano desconhecido") + " | " + gens.join(", ") +
        " | nota " + MM.formatarNota(d.vote_average) + " | direção: " + dirs + " | elenco: " + elenco;
    };
    const linhas = ["Perfil da pessoa, com dados do TMDB:"];
    if (perfil.ator) linhas.push("- Ator/atriz favorito(a): " + perfil.ator.name + " (conhecido(a) por: " + (extras.conhecidosAtor || []).join(", ") + ")");
    if (perfil.diretor) linhas.push("- Diretor(a) favorito(a): " + perfil.diretor.name + " (filmes: " + (extras.conhecidosDiretor || []).join(", ") + ")");
    if (perfil.filme) linhas.push("- Filme favorito: " + desc(perfil.filme));
    const principais = Object.keys(perfil.pesos).sort((a, b) => perfil.pesos[b] - perfil.pesos[a]).slice(0, 4);
    linhas.push("- Gêneros que mais aparecem no gosto: " + MM.nomesGeneros(principais).join(", "));
    linhas.push("\nCandidatos (escolha SOMENTE entre eles, usando o id):");
    candidatos.forEach((c) => linhas.push("[" + c.filme.id + "] " + desc(c.filme)));
    linhas.push(
      "\nEscolha os " + MM.N_RECOMENDACOES + " candidatos que mais combinam com o perfil. " +
      "Varie: no máximo 2 do mesmo diretor e, se der, misture um filme mais conhecido com uma descoberta. " +
      "Para cada um, escreva em português do Brasil uma explicação de 1 ou 2 frases ligando o filme ao " +
      "gosto da pessoa, sem inventar fatos que não estejam nos dados.\n" +
      'Responda só com JSON, neste formato: {"recomendacoes": [{"id": 123, "motivo": "..."}]}'
    );
    return linhas.join("\n");
  };
})();
