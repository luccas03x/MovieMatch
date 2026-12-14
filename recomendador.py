"""
Lógica de recomendação do MovieMatch (sem interface).

O caminho de uma recomendação é este:

    1. Encontrar na base do IMDb o ator, o diretor e o filme que a pessoa digitou
       (aceita título em português, sem acento, com erro de digitação leve e com ano).
    2. Montar o perfil de gosto: gêneros do filme favorito, gêneros mais comuns
       nos filmes do ator e do diretor, época e pessoas envolvidas.
    3. Pontuar todos os filmes da base contra esse perfil e separar os melhores
       candidatos, com variedade de diretores.
    4. Mandar o perfil e a lista de candidatos para a IA, que escolhe 3 filmes
       SÓ dessa lista e explica cada escolha. A resposta é conferida: um filme
       que não está na lista é descartado.
    5. Sem chave da API, ou se a IA falhar, os 3 melhores da pontuação são
       usados, com uma explicação montada a partir dos próprios dados.
"""

import difflib
import json
import math
import os
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field

MODELO_PADRAO = "openai/gpt-oss-20b"
N_CANDIDATOS = 25        # quantos filmes vão para a IA escolher
N_RECOMENDACOES = 3
NOTA_MINIMA = 6.0        # candidatos abaixo disso não entram
MAX_POR_DIRETOR = 4      # variedade na lista de candidatos

GENEROS_PT = {
    "Action": "Ação", "Adventure": "Aventura", "Animation": "Animação",
    "Biography": "Biografia", "Comedy": "Comédia", "Crime": "Crime",
    "Documentary": "Documentário", "Drama": "Drama", "Family": "Família",
    "Fantasy": "Fantasia", "Film-Noir": "Noir", "History": "História",
    "Horror": "Terror", "Music": "Música", "Musical": "Musical",
    "Mystery": "Mistério", "Romance": "Romance", "Sci-Fi": "Ficção científica",
    "Sport": "Esporte", "Thriller": "Suspense", "War": "Guerra",
    "Western": "Faroeste", "News": "Notícias", "Reality-TV": "Reality",
    "Talk-Show": "Talk show", "Game-Show": "Game show", "Adult": "Adulto",
    "Short": "Curta",
}


