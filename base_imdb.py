"""
Base de filmes do MovieMatch, montada a partir dos dados abertos do IMDb.

Os arquivos oficiais (https://datasets.imdbws.com/) são grandes demais para
carregar a cada vez que o programa abre. Por isso este módulo faz o trabalho
pesado uma vez só:

    1. baixa os arquivos .tsv.gz para a pasta dados/
    2. fica só com longas-metragens com um mínimo de votos
    3. junta notas, gêneros, direção, elenco e títulos em português
    4. salva uma base compacta em dados/base.pkl

Depois disso, o programa só carrega a base compacta, em poucos segundos.

Uso:
    python base_imdb.py                 # baixa o que faltar e monta a base
    python base_imdb.py --min-votos 5000
"""

import argparse
import csv
import os
import sys
import time
import urllib.request
from dataclasses import dataclass

import pandas as pd

PASTA = os.path.dirname(os.path.abspath(__file__))
PASTA_DADOS = os.path.join(PASTA, "dados")
ARQUIVO_BASE = os.path.join(PASTA_DADOS, "base.pkl")

URL_IMDB = "https://datasets.imdbws.com/"
ARQUIVOS = [
    "title.basics.tsv.gz",      # título, ano, duração, gêneros
    "title.ratings.tsv.gz",     # nota média e número de votos
    "title.crew.tsv.gz",        # quem dirigiu
    "title.principals.tsv.gz",  # elenco principal
    "name.basics.tsv.gz",       # nomes das pessoas
    "title.akas.tsv.gz",        # títulos alternativos (usamos os do Brasil)
]

MIN_VOTOS_PADRAO = 2000   # filmes com menos votos que isso ficam de fora
MAX_ELENCO = 8            # atores/atrizes guardados por filme (pela ordem dos créditos)
VERSAO_BASE = 1           # muda quando o formato da base muda
TAM_BLOCO = 1_000_000     # linhas lidas por vez dos arquivos grandes

# Os arquivos do IMDb usam TAB como separador, \N para valor vazio e
# têm aspas soltas nos títulos, então as aspas não podem ser interpretadas.
LEITURA = dict(sep="\t", na_values="\\N", keep_default_na=False,
               quoting=csv.QUOTE_NONE, dtype=str, compression="gzip")


@dataclass
class Base:
    """Tabelas já filtradas e prontas para o recomendador."""
    filmes: pd.DataFrame    # id, titulo, titulo_original, ano, duracao, generos, nota, votos
    direcao: pd.DataFrame   # id_filme, id_pessoa
    elenco: pd.DataFrame    # id_filme, id_pessoa, ordem
    pessoas: pd.DataFrame   # id_pessoa, nome
    titulos_br: pd.DataFrame  # id_filme, titulo


# ──────────────────────────────────────────────
#  Download
# ──────────────────────────────────────────────
def caminho(nome, pasta=PASTA_DADOS):
    return os.path.join(pasta, nome)


def arquivos_faltando(pasta=PASTA_DADOS):
    return [n for n in ARQUIVOS if not os.path.exists(caminho(n, pasta))]


def baixar_arquivos(pasta=PASTA_DADOS, avisar=print):
    """Baixa os arquivos do IMDb que ainda não estão na pasta."""
    os.makedirs(pasta, exist_ok=True)
    for nome in arquivos_faltando(pasta):
        destino = caminho(nome, pasta)
        temporario = destino + ".parcial"
        avisar(f"Baixando {nome}...")
        inicio = time.time()

        def progresso(blocos, tam_bloco, total):
            if total > 0:
                feito = min(blocos * tam_bloco, total)
                sys.stdout.write(f"\r  {feito / 1e6:,.0f} de {total / 1e6:,.0f} MB")
                sys.stdout.flush()

        urllib.request.urlretrieve(URL_IMDB + nome, temporario, progresso)
        os.replace(temporario, destino)  # só vale se o download terminou
        sys.stdout.write(f"\r  pronto em {time.time() - inicio:.0f} s{' ' * 20}\n")


