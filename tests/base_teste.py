"""
Cria uma mini base do IMDb, no mesmo formato dos arquivos oficiais, para os testes.

Os ids (tt9..., nm9...) são inventados e as notas e votos são aproximados:
servem só para testar o programa sem baixar os arquivos reais.
"""

import gzip
import os

PESSOAS = {
    "D01": "David Fincher", "D02": "Christopher Nolan", "D03": "Alfonso Cuarón",
    "D04": "Quentin Tarantino", "D05": "Francis Ford Coppola", "D06": "Lana Wachowski",
    "D07": "Lilly Wachowski", "D08": "Todd Haynes", "D09": "Woody Allen",
    "D10": "Martin Scorsese", "D11": "Denis Villeneuve", "D12": "Fernando Meirelles",
    "D13": "Walter Salles", "D14": "Kleber Mendonça Filho", "D15": "Bong Joon Ho",
    "D16": "Alejandro G. Iñárritu", "D17": "Dan Gilroy", "D18": "Diretor Teste",
    "A01": "Brad Pitt", "A02": "Edward Norton", "A03": "Morgan Freeman",
    "A04": "Cate Blanchett", "A05": "Leonardo DiCaprio", "A06": "Christian Bale",
    "A07": "Heath Ledger", "A08": "Matthew McConaughey", "A09": "Anne Hathaway",
    "A10": "Clive Owen", "A11": "Sandra Bullock", "A12": "Gael García Bernal",
    "A13": "Diego Luna", "A14": "Ben Affleck", "A15": "Rosamund Pike",
    "A16": "Jake Gyllenhaal", "A17": "Jesse Eisenberg", "A18": "Rooney Mara",
    "A19": "Keanu Reeves", "A20": "Carrie-Anne Moss", "A21": "Laurence Fishburne",
    "A22": "Marlon Brando", "A23": "Al Pacino", "A24": "John Travolta",
    "A25": "Samuel L. Jackson", "A26": "Uma Thurman", "A27": "Guy Pearce",
    "A28": "Hugh Jackman", "A29": "Ryan Gosling", "A30": "Fernanda Montenegro",
    "A31": "Alexandre Rodrigues", "A32": "Sônia Braga", "A33": "Song Kang-ho",
    "A34": "Amy Adams", "A35": "Cillian Murphy", "A36": "Joseph Gordon-Levitt",
    "A37": "Yalitza Aparicio", "A38": "Mark Ruffalo", "A39": "Robert Downey Jr.",
    "A40": "Fernanda Torres", "A41": "Selton Mello",
}

