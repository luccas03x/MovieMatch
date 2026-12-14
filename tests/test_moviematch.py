"""Testes da base do IMDb e do recomendador, usando a mini base de tests/base_teste.py."""

import json
import os
import tempfile
import unittest
from types import SimpleNamespace

import pandas as pd

import base_imdb
from recomendador import Recomendador, formatar_votos, normalizar
from tests import base_teste


class IAFalsa:
    """Imita o cliente da Groq: devolve um texto pronto ou levanta um erro."""

    def __init__(self, resposta=None, erro=None):
        self.resposta, self.erro, self.prompts = resposta, erro, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._criar))

    def _criar(self, **kwargs):
        self.prompts.append(kwargs["messages"][-1]["content"])
        if self.erro:
            raise self.erro
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.resposta))])


class TesteBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pasta = tempfile.TemporaryDirectory()
        base_teste.criar_arquivos(cls.pasta.name)
        cls.base = base_imdb.montar_base(cls.pasta.name, min_votos=1000, avisar=lambda *_: None)

    @classmethod
    def tearDownClass(cls):
        cls.pasta.cleanup()

    def id_de(self, titulo):
        return self.base.filmes.loc[self.base.filmes["titulo"] == titulo, "id"].iloc[0]


class TestMontarBase(TesteBase):
    def test_so_entram_filmes_com_votos_suficientes(self):
        titulos = set(self.base.filmes["titulo"])
        self.assertIn("Fight Club", titulos)
        self.assertNotIn("Mindhunter", titulos)     # é série
        self.assertNotIn("Filme Obscuro", titulos)  # só 500 votos

    def test_le_aspas_e_valores_vazios(self):
        linha = self.base.filmes[self.base.filmes["titulo"] == 'The "Weird" Film'].iloc[0]
        self.assertTrue(pd.isna(linha["ano"]))

    def test_generos_viram_tupla(self):
        linha = self.base.filmes[self.base.filmes["titulo"] == "Se7en"].iloc[0]
        self.assertEqual(linha["generos"], ("Crime", "Drama", "Mystery"))

    def test_filme_com_dois_diretores(self):
        dirs = self.base.direcao[self.base.direcao["id_filme"] == self.id_de("The Matrix")]
        self.assertEqual(len(dirs), 2)

    def test_elenco_nao_inclui_diretores(self):
        self.assertFalse(set(self.base.elenco["id_pessoa"]) & {base_teste.id_pessoa("D01")})

    def test_titulos_em_portugues(self):
        br = self.base.titulos_br
        self.assertIn("Clube da Luta", set(br["titulo"]))
        self.assertNotIn("Fight Club", set(br["titulo"]))  # o título dos EUA fica de fora

    def test_salvar_e_carregar(self):
        arquivo = os.path.join(self.pasta.name, "base.pkl")
        base_imdb.salvar_base(self.base, arquivo)
        self.assertEqual(len(base_imdb.carregar_base(arquivo).filmes), len(self.base.filmes))

    def test_base_inexistente_avisa_como_preparar(self):
        with self.assertRaises(FileNotFoundError) as ctx:
            base_imdb.carregar_base(os.path.join(self.pasta.name, "nao_existe.pkl"))
        self.assertIn("python base_imdb.py", str(ctx.exception))


class TestBusca(TesteBase):
    def setUp(self):
        self.r = Recomendador(self.base)

    def test_normalizar(self):
        self.assertEqual(normalizar("  O Poderoso Chefão!! "), "o poderoso chefao")

    def test_filme_pelo_titulo_brasileiro_sem_acento(self):
        self.assertEqual(self.r.buscar_filme("o poderoso chefao"), self.id_de("The Godfather"))
        self.assertEqual(self.r.buscar_filme("Clube da Luta"), self.id_de("Fight Club"))

    def test_filme_pelo_titulo_original(self):
        self.assertEqual(self.r.buscar_filme("Y tu mamá también"), self.id_de("And Your Mother Too"))

    def test_titulo_oficial_e_o_mostrado(self):
        fc = self.id_de("Fight Club")
        self.assertEqual(self.r.titulo(fc), "Clube da Luta")
        self.assertEqual(self.r.buscar_filme("Clube de Luta"), fc)  # o alternativo ainda acha

    def test_filme_com_ano(self):
        self.assertEqual(self.r.buscar_filme("Matrix (1999)"), self.id_de("The Matrix"))

    def test_filme_com_erro_de_digitacao(self):
        self.assertEqual(self.r.buscar_filme("Interestelr"), self.id_de("Interstellar"))

    def test_pessoa_pelo_sobrenome(self):
        self.assertEqual(self.r.nome[self.r.buscar_diretor("nolan")], "Christopher Nolan")

    def test_pessoa_com_erro_de_digitacao(self):
        self.assertEqual(self.r.nome[self.r.buscar_diretor("Tarantno")], "Quentin Tarantino")

    def test_ator_nao_e_procurado_entre_diretores(self):
        self.assertIsNone(self.r.buscar_diretor("Cate Blanchett"))
        self.assertEqual(self.r.nome[self.r.buscar_ator("cate blanchet")], "Cate Blanchett")

    def test_nao_encontrado(self):
        p = self.r.montar_perfil(ator="Fulano de Tal Inexistente", filme="Clube da Luta")
        self.assertEqual(p.nao_encontrados, [("ator", "Fulano de Tal Inexistente")])
        self.assertIsNotNone(p.filme)