# ──────────────────────────────────────────────
#  Montagem da base
# ──────────────────────────────────────────────
def _ler_em_blocos(arquivo, colunas, filtro):
    """Lê um arquivo grande aos poucos e guarda só as linhas que passam no filtro."""
    partes = []
    for bloco in pd.read_csv(arquivo, usecols=colunas, chunksize=TAM_BLOCO, **LEITURA):
        partes.append(filtro(bloco))
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=colunas)


def montar_base(pasta=PASTA_DADOS, min_votos=MIN_VOTOS_PADRAO, avisar=print):
    """Lê os arquivos brutos do IMDb e devolve uma Base filtrada."""
    faltando = arquivos_faltando(pasta)
    if faltando:
        raise FileNotFoundError("Arquivos do IMDb faltando: " + ", ".join(faltando))

    avisar("1/6 Notas e votos")
    notas = pd.read_csv(caminho("title.ratings.tsv.gz", pasta), **LEITURA)
    notas["votos"] = pd.to_numeric(notas["numVotes"], errors="coerce").fillna(0).astype(int)
    notas["nota"] = pd.to_numeric(notas["averageRating"], errors="coerce")
    notas = notas[notas["votos"] >= min_votos]
    com_votos = set(notas["tconst"])

    avisar("2/6 Filmes")
    filmes = _ler_em_blocos(
        caminho("title.basics.tsv.gz", pasta),
        ["tconst", "titleType", "primaryTitle", "originalTitle", "isAdult",
         "startYear", "runtimeMinutes", "genres"],
        lambda b: b[(b["titleType"] == "movie") & (b["isAdult"] != "1")
                    & b["tconst"].isin(com_votos)],
    )
    filmes = filmes.merge(notas[["tconst", "nota", "votos"]], on="tconst")
    filmes = pd.DataFrame({
        "id": filmes["tconst"],
        "titulo": filmes["primaryTitle"],
        "titulo_original": filmes["originalTitle"].fillna(filmes["primaryTitle"]),
        "ano": pd.to_numeric(filmes["startYear"], errors="coerce").astype("Int64"),
        "duracao": pd.to_numeric(filmes["runtimeMinutes"], errors="coerce").astype("Int64"),
        "generos": filmes["genres"].fillna("").map(lambda g: tuple(g.split(",")) if g else ()),
        "nota": filmes["nota"],
        "votos": filmes["votos"],
    }).sort_values("votos", ascending=False).reset_index(drop=True)
    ids_filmes = set(filmes["id"])

    avisar("3/6 Direção")
    crew = _ler_em_blocos(
        caminho("title.crew.tsv.gz", pasta), ["tconst", "directors"],
        lambda b: b[b["tconst"].isin(ids_filmes) & b["directors"].notna()],
    )
    direcao = (crew.assign(id_pessoa=crew["directors"].str.split(","))
                   .explode("id_pessoa")
                   .rename(columns={"tconst": "id_filme"})[["id_filme", "id_pessoa"]]
                   .reset_index(drop=True))

    avisar("4/6 Elenco (é o arquivo maior, pode levar alguns minutos)")
    elenco = _ler_em_blocos(
        caminho("title.principals.tsv.gz", pasta),
        ["tconst", "ordering", "nconst", "category"],
        lambda b: b[b["tconst"].isin(ids_filmes) & b["category"].isin(["actor", "actress"])],
    )
    elenco["ordem"] = pd.to_numeric(elenco["ordering"], errors="coerce").fillna(99).astype(int)
    elenco = (elenco.sort_values(["tconst", "ordem"])
                    .groupby("tconst").head(MAX_ELENCO)
                    .rename(columns={"tconst": "id_filme", "nconst": "id_pessoa"})
                    [["id_filme", "id_pessoa", "ordem"]].reset_index(drop=True))

    avisar("5/6 Nomes")
    ids_pessoas = set(direcao["id_pessoa"]) | set(elenco["id_pessoa"])
    pessoas = _ler_em_blocos(
        caminho("name.basics.tsv.gz", pasta), ["nconst", "primaryName"],
        lambda b: b[b["nconst"].isin(ids_pessoas)],
    ).rename(columns={"nconst": "id_pessoa", "primaryName": "nome"})

    avisar("6/6 Títulos em português")
    akas = _ler_em_blocos(
        caminho("title.akas.tsv.gz", pasta), ["titleId", "ordering", "title", "region", "types"],
        lambda b: b[(b["region"] == "BR") & b["titleId"].isin(ids_filmes)],
    )
    # Um filme pode ter vários títulos no Brasil (de TV, de trabalho...). O marcado
    # como "imdbDisplay" é o oficial, então ele vem primeiro e é o que aparece na tela.
    # Os outros continuam valendo para a busca.
    akas["oficial"] = akas["types"].fillna("").str.contains("imdbDisplay")
    akas["ordem"] = pd.to_numeric(akas["ordering"], errors="coerce")
    titulos_br = (akas.sort_values(["titleId", "oficial", "ordem"], ascending=[True, False, True])
                      .rename(columns={"titleId": "id_filme", "title": "titulo"})
                      [["id_filme", "titulo"]].dropna().drop_duplicates()
                      .reset_index(drop=True))

    return Base(filmes, direcao, elenco, pessoas, titulos_br)