# ──────────────────────────────────────────────
#  Textos
# ──────────────────────────────────────────────
def normalizar(texto):
    """'O Poderoso Chefão!' -> 'o poderoso chefao' (sem acento, sem pontuação)."""
    texto = unicodedata.normalize("NFKD", str(texto).lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.replace("&", " e ")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", texto).split())


def _inteiro(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):  # ano vazio na base (pd.NA)
        return None


def generos_pt(generos):
    return ", ".join(GENEROS_PT.get(g, g) for g in generos)


def formatar_votos(votos):
    if votos >= 1_000_000:
        return f"{votos / 1_000_000:.1f} mi".replace(".", ",").replace(",0 ", " ") + " votos"
    if votos >= 1000:
        return f"{votos // 1000} mil votos"
    return f"{votos} votos"


def lista_natural(itens):
    itens = list(itens)
    if len(itens) <= 1:
        return "".join(itens)
    return ", ".join(itens[:-1]) + " e " + itens[-1]


# ──────────────────────────────────────────────
#  Estruturas de resultado
# ──────────────────────────────────────────────
@dataclass
class Perfil:
    ator: str = None          # id da pessoa no IMDb (nconst)
    diretor: str = None
    filme: str = None         # id do filme no IMDb (tconst)
    pesos_generos: dict = field(default_factory=dict)
    ano_referencia: int = None
    nao_encontrados: list = field(default_factory=list)  # [(campo, texto digitado)]

    @property
    def vazio(self):
        return not (self.ator or self.diretor or self.filme)


@dataclass
class Candidato:
    id: str
    pontos: float
    motivos: list


@dataclass
class Recomendacao:
    id: str
    titulo: str
    titulo_original: str
    ano: int
    generos: tuple
    nota: float
    votos: int
    diretores: list
    motivo: str

    @property
    def link(self):
        return f"https://www.imdb.com/title/{self.id}/"


@dataclass
class Resultado:
    perfil: Perfil
    entendidos: list              # [(campo, texto para mostrar)]
    recomendacoes: list
    por_ia: bool
    aviso: str = None             # algo que a pessoa precisa saber (ex.: IA indisponível)


# ──────────────────────────────────────────────
#  Recomendador
# ──────────────────────────────────────────────
class Recomendador:
    def __init__(self, base, cliente_ia=None, modelo=MODELO_PADRAO):
        self.cliente_ia = cliente_ia
        self.modelo = modelo
        self._indexar(base)

    # ── Índices ──────────────────────────────
    def _indexar(self, base):
        f = base.filmes
        self.info = {
            r.id: {"titulo": r.titulo, "titulo_original": r.titulo_original,
                   "ano": _inteiro(r.ano),
                   "generos": tuple(r.generos), "nota": float(r.nota), "votos": int(r.votos)}
            for r in f.itertuples(index=False)
        }
        self.nome = dict(zip(base.pessoas["id_pessoa"], base.pessoas["nome"]))

        self.diretores_de = defaultdict(list)
        self.dirigidos_por = defaultdict(list)
        for id_filme, id_pessoa in zip(base.direcao["id_filme"], base.direcao["id_pessoa"]):
            if id_filme in self.info:
                self.diretores_de[id_filme].append(id_pessoa)
                self.dirigidos_por[id_pessoa].append(id_filme)

        self.elenco_de = defaultdict(list)
        self.atuados_por = defaultdict(list)
        for id_filme, id_pessoa in zip(base.elenco.sort_values("ordem")["id_filme"],
                                       base.elenco.sort_values("ordem")["id_pessoa"]):
            if id_filme in self.info:
                self.elenco_de[id_filme].append(id_pessoa)
                self.atuados_por[id_pessoa].append(id_filme)

        # Título brasileiro para mostrar: o primeiro título BR da base.
        self.titulo_br = {}
        for id_filme, titulo in zip(base.titulos_br["id_filme"], base.titulos_br["titulo"]):
            if id_filme in self.info:
                self.titulo_br.setdefault(id_filme, titulo)

        # Busca de filmes por título (inglês, original e todos os títulos do Brasil).
        self.indice_filmes = defaultdict(set)
        for id_filme, d in self.info.items():
            for t in (d["titulo"], d["titulo_original"]):
                self.indice_filmes[normalizar(t)].add(id_filme)
        for id_filme, titulo in zip(base.titulos_br["id_filme"], base.titulos_br["titulo"]):
            if id_filme in self.info:
                self.indice_filmes[normalizar(titulo)].add(id_filme)

        # Busca de pessoas, separada por papel.
        self.indice_atores = defaultdict(set)
        self.indice_diretores = defaultdict(set)
        for id_pessoa in self.atuados_por:
            if id_pessoa in self.nome:
                self.indice_atores[normalizar(self.nome[id_pessoa])].add(id_pessoa)
        for id_pessoa in self.dirigidos_por:
            if id_pessoa in self.nome:
                self.indice_diretores[normalizar(self.nome[id_pessoa])].add(id_pessoa)

        # Importância de cada pessoa = soma dos votos dos seus filmes.
        # Serve para desempatar nomes iguais ou buscas parciais ("Nolan").
        self.fama = Counter()
        for id_pessoa, ids in list(self.atuados_por.items()) + list(self.dirigidos_por.items()):
            self.fama[id_pessoa] += sum(self.info[i]["votos"] for i in ids)

    # ── Busca ────────────────────────────────
    @staticmethod
    def _procurar(texto, indice, peso):
        chave = normalizar(texto)
        if not chave:
            return None
        if chave in indice:
            return max(indice[chave], key=peso)
        # Parte do nome, com palavras inteiras: "nolan" acha "christopher nolan".
        achados = set()
        for k, ids in indice.items():
            if f" {chave} " in f" {k} ":
                achados |= ids
        if achados:
            return max(achados, key=peso)
        # Erro de digitação: "Interestelr", "Cate Blanchet".
        parecidos = difflib.get_close_matches(chave, indice.keys(), n=5, cutoff=0.82)
        if parecidos:
            return max(set().union(*(indice[k] for k in parecidos)), key=peso)
        # Erro de digitação numa palavra só: "Tarantno" -> "quentin tarantino".
        if " " not in chave and len(chave) >= 4:
            palavras = defaultdict(set)
            for k, ids in indice.items():
                for palavra in k.split():
                    if len(palavra) >= 4:
                        palavras[palavra] |= ids
            parecidas = difflib.get_close_matches(chave, palavras.keys(), n=3, cutoff=0.85)
            if parecidas:
                return max(set().union(*(palavras[w] for w in parecidas)), key=peso)
        return None

    def buscar_filme(self, texto):
        votos = lambda i: self.info[i]["votos"]
        achado = self._procurar(texto, self.indice_filmes, votos)
        if achado:
            return achado
        # "Matrix 1999" ou "Matrix (1999)": tenta de novo sem o ano e filtra por ele.
        m = re.match(r"^(.*?)[\s(]*((?:18|19|20)\d\d)\)?\s*$", texto.strip())
        if m and m.group(1).strip():
            ano = int(m.group(2))
            indice_ano = defaultdict(set)
            for k, ids in self.indice_filmes.items():
                do_ano = {i for i in ids if self.info[i]["ano"] == ano}
                if do_ano:
                    indice_ano[k] = do_ano
            return self._procurar(m.group(1), indice_ano, votos)
        return None

    def buscar_ator(self, texto):
        return self._procurar(texto, self.indice_atores, lambda p: self.fama[p])

    def buscar_diretor(self, texto):
        return self._procurar(texto, self.indice_diretores, lambda p: self.fama[p])

    # ── Perfil ───────────────────────────────
    def titulo(self, id_filme):
        return self.titulo_br.get(id_filme) or self.info[id_filme]["titulo"]

    def montar_perfil(self, ator="", diretor="", filme=""):
        p = Perfil()
        for campo, texto, busca in (("ator", ator, self.buscar_ator),
                                    ("diretor", diretor, self.buscar_diretor),
                                    ("filme", filme, self.buscar_filme)):
            if texto.strip():
                achado = busca(texto)
                if achado:
                    setattr(p, campo, achado)
                else:
                    p.nao_encontrados.append((campo, texto.strip()))

        pesos = Counter()
        anos = []
        if p.filme:
            for g in self.info[p.filme]["generos"]:
                pesos[g] += 3
            anos.append(self.info[p.filme]["ano"])
        for pessoa, filmes in ((p.ator, self.atuados_por), (p.diretor, self.dirigidos_por)):
            if not pessoa:
                continue
            ids = sorted(filmes[pessoa], key=lambda i: -self.info[i]["votos"])[:15]
            contagem = Counter(g for i in ids for g in self.info[i]["generos"])
            for g, n in contagem.items():
                pesos[g] += 2 * n / len(ids)
            anos += [self.info[i]["ano"] for i in ids[:5]]

        maior = max(pesos.values(), default=0)
        p.pesos_generos = {g: v / maior for g, v in pesos.items()} if maior else {}
        anos = sorted(a for a in anos if a)
        p.ano_referencia = anos[len(anos) // 2] if anos else None
        return p

    def entendidos(self, p):
        """Como cada campo foi interpretado, para mostrar na tela."""
        saida = []
        if p.ator:
            saida.append(("ator", self.nome[p.ator]))
        if p.diretor:
            saida.append(("diretor", self.nome[p.diretor]))
        if p.filme:
            ano = self.info[p.filme]["ano"]
            saida.append(("filme", self.titulo(p.filme) + (f" ({ano})" if ano else "")))
        return saida

    # ── Pontuação ────────────────────────────
    def pontuar(self, id_filme, p):
        d = self.info[id_filme]
        motivos = []
        gens = d["generos"]
        # Semelhança de cosseno entre os gêneros do filme e o perfil. Assim um filme
        # marcado só como "Drama" não ganha nota máxima só por ter um gênero.
        norma = math.sqrt(sum(v * v for v in p.pesos_generos.values())) or 1
        sim = sum(p.pesos_generos.get(g, 0) for g in gens) / (math.sqrt(len(gens)) * norma) if gens else 0
        pontos = 0.45 * sim

        if p.ator and p.ator in self.elenco_de[id_filme]:
            pontos += 0.30
            motivos.append(f"Tem {self.nome[p.ator]} no elenco.")
        if p.diretor and p.diretor in self.diretores_de[id_filme]:
            pontos += 0.30
            motivos.append(f"Dirigido por {self.nome[p.diretor]}.")
        if p.filme:
            mesmos_dir = set(self.diretores_de[id_filme]) & set(self.diretores_de[p.filme])
            mesmos_dir.discard(p.diretor)
            if mesmos_dir:
                pontos += 0.15
                nomes = lista_natural(self.nome.get(x, "?") for x in mesmos_dir)
                motivos.append(f"É de {nomes}, o mesmo diretor de {self.titulo(p.filme)}.")
            mesmo_elenco = (set(self.elenco_de[id_filme][:5]) & set(self.elenco_de[p.filme][:5])) - {p.ator}
            if mesmo_elenco:
                pontos += 0.07 * min(len(mesmo_elenco), 2)
                nomes = lista_natural(sorted(self.nome.get(x, "?") for x in mesmo_elenco)[:2])
                motivos.append(f"Tem {nomes}, também de {self.titulo(p.filme)}.")

        comuns = [g for g in gens if p.pesos_generos.get(g, 0) >= 0.5]
        if comuns:
            motivos.append(f"Mesma linha de {lista_natural(GENEROS_PT.get(g, g) for g in comuns).lower()}.")

        if p.ano_referencia and d["ano"]:
            pontos += 0.08 * math.exp(-abs(d["ano"] - p.ano_referencia) / 20)
        pontos += 0.20 * min(max((d["nota"] - 6) / 3, 0), 1)
        pontos += 0.10 * min(max((math.log10(max(d["votos"], 1)) - 3.3) / 3, 0), 1)
        return Candidato(id_filme, pontos, motivos)

    def candidatos(self, p, n=N_CANDIDATOS):
        """Os n filmes mais próximos do perfil, sem repetir demais o mesmo diretor."""
        todos = [self.pontuar(i, p) for i, d in self.info.items()
                 if i != p.filme and d["nota"] >= NOTA_MINIMA]
        todos.sort(key=lambda c: -c.pontos)
        escolhidos, por_diretor = [], Counter()
        for c in todos:
            dirs = self.diretores_de[c.id]
            if any(por_diretor[x] >= MAX_POR_DIRETOR for x in dirs):
                continue
            escolhidos.append(c)
            por_diretor.update(dirs)
            if len(escolhidos) == n:
                break
        return escolhidos

    # ── IA ───────────────────────────────────
    def _descrever_filme(self, id_filme):
        d = self.info[id_filme]
        nome_br = self.titulo(id_filme)
        nome = nome_br if nome_br == d["titulo"] else f"{nome_br} ({d['titulo']})"
        dirs = lista_natural(self.nome.get(x, "?") for x in self.diretores_de[id_filme][:2])
        elenco = ", ".join(self.nome.get(x, "?") for x in self.elenco_de[id_filme][:3])
        ano = d["ano"] or "ano desconhecido"
        return (f"{nome}, {ano} | {generos_pt(d['generos'])} | nota {d['nota']:.1f} "
                f"| direção: {dirs or '?'} | elenco: {elenco or '?'}")

    def montar_prompt(self, p, candidatos):
        linhas = ["Perfil da pessoa, com dados do IMDb:"]
        if p.ator:
            top = sorted(self.atuados_por[p.ator], key=lambda i: -self.info[i]["votos"])[:5]
            linhas.append(f"- Ator/atriz favorito(a): {self.nome[p.ator]} "
                          f"(conhecido(a) por: {', '.join(self.titulo(i) for i in top)})")
        if p.diretor:
            top = sorted(self.dirigidos_por[p.diretor], key=lambda i: -self.info[i]["votos"])[:5]
            linhas.append(f"- Diretor(a) favorito(a): {self.nome[p.diretor]} "
                          f"(filmes: {', '.join(self.titulo(i) for i in top)})")
        if p.filme:
            linhas.append(f"- Filme favorito: {self._descrever_filme(p.filme)}")
        principais = sorted(p.pesos_generos, key=lambda g: -p.pesos_generos[g])[:4]
        linhas.append(f"- Gêneros que mais aparecem no gosto: {generos_pt(principais)}")

        linhas.append("\nCandidatos (escolha SOMENTE entre eles, usando o id):")
        for c in candidatos:
            linhas.append(f"[{c.id}] {self._descrever_filme(c.id)}")

        linhas.append(
            f"\nEscolha os {N_RECOMENDACOES} candidatos que mais combinam com o perfil. "
            "Varie: no máximo 2 do mesmo diretor e, se der, misture um filme mais conhecido "
            "com uma descoberta. Para cada um, escreva em português do Brasil uma explicação "
            "de 1 ou 2 frases ligando o filme ao gosto da pessoa, sem inventar fatos que não "
            "estejam nos dados.\n"
            'Responda só com JSON, neste formato: {"recomendacoes": '
            '[{"id": "tt...", "motivo": "..."}]}'
        )
        return "\n".join(linhas)

    @staticmethod
    def ler_resposta_ia(texto, ids_validos):
        """Extrai [(id, motivo)] da resposta da IA, descartando ids fora da lista."""
        if not texto:
            return []
        try:
            dados = json.loads(texto)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", texto, re.S)
            if not m:
                return []
            try:
                dados = json.loads(m.group(0))
            except json.JSONDecodeError:
                return []
        itens = dados.get("recomendacoes", []) if isinstance(dados, dict) else dados
        saida, vistos = [], set()
        for item in itens if isinstance(itens, list) else []:
            if not isinstance(item, dict):
                continue
            id_filme = str(item.get("id", "")).strip()
            motivo = str(item.get("motivo", "")).strip()
            if id_filme in ids_validos and id_filme not in vistos and motivo:
                saida.append((id_filme, motivo))
                vistos.add(id_filme)
        return saida[:N_RECOMENDACOES]

    def _perguntar_ia(self, p, candidatos):
        resposta = self.cliente_ia.chat.completions.create(
            model=self.modelo,
            messages=[
                {"role": "system", "content": "Você é um curador de cinema que faz "
                 "recomendações personalizadas e responde sempre em JSON válido."},
                {"role": "user", "content": self.montar_prompt(p, candidatos)},
            ],
            temperature=0.6,
        )
        return resposta.choices[0].message.content

    # ── Recomendação completa ────────────────
    def motivo_automatico(self, c):
        d = self.info[c.id]
        partes = c.motivos[:2] or [f"Um dos destaques de {generos_pt(d['generos'][:2]).lower()}."]
        nota = f"{d['nota']:.1f}".replace(".", ",")
        return " ".join(partes) + f" Nota {nota} no IMDb."

    def _favoritos_em(self, id_filme, p):
        """Quais pessoas favoritas (ator, diretor) estão neste filme."""
        return ([("ator", p.ator)] if p.ator and p.ator in self.elenco_de[id_filme] else []) + \
               ([("diretor", p.diretor)] if p.diretor and p.diretor in self.diretores_de[id_filme] else [])

    def _escolher_sem_ia(self, candidatos, p, ja_escolhidos=()):
        escolhidos = list(ja_escolhidos)
        usados = {i for i, _ in escolhidos}
        dirs_usados = Counter(x for i, _ in escolhidos for x in self.diretores_de[i])
        favs_usados = Counter(f for i, _ in escolhidos for f in self._favoritos_em(i, p))
        # Primeira passada: diretores diferentes e no máximo 2 filmes da mesma pessoa
        # favorita, para misturar filmes dela com descobertas. Se faltar, afrouxa.
        for limite_dir, limite_fav in ((1, 2), (N_RECOMENDACOES, N_RECOMENDACOES)):
            for c in candidatos:
                if len(escolhidos) == N_RECOMENDACOES:
                    return escolhidos
                dirs = self.diretores_de[c.id]
                favs = self._favoritos_em(c.id, p)
                # O diretor favorito é limitado por limite_fav, não por limite_dir.
                if (c.id in usados or any(dirs_usados[x] >= limite_dir for x in dirs if x != p.diretor)
                        or any(favs_usados[f] >= limite_fav for f in favs)):
                    continue
                escolhidos.append((c.id, self.motivo_automatico(c)))
                usados.add(c.id)
                dirs_usados.update(dirs)
                favs_usados.update(favs)
        return escolhidos

    def recomendar(self, ator="", diretor="", filme=""):
        p = self.montar_perfil(ator, diretor, filme)
        if p.vazio:
            return Resultado(p, [], [], por_ia=False)

        candidatos = self.candidatos(p)
        aviso = None
        escolhas = []
        if self.cliente_ia is not None:
            try:
                texto = self._perguntar_ia(p, candidatos)
                escolhas = self.ler_resposta_ia(texto, {c.id for c in candidatos})
                if not escolhas:
                    aviso = "A IA respondeu num formato inesperado. Mostrando a seleção automática."
            except Exception as erro:  # rede, chave inválida, limite de uso...
                aviso = f"Não foi possível falar com a IA ({erro.__class__.__name__}). Mostrando a seleção automática."
        por_ia = bool(escolhas)
        if len(escolhas) < N_RECOMENDACOES:
            escolhas = self._escolher_sem_ia(candidatos, p, escolhas)

        recs = []
        for id_filme, motivo in escolhas:
            d = self.info[id_filme]
            recs.append(Recomendacao(
                id=id_filme, titulo=self.titulo(id_filme), titulo_original=d["titulo_original"],
                ano=d["ano"], generos=d["generos"], nota=d["nota"], votos=d["votos"],
                diretores=[self.nome.get(x, "?") for x in self.diretores_de[id_filme]],
                motivo=motivo,
            ))
        return Resultado(p, self.entendidos(p), recs, por_ia, aviso)


# ──────────────────────────────────────────────
#  Configuração da IA
# ──────────────────────────────────────────────
def carregar_env(arquivo):
    """Lê um arquivo .env simples (CHAVE=valor) sem sobrescrever o que já existe."""
    if not os.path.exists(arquivo):
        return
    with open(arquivo, encoding="utf-8") as f:
        for linha in f:
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            chave, valor = linha.split("=", 1)
            os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


def criar_cliente_ia():
    """Devolve (cliente, modelo, aviso). O cliente é None quando não há como usar a IA."""
    modelo = os.getenv("GROQ_MODEL", MODELO_PADRAO)
    chave = os.getenv("GROQ_API_KEY", "").strip()
    if not chave:
        return None, modelo, "Sem GROQ_API_KEY: as recomendações vêm só da pontuação dos dados."
    try:
        from groq import Groq
    except ImportError:
        return None, modelo, "Biblioteca groq não instalada (pip install -r requirements.txt)."
    return Groq(api_key=chave, timeout=40), modelo, None