# tipo, título, título original, ano, minutos, gêneros, nota, votos, diretores, elenco, títulos BR
TITULOS = [
    ("movie", "Fight Club", None, 1999, 139, "Drama", 8.8, 2_400_000, "D01", "A01 A02", ["Clube da Luta"]),
    ("movie", "Se7en", None, 1995, 127, "Crime,Drama,Mystery", 8.6, 1_900_000, "D01", "A03 A01", ["Seven: Os Sete Crimes Capitais"]),
    ("movie", "Zodiac", None, 2007, 157, "Crime,Drama,Mystery", 7.7, 650_000, "D01", "A16 A38 A39", ["Zodíaco"]),
    ("movie", "Gone Girl", None, 2014, 149, "Drama,Mystery,Thriller", 8.1, 1_100_000, "D01", "A14 A15", ["Garota Exemplar"]),
    ("movie", "The Social Network", None, 2010, 120, "Biography,Drama", 7.8, 800_000, "D01", "A17 A18", ["A Rede Social"]),
    ("movie", "The Girl with the Dragon Tattoo", None, 2011, 158, "Crime,Drama,Mystery", 7.8, 500_000, "D01", "A18", ["Millennium: Os Homens que Não Amavam as Mulheres"]),
    ("movie", "Memento", None, 2000, 113, "Mystery,Thriller", 8.4, 1_400_000, "D02", "A27", ["Amnésia"]),
    ("movie", "The Prestige", None, 2006, 130, "Drama,Mystery,Sci-Fi", 8.5, 1_500_000, "D02", "A06 A28", ["O Grande Truque"]),
    ("movie", "The Dark Knight", None, 2008, 152, "Action,Crime,Drama", 9.0, 3_000_000, "D02", "A06 A07", ["Batman: O Cavaleiro das Trevas"]),
    ("movie", "Inception", None, 2010, 148, "Action,Adventure,Sci-Fi", 8.8, 2_700_000, "D02", "A05 A36", ["A Origem"]),
    ("movie", "Interstellar", None, 2014, 169, "Adventure,Drama,Sci-Fi", 8.7, 2_300_000, "D02", "A08 A09", ["Interestelar"]),
    ("movie", "Batman Begins", None, 2005, 140, "Action,Crime,Drama", 8.2, 1_600_000, "D02", "A06 A35", []),
    ("movie", "Oppenheimer", None, 2023, 180, "Biography,Drama,History", 8.3, 900_000, "D02", "A35 A39", []),
    ("movie", "Children of Men", None, 2006, 109, "Action,Drama,Sci-Fi", 7.9, 560_000, "D03", "A10", ["Filhos da Esperança"]),
    ("movie", "Gravity", None, 2013, 91, "Drama,Sci-Fi,Thriller", 7.7, 900_000, "D03", "A11", ["Gravidade"]),
    ("movie", "Roma", None, 2018, 135, "Drama", 7.7, 180_000, "D03", "A37", ["Roma"]),
    ("movie", "And Your Mother Too", "Y tu mamá también", 2001, 106, "Drama", 7.6, 130_000, "D03", "A12 A13", ["E Sua Mãe Também"]),
    ("movie", "Pulp Fiction", None, 1994, 154, "Crime,Drama", 8.8, 2_300_000, "D04", "A24 A25 A26", ["Pulp Fiction: Tempo de Violência"]),
    ("movie", "Kill Bill: Vol. 1", None, 2003, 111, "Action,Crime,Thriller", 8.2, 1_200_000, "D04", "A26", ["Kill Bill: Volume 1"]),
    ("movie", "The Godfather", None, 1972, 175, "Crime,Drama", 9.2, 2_100_000, "D05", "A22 A23", ["O Poderoso Chefão"]),
    ("movie", "The Matrix", None, 1999, 136, "Action,Sci-Fi", 8.7, 2_100_000, "D06 D07", "A19 A20 A21", ["Matrix"]),
    ("movie", "Carol", None, 2015, 118, "Drama,Romance", 7.2, 130_000, "D08", "A04 A18", ["Carol"]),
    ("movie", "Blue Jasmine", None, 2013, 98, "Comedy,Drama", 7.3, 220_000, "D09", "A04", ["Blue Jasmine"]),
    ("movie", "The Aviator", None, 2004, 170, "Biography,Drama", 7.5, 400_000, "D10", "A05 A04", ["O Aviador"]),
    ("movie", "Babel", None, 2006, 143, "Drama", 7.4, 330_000, "D16", "A01 A04 A12", ["Babel"]),
    ("movie", "Prisoners", None, 2013, 153, "Crime,Drama,Mystery", 8.1, 850_000, "D11", "A16", ["Os Suspeitos"]),
    ("movie", "Arrival", None, 2016, 116, "Drama,Mystery,Sci-Fi", 7.9, 800_000, "D11", "A34", ["A Chegada"]),
    ("movie", "Blade Runner 2049", None, 2017, 164, "Action,Drama,Mystery", 8.0, 700_000, "D11", "A29", ["Blade Runner 2049"]),
    ("movie", "Enemy", None, 2013, 91, "Mystery,Thriller", 6.9, 230_000, "D11", "A16", ["O Homem Duplicado"]),
    ("movie", "Nightcrawler", None, 2014, 117, "Crime,Drama,Thriller", 7.8, 600_000, "D17", "A16", ["O Abutre"]),
    ("movie", "City of God", "Cidade de Deus", 2002, 130, "Crime,Drama", 8.6, 850_000, "D12", "A31", ["Cidade de Deus"]),
    ("movie", "Central Station", "Central do Brasil", 1998, 110, "Drama", 8.0, 40_000, "D13", "A30", ["Central do Brasil"]),
    ("movie", "I'm Still Here", "Ainda Estou Aqui", 2024, 137, "Biography,Drama,History", 8.2, 90_000, "D13", "A40 A41", ["Ainda Estou Aqui"]),
    ("movie", "Aquarius", None, 2016, 146, "Drama", 7.4, 12_000, "D14", "A32", ["Aquarius"]),
    ("movie", "Parasite", "Gisaengchung", 2019, 132, "Drama,Thriller", 8.5, 1_000_000, "D15", "A33", ["Parasita"]),
    ("movie", "Memories of Murder", "Salinui chueok", 2003, 132, "Crime,Drama,Mystery", 8.1, 220_000, "D15", "A33", ["Memórias de um Assassino"]),
    # Casos que testam os filtros e a leitura dos arquivos:
    ("tvSeries", "Mindhunter", None, 2017, 60, "Crime,Drama", 8.6, 330_000, "D01", "A16", []),   # série: fica de fora
    ("movie", "Filme Obscuro", None, 2010, 90, "Drama", 7.0, 500, "D18", "A41", []),              # poucos votos: fica de fora
    ("movie", 'The "Weird" Film', None, None, None, "Drama", 6.5, 5_000, "D18", "A41", []),       # aspas e ano vazio
    ("movie", "Bad Film", None, 2005, 95, "Drama", 4.0, 10_000, "D18", "A01", []),                # nota baixa: não é recomendado
]