def salvar_base(base, arquivo=ARQUIVO_BASE, min_votos=MIN_VOTOS_PADRAO):
    os.makedirs(os.path.dirname(arquivo), exist_ok=True)
    pd.to_pickle({"versao": VERSAO_BASE, "min_votos": min_votos, "base": base}, arquivo)


def carregar_base(arquivo=ARQUIVO_BASE):
    """Carrega a base compacta. Levanta FileNotFoundError se ela ainda não foi montada."""
    if not os.path.exists(arquivo):
        raise FileNotFoundError(
            "A base de filmes ainda não foi preparada.\n"
            "Rode uma vez no terminal:  python base_imdb.py"
        )
    pacote = pd.read_pickle(arquivo)
    if pacote.get("versao") != VERSAO_BASE:
        raise FileNotFoundError(
            "A base de filmes é de uma versão antiga do programa.\n"
            "Monte de novo com:  python base_imdb.py --refazer"
        )
    return pacote["base"]


def preparar(pasta=PASTA_DADOS, min_votos=MIN_VOTOS_PADRAO, refazer=False, avisar=print):
    """Baixa o que faltar, monta e salva a base. Devolve a Base pronta."""
    arquivo = os.path.join(pasta, "base.pkl")
    if os.path.exists(arquivo) and not refazer:
        avisar(f"A base já existe em {arquivo}. Use --refazer para montar de novo.")
        return carregar_base(arquivo)
    baixar_arquivos(pasta, avisar)
    inicio = time.time()
    base = montar_base(pasta, min_votos, avisar)
    salvar_base(base, arquivo, min_votos)
    avisar(f"\nBase pronta em {time.time() - inicio:.0f} s: {len(base.filmes):,} filmes, "
           f"{len(base.pessoas):,} pessoas, {len(base.titulos_br):,} títulos em português.")
    return base


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Baixa os dados do IMDb e monta a base do MovieMatch.")
    parser.add_argument("--min-votos", type=int, default=MIN_VOTOS_PADRAO,
                        help=f"mínimo de votos no IMDb para o filme entrar (padrão: {MIN_VOTOS_PADRAO})")
    parser.add_argument("--refazer", action="store_true", help="monta a base de novo mesmo se ela já existir")
    parser.add_argument("--apagar-brutos", action="store_true",
                        help="apaga os arquivos .tsv.gz depois de montar a base (economiza mais de 1 GB)")
    args = parser.parse_args()

    preparar(min_votos=args.min_votos, refazer=args.refazer)
    if args.apagar_brutos:
        for nome in ARQUIVOS:
            if os.path.exists(caminho(nome)):
                os.remove(caminho(nome))
        print("Arquivos brutos apagados.")