class TestRecomendacao(TesteBase):
    def test_sem_ia_devolve_tres_filmes_variados(self):
        res = Recomendador(self.base).recomendar(diretor="David Fincher", filme="Clube da Luta")
        ids = [rec.id for rec in res.recomendacoes]
        self.assertEqual(len(ids), 3)
        self.assertFalse(res.por_ia)
        self.assertNotIn(self.id_de("Fight Club"), ids)          # não recomenda o próprio favorito
        self.assertNotIn(self.id_de("Bad Film"), ids)            # nota abaixo do mínimo
        fincher = [rec for rec in res.recomendacoes if "David Fincher" in rec.diretores]
        self.assertLessEqual(len(fincher), 2)                    # mistura com descobertas
        self.assertTrue(all(rec.motivo.endswith("no IMDb.") for rec in res.recomendacoes))

    def test_mistura_filmes_da_pessoa_favorita_com_descobertas(self):
        r = Recomendador(self.base)
        res = r.recomendar(ator="Cate Blanchett")
        cate = base_teste.id_pessoa("A04")
        com_ela = [rec for rec in res.recomendacoes if cate in r.elenco_de[rec.id]]
        self.assertEqual(len(res.recomendacoes), 3)
        self.assertLessEqual(len(com_ela), 2)

    def test_perfil_puxa_filmes_parecidos(self):
        r = Recomendador(self.base)
        p = r.montar_perfil(filme="Seven")
        top = [r.info[c.id]["titulo"] for c in r.candidatos(p)[:5]]
        self.assertIn("Zodiac", top)

    def test_campos_vazios(self):
        res = Recomendador(self.base).recomendar()
        self.assertEqual(res.recomendacoes, [])

    def test_ia_so_pode_escolher_da_lista(self):
        zodiac, prisoners = self.id_de("Zodiac"), self.id_de("Prisoners")
        resposta = json.dumps({"recomendacoes": [
            {"id": zodiac, "motivo": "Investigação obsessiva, como em Seven."},
            {"id": "tt0000001", "motivo": "Filme inventado pela IA."},
            {"id": prisoners, "motivo": "Suspense pesado e moralmente ambíguo."},
        ]})
        ia = IAFalsa(resposta)
        res = Recomendador(self.base, ia).recomendar(filme="Seven")
        ids = [rec.id for rec in res.recomendacoes]
        self.assertTrue(res.por_ia)
        self.assertEqual(ids[:2], [zodiac, prisoners])
        self.assertEqual(len(ids), 3)                 # o filme inventado foi trocado
        self.assertNotIn("tt0000001", ids)
        self.assertIn(zodiac, ia.prompts[0])          # os candidatos foram para a IA

    def test_ia_fora_do_ar_nao_quebra(self):
        res = Recomendador(self.base, IAFalsa(erro=TimeoutError())).recomendar(ator="Cate Blanchett")
        self.assertEqual(len(res.recomendacoes), 3)
        self.assertFalse(res.por_ia)
        self.assertIn("TimeoutError", res.aviso)

    def test_resposta_da_ia_com_texto_em_volta(self):
        texto = 'Claro! {"recomendacoes": [{"id": "tt1", "motivo": "ok"}]} Bom filme!'
        self.assertEqual(Recomendador.ler_resposta_ia(texto, {"tt1"}), [("tt1", "ok")])
        self.assertEqual(Recomendador.ler_resposta_ia("não é json", {"tt1"}), [])

    def test_formatar_votos(self):
        self.assertEqual(formatar_votos(2_400_000), "2,4 mi votos")
        self.assertEqual(formatar_votos(1_000_000), "1 mi votos")
        self.assertEqual(formatar_votos(560_000), "560 mil votos")
        self.assertEqual(formatar_votos(500), "500 votos")


if __name__ == "__main__":
    unittest.main()
