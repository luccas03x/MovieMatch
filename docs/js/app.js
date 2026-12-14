/*
 * Interface da versão web: formulário, chaves e exibição do resultado.
 */
(function () {
  "use strict";
  const MM = window.MM;
  const CONFIG = window.MM_CONFIG || {};
  const IMG = "https://image.tmdb.org/t/p/w342";
  const $ = (id) => document.getElementById(id);

  const ROTULOS = { ator: "Ator/atriz", diretor: "Direção", filme: "Filme" };
  const NOMES_CAMPO = { ator: "o ator ou atriz", diretor: "o diretor ou diretora", filme: "o filme" };

  // localStorage pode falhar (modo privado, bloqueios): nesse caso as chaves valem só até fechar a página.
  const memoria = {};
  const guardar = {
    ler: (k) => { try { return localStorage.getItem(k) || memoria[k] || ""; } catch (e) { return memoria[k] || ""; } },
    gravar: (k, v) => { memoria[k] = v; try { localStorage.setItem(k, v); } catch (e) { /* ignora */ } },
    apagar: (k) => { delete memoria[k]; try { localStorage.removeItem(k); } catch (e) { /* ignora */ } },
  };

  const chaveTMDB = () => CONFIG.TMDB_KEY || guardar.ler("mm_tmdb");
  const chaveIA = () => guardar.ler("mm_groq");

  let ocupado = false;

  // ── Chaves ─────────────────────────────────
  function atualizarChaves() {
    $("chave-tmdb").hidden = !!CONFIG.TMDB_KEY;
    const temIA = !!chaveIA();
    $("ia-estado").textContent = temIA ? "ligada" : "desligada";
    $("ia-estado").classList.toggle("ligada", temIA);
    $("ia-remover").hidden = !temIA;
    $("ia-input").value = "";
    $("ia-input").placeholder = temIA ? "Chave salva" : "gsk_...";
    $("tmdb-input").placeholder = guardar.ler("mm_tmdb") ? "Chave salva" : "Chave da API (v3)";
  }

  $("tmdb-salvar").addEventListener("click", () => {
    const v = $("tmdb-input").value.trim();
    if (v) { guardar.gravar("mm_tmdb", v); $("tmdb-input").value = ""; atualizarChaves(); }
  });
  $("ia-salvar").addEventListener("click", () => {
    const v = $("ia-input").value.trim();
    if (v) { guardar.gravar("mm_groq", v); atualizarChaves(); }
  });
  $("ia-remover").addEventListener("click", () => { guardar.apagar("mm_groq"); atualizarChaves(); });

  // ── Estados da tela ────────────────────────
  function status(texto) {
    $("status").hidden = !texto;
    $("status-texto").textContent = texto || "";
  }

  function travar(sim) {
    ocupado = sim;
    $("recomendar").disabled = sim;
    $("limpar").disabled = sim;
  }

  function el(tag, classe, texto) {
    const e = document.createElement(tag);
    if (classe) e.className = classe;
    if (texto != null) e.textContent = texto;
    return e;
  }

  function mostrarMensagem(texto, classe) {
    const saida = $("saida");
    saida.replaceChildren(el("p", classe || "aviso", texto));
  }

  // ── Resultado ──────────────────────────────
  function cartao(rec, n) {
    const d = rec.detalhes;
    const no = $("tpl-filme").content.firstElementChild.cloneNode(true);
    const poster = no.querySelector(".poster");
    if (d.poster_path) {
      const img = document.createElement("img");
      img.src = IMG + d.poster_path;
      img.alt = "Cartaz de " + d.title;
      img.loading = "lazy";
      img.onerror = () => { poster.classList.add("sem-imagem"); poster.textContent = d.title; };
      poster.append(img);
    } else {
      poster.classList.add("sem-imagem");
      poster.textContent = d.title;
    }
    no.querySelector(".numero").textContent = String(n).padStart(2, "0");
    no.querySelector(".titulo").textContent = d.title;
    if (d.original_title && d.original_title !== d.title) no.querySelector(".original").textContent = d.original_title;

    const meta = no.querySelector(".meta");
    const dirs = MM.diretoresDe(d).map((x) => x.name);
    const partes = [
      MM.ano(d),
      (d.genres || []).map((g) => MM.GENEROS[g.id] || g.name).slice(0, 3).join(", "),
      d.runtime ? d.runtime + " min" : null,
      "★ " + MM.formatarNota(d.vote_average) + " (" + MM.formatarVotos(d.vote_count || 0) + ")",
      dirs.length ? "direção: " + dirs.join(", ") : null,
    ].filter(Boolean);
    partes.forEach((p, i) => {
      if (i) meta.append(el("span", "ponto", "·"));
      meta.append(el("span", "item", String(p)));
    });

    no.querySelector(".motivo").textContent = rec.motivo;
    const links = no.querySelector(".links");
    const link = (texto, url) => {
      const a = el("a", null, texto);
      a.href = url; a.target = "_blank"; a.rel = "noopener";
      links.append(a);
    };
    link("Ver no TMDB ↗", "https://www.themoviedb.org/movie/" + d.id);
    if (d.imdb_id) link("Ver no IMDb ↗", "https://www.imdb.com/title/" + d.imdb_id + "/");
    return no;
  }

  function mostrarResultado(res) {
    const saida = $("saida");
    const frag = document.createDocumentFragment();

    if (res.entendidos.length) {
      const p = el("p", "entendi");
      p.append(el("span", "rotulo", "Entendi como"));
      res.entendidos.forEach(([campo, texto]) => {
        p.append(el("span", "rotulo", ROTULOS[campo]));
        p.append(el("strong", null, texto));
      });
      frag.append(p);
    }
    res.naoEncontrados.forEach(([campo, texto]) =>
      frag.append(el("p", "aviso", "Não encontrei " + NOMES_CAMPO[campo] + " “" + texto + "”. Confira a grafia.")));

    if (!res.recomendacoes.length) {
      frag.append(el("p", "erro", res.entendidos.length
        ? "Não achei candidatos bons o bastante. Tente outra combinação."
        : "Nada encontrado. Tente outro nome ou título."));
      saida.replaceChildren(frag);
      return;
    }
    if (res.aviso) frag.append(el("p", "aviso", res.aviso));

    const lista = el("div", "lista");
    res.recomendacoes.forEach((r, i) => lista.append(cartao(r, i + 1)));
    frag.append(lista);
    frag.append(el("p", "rodape-resultado", res.porIA
      ? "Escolhidos pela IA entre os melhores candidatos do TMDB"
      : "Seleção automática pela pontuação dos dados do TMDB"));
    saida.replaceChildren(frag);
  }

  // ── Ações ──────────────────────────────────
  async function recomendar(ev) {
    if (ev) ev.preventDefault();
    if (ocupado) return;
    const entradas = { ator: $("ator").value, diretor: $("diretor").value, filme: $("filme").value };
    if (!entradas.ator.trim() && !entradas.diretor.trim() && !entradas.filme.trim()) {
      mostrarMensagem("Preencha pelo menos um campo.", "erro");
      return;
    }
    if (!chaveTMDB()) {
      mostrarMensagem("Cole a chave do TMDB no painel ao lado para começar.", "erro");
      $("tmdb-input").focus();
      return;
    }
    travar(true);
    $("saida").replaceChildren();
    try {
      const res = await MM.recomendar(entradas, {
        chaveTMDB: chaveTMDB(),
        chaveIA: chaveIA(),
        modelo: CONFIG.MODELO_IA || "openai/gpt-oss-20b",
        avisar: status,
      });
      mostrarResultado(res);
      if (window.matchMedia("(max-width: 860px)").matches) $("saida").scrollIntoView({ behavior: "smooth" });
    } catch (e) {
      console.error(e);
      mostrarMensagem(e instanceof MM.ErroTMDB ? e.message : "Erro inesperado: " + e.message, "erro");
    } finally {
      status("");
      travar(false);
    }
  }

  const telaInicial = $("saida").innerHTML;

  function limpar() {
    if (ocupado) return;
    ["ator", "diretor", "filme"].forEach((id) => { $(id).value = ""; });
    $("saida").innerHTML = telaInicial;
    $("ator").focus();
  }

  $("form").addEventListener("submit", recomendar);
  $("limpar").addEventListener("click", limpar);
  // Botões de exemplo (delegado, porque a tela inicial volta ao limpar)
  $("saida").addEventListener("click", (ev) => {
    const b = ev.target.closest(".exemplo");
    if (!b) return;
    $("ator").value = b.dataset.ator;
    $("diretor").value = b.dataset.diretor;
    $("filme").value = b.dataset.filme;
    recomendar();
  });
  if (CONFIG.REPOSITORIO) $("link-repo").href = CONFIG.REPOSITORIO;

  atualizarChaves();
})();