def id_titulo(i):
    return f"tt9{i:06d}"


def id_pessoa(codigo):
    return "nm9" + codigo.replace("A", "1").replace("D", "2").zfill(6)


def _gravar(pasta, nome, cabecalho, linhas):
    with gzip.open(os.path.join(pasta, nome), "wt", encoding="utf-8", newline="") as f:
        f.write("\t".join(cabecalho) + "\n")
        for linha in linhas:
            f.write("\t".join("\\N" if v is None else str(v) for v in linha) + "\n")


def criar_arquivos(pasta):
    """Grava os seis .tsv.gz da mini base na pasta."""
    os.makedirs(pasta, exist_ok=True)
    basics, ratings, crew, principals, akas = [], [], [], [], []
    for i, (tipo, titulo, original, ano, minutos, generos, nota, votos, dirs, elenco, br) in enumerate(TITULOS, 1):
        tt = id_titulo(i)
        basics.append((tt, tipo, titulo, original or titulo, 0, ano, None, minutos, generos))
        ratings.append((tt, nota, votos))
        crew.append((tt, ",".join(id_pessoa(d) for d in dirs.split()), None))
        ordem = 1
        for d in dirs.split():
            principals.append((tt, ordem, id_pessoa(d), "director", None, None)); ordem += 1
        for a in elenco.split():
            categoria = "actress" if a in {"A04", "A09", "A11", "A15", "A18", "A20", "A26",
                                            "A30", "A32", "A34", "A37", "A40"} else "actor"
            principals.append((tt, ordem, id_pessoa(a), categoria, None, None)); ordem += 1
        akas.append((tt, 1, titulo, "US", None, None, None, 0))
        for j, t in enumerate(br, 2):
            akas.append((tt, j, t, "BR", None, "imdbDisplay", None, 0))
        if titulo == "Fight Club":  # título alternativo antigo, que não deve ser o mostrado
            akas.insert(len(akas) - 1, (tt, 9, "Clube de Luta", "BR", None, "working", None, 0))

    _gravar(pasta, "title.basics.tsv.gz", ["tconst", "titleType", "primaryTitle", "originalTitle",
            "isAdult", "startYear", "endYear", "runtimeMinutes", "genres"], basics)
    _gravar(pasta, "title.ratings.tsv.gz", ["tconst", "averageRating", "numVotes"], ratings)
    _gravar(pasta, "title.crew.tsv.gz", ["tconst", "directors", "writers"], crew)
    _gravar(pasta, "title.principals.tsv.gz", ["tconst", "ordering", "nconst", "category",
            "job", "characters"], principals)
    _gravar(pasta, "title.akas.tsv.gz", ["titleId", "ordering", "title", "region", "language",
            "types", "attributes", "isOriginalTitle"], akas)
    _gravar(pasta, "name.basics.tsv.gz", ["nconst", "primaryName", "birthYear", "deathYear",
            "primaryProfession", "knownForTitles"],
            [(id_pessoa(c), nome, None, None, None, None) for c, nome in PESSOAS.items()])
