"""
MovieMatch: recomendação de filmes com dados do IMDb e IA.

Antes da primeira execução, prepare a base de filmes:
    python base_imdb.py
Depois:
    python moviematch.py
"""

import os
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import scrolledtext, ttk

import base_imdb
from recomendador import (Recomendador, carregar_env, criar_cliente_ia,
                          formatar_votos, generos_pt)

NOME_APP = "MovieMatch"
PASTA = os.path.dirname(os.path.abspath(__file__))

# ──────────────────────────────────────────────
#  Paleta
# ──────────────────────────────────────────────
C = {
    "bg":         "#0e0e0e",
    "input_bg":   "#161616",
    "border":     "#262626",
    "border_dim": "#1a1a1a",
    "accent":     "#c9a96e",
    "accent_dim": "#a8885a",
    "text":       "#e8e4dc",
    "subtext":    "#7a7670",
    "muted":      "#4a4a4a",
    "output_bg":  "#111111",
    "error":      "#d0675a",
    "warn":       "#c9a96e",
    "link":       "#8fb3c9",
}
FONTE_TITULO = ("Georgia", 26, "bold")
FONTE = "Trebuchet MS"

ROTULOS = {"ator": "ATOR/ATRIZ", "diretor": "DIREÇÃO", "filme": "FILME"}
NOMES_CAMPO = {"ator": "o ator ou atriz", "diretor": "o diretor ou diretora", "filme": "o filme"}


class Botao(tk.Label):
    """Botão feito com Label: o tk.Button ignora a cor de fundo no macOS."""

    def __init__(self, parent, texto, comando, cor, cor_hover, cor_texto, fonte, **kw):
        super().__init__(parent, text=texto, bg=cor, fg=cor_texto, font=fonte,
                         cursor="hand2", **kw)
        self.cores = (cor, cor_hover, cor_texto)
        self.comando = comando
        self.ativo = True
        self.bind("<Button-1>", lambda e: self.ativo and self.comando())
        self.bind("<Enter>", lambda e: self.ativo and self.config(bg=cor_hover))
        self.bind("<Leave>", lambda e: self.config(bg=self.cores[0] if self.ativo else C["border"]))

    def ativar(self, ativo):
        self.ativo = ativo
        cor, _, cor_texto = self.cores
        self.config(bg=cor if ativo else C["border"], fg=cor_texto if ativo else C["muted"],
                    cursor="hand2" if ativo else "arrow")


class MovieMatchApp:
    def __init__(self, root):
        self.root = root
        self.root.title(NOME_APP)
        self.root.geometry("720x880")
        self.root.configure(bg=C["bg"])
        self.root.minsize(580, 660)

        self.recomendador = None
        self.ocupado = False
        self.fila = queue.Queue()   # resultados das threads -> interface
        self.links = 0

        carregar_env(os.path.join(PASTA, ".env"))
        self.cliente_ia, self.modelo, self.aviso_ia = criar_cliente_ia()

        self._montar()
        self._iniciar_tarefa(self._carregar_base, "Carregando a base de filmes do IMDb...")
        self.root.after(100, self._verificar_fila)

    # ──────────────────────────────────────────
    #  Interface
    # ──────────────────────────────────────────
    def _montar(self):
        outer = tk.Frame(self.root, bg=C["bg"])
        outer.pack(fill="both", expand=True, padx=40, pady=28)

        tk.Label(outer, text=NOME_APP, font=FONTE_TITULO, fg=C["text"], bg=C["bg"]).pack(anchor="w")
        tk.Label(outer, text="RECOMENDAÇÃO DE FILMES COM DADOS DO IMDB E INTELIGÊNCIA ARTIFICIAL",
                 font=(FONTE, 9), fg=C["subtext"], bg=C["bg"]).pack(anchor="w", pady=(2, 0))
        self._divisor(outer, 14, 18)

        self.e_ator = self._campo(outer, "ATOR / ATRIZ FAVORITO", "ex: Cate Blanchett")
        self.e_dir = self._campo(outer, "DIRETOR(A) FAVORITO", "ex: Alfonso Cuarón")
        self.e_filme = self._campo(outer, "FILME FAVORITO", "ex: Clube da Luta")

        linha = tk.Frame(outer, bg=C["bg"])
        linha.pack(fill="x", pady=(4, 0))
        self.btn = Botao(linha, "Recomendar", self._ao_clicar, C["accent"], C["accent_dim"],
                         "#0a0a0a", (FONTE, 12, "bold"), padx=26, pady=10)
        self.btn.pack(side="left")
        self.btn_limpar = Botao(linha, "Limpar", self._limpar, C["input_bg"], C["border"],
                                C["subtext"], (FONTE, 10), padx=18, pady=11)
        self.btn_limpar.pack(side="left", padx=(10, 0))

        estilo = ttk.Style()
        estilo.theme_use("default")
        estilo.configure("Gold.Horizontal.TProgressbar", troughcolor=C["border_dim"],
                         background=C["accent"], thickness=2, borderwidth=0)
        self.progresso = ttk.Progressbar(outer, mode="indeterminate",
                                         style="Gold.Horizontal.TProgressbar")
        self.status = tk.StringVar()
        self.lbl_status = tk.Label(outer, textvariable=self.status, font=(FONTE, 9, "italic"),
                                   fg=C["subtext"], bg=C["bg"], anchor="w")
        self.lbl_status.pack(fill="x", pady=(8, 0))
        self._divisor(outer, 10, 12)

        tk.Label(outer, text="RESULTADO", font=(FONTE, 9), fg=C["subtext"],
                 bg=C["bg"]).pack(anchor="w", pady=(0, 8))
        self.saida = scrolledtext.ScrolledText(
            outer, font=(FONTE, 11), bg=C["output_bg"], fg=C["text"],
            relief="flat", bd=0, wrap="word", state="disabled", cursor="arrow",
            spacing1=2, spacing3=2, padx=16, pady=14,
            highlightthickness=1, highlightbackground=C["border_dim"], highlightcolor=C["border"],
        )
        self.saida.pack(fill="both", expand=True)
        s = self.saida
        s.tag_config("carregando", foreground=C["subtext"], font=(FONTE, 11, "italic"))
        s.tag_config("rotulo", foreground=C["subtext"], font=(FONTE, 8, "bold"), spacing1=6)
        s.tag_config("tag", foreground=C["accent"], font=(FONTE, 10, "bold"))
        s.tag_config("aviso", foreground=C["warn"], font=(FONTE, 10, "italic"))
        s.tag_config("erro", foreground=C["error"], font=(FONTE, 11))
        s.tag_config("numero", foreground=C["accent"], font=("Georgia", 15, "bold"), spacing1=14)
        s.tag_config("titulo", foreground=C["text"], font=("Georgia", 14, "bold"), spacing1=14)
        s.tag_config("original", foreground=C["subtext"], font=(FONTE, 10, "italic"))
        s.tag_config("meta", foreground=C["subtext"], font=(FONTE, 9), lmargin1=30, lmargin2=30)
        s.tag_config("motivo", foreground=C["text"], font=(FONTE, 11), lmargin1=30, lmargin2=30,
                     spacing1=4)
        s.tag_config("link", foreground=C["link"], font=(FONTE, 9, "underline"), lmargin1=30)

        rodape = f"IMDb · Groq · {self.modelo}" if self.cliente_ia else "IMDb · modo sem IA"
        tk.Label(outer, text=rodape, font=(FONTE, 8), fg=C["muted"], bg=C["bg"]).pack(pady=(10, 0))
        self.e_ator.focus_set()

    def _campo(self, parent, rotulo, placeholder):
        wrap = tk.Frame(parent, bg=C["bg"])
        wrap.pack(fill="x", pady=(0, 14))
        tk.Label(wrap, text=rotulo, font=(FONTE, 9), fg=C["subtext"], bg=C["bg"]).pack(anchor="w", pady=(0, 5))
        caixa = tk.Frame(wrap, bg=C["input_bg"], highlightbackground=C["border"], highlightthickness=1)
        caixa.pack(fill="x")
        entry = tk.Entry(caixa, font=(FONTE, 12), bg=C["input_bg"], fg=C["muted"],
                         insertbackground=C["text"], relief="flat", bd=0, highlightthickness=0)
        entry.pack(fill="x", ipady=9, padx=12)
        entry.placeholder = placeholder
        entry.vazio = True  # mostrando o placeholder
        entry.insert(0, placeholder)

        def entrar(_):
            caixa.config(highlightbackground=C["accent"])
            if entry.vazio:
                entry.delete(0, "end")
                entry.config(fg=C["text"])
                entry.vazio = False

        def sair(_):
            caixa.config(highlightbackground=C["border"])
            if not entry.get().strip():
                self._mostrar_placeholder(entry)

        entry.bind("<FocusIn>", entrar)
        entry.bind("<FocusOut>", sair)
        entry.bind("<Return>", lambda e: self._ao_clicar())
        return entry

    def _mostrar_placeholder(self, entry):
        entry.delete(0, "end")
        entry.insert(0, entry.placeholder)
        entry.config(fg=C["muted"])
        entry.vazio = True

    def _divisor(self, parent, top, bottom):
        tk.Frame(parent, bg=C["border"], height=1).pack(fill="x", pady=(top, bottom))

    # ──────────────────────────────────────────
    #  Tarefas em segundo plano
    # ──────────────────────────────────────────
    def _iniciar_tarefa(self, funcao, mensagem, *args):
        """Roda a função numa thread. O resultado volta pela fila e é tratado em _verificar_fila."""
        self.ocupado = True
        self.btn.ativar(False)
        self.btn_limpar.ativar(False)
        self.progresso.pack(fill="x", pady=(8, 0), before=self.lbl_status)
        self.progresso.start(10)
        self.status.set(mensagem)

        def rodar():
            try:
                self.fila.put(("ok", funcao, funcao(*args)))
            except Exception as erro:  # o erro é mostrado na tela, não some no terminal
                self.fila.put(("erro", funcao, erro))

        threading.Thread(target=rodar, daemon=True).start()

    def _verificar_fila(self):
        # O Tkinter só pode ser mexido pela thread principal, então as threads
        # só colocam o resultado na fila e quem atualiza a tela é este método.
        try:
            while True:
                situacao, funcao, valor = self.fila.get_nowait()
                self._fim_tarefa(situacao, funcao, valor)
        except queue.Empty:
            pass
        self.root.after(100, self._verificar_fila)

    def _fim_tarefa(self, situacao, funcao, valor):
        self.ocupado = False
        self.progresso.stop()
        self.progresso.pack_forget()
        self.status.set("")
        self.btn_limpar.ativar(True)

        if funcao == self._carregar_base:
            if situacao == "erro":
                self._escrever([("Não foi possível abrir a base de filmes.\n\n", "erro"),
                                (str(valor), "carregando")])
                return
            self.recomendador = valor
            self.btn.ativar(True)
            n = len(valor.info)
            texto = f"Base pronta: {n:,} filmes.".replace(",", ".")
            if self.aviso_ia:
                texto += f"  {self.aviso_ia}"
            self.status.set(texto)
            return

        self.btn.ativar(True)
        if situacao == "erro":
            self._escrever([(f"Erro inesperado: {valor}", "erro")])
        else:
            self._mostrar_resultado(valor)

    def _carregar_base(self):
        base = base_imdb.carregar_base()
        return Recomendador(base, self.cliente_ia, self.modelo)

    # ──────────────────────────────────────────
    #  Ações
    # ──────────────────────────────────────────
    def _valor(self, entry):
        return "" if entry.vazio else entry.get().strip()

    def _ao_clicar(self):
        if self.ocupado or self.recomendador is None:
            return
        ator, diretor, filme = (self._valor(e) for e in (self.e_ator, self.e_dir, self.e_filme))
        if not (ator or diretor or filme):
            self._escrever([("Preencha pelo menos um campo.", "erro")])
            return
        mensagem = "Montando o seu perfil e consultando a IA..." if self.cliente_ia \
            else "Montando o seu perfil..."
        self._escrever([("Procurando filmes com a sua cara...", "carregando")])
        self._iniciar_tarefa(self.recomendador.recomendar, mensagem, ator, diretor, filme)

    def _mostrar_resultado(self, res):
        partes = []
        if res.entendidos:
            partes.append(("ENTENDI COMO\n", "rotulo"))
            for campo, texto in res.entendidos:
                partes += [(f"{ROTULOS[campo]}  ", "rotulo"), (f"{texto}     ", "tag")]
            partes.append(("\n", "tag"))
        for campo, texto in res.perfil.nao_encontrados:
            partes.append((f"Não encontrei {NOMES_CAMPO[campo]} “{texto}” na base. "
                           "Confira a grafia.\n", "aviso"))
        if not res.recomendacoes:
            partes.append(("\nNada encontrado. Tente outro nome ou título.", "erro"))
            self._escrever(partes)
            return
        if res.aviso:
            partes.append((res.aviso + "\n", "aviso"))

        for n, rec in enumerate(res.recomendacoes, 1):
            partes.append((f"{n}  ", "numero"))
            partes.append((rec.titulo, "titulo"))
            if rec.titulo_original != rec.titulo:
                partes.append((f"   {rec.titulo_original}", "original"))
            meta = [str(rec.ano) if rec.ano else None, generos_pt(rec.generos) or None,
                    f"★ {rec.nota:.1f} ({formatar_votos(rec.votos)})".replace(".", ","),
                    f"direção: {', '.join(rec.diretores)}" if rec.diretores else None]
            partes.append(("\n" + "  ·  ".join(m for m in meta if m) + "\n", "meta"))
            partes.append((rec.motivo + "\n", "motivo"))
            partes.append(("Ver no IMDb ↗", ("link", self._novo_link(rec.link))))
            partes.append(("\n", "motivo"))

        origem = "Escolhidos pela IA a partir dos dados do IMDb" if res.por_ia \
            else "Seleção automática pela pontuação dos dados do IMDb"
        partes.append((f"\n{origem}.", "rotulo"))
        self._escrever(partes)

    def _novo_link(self, url):
        self.links += 1
        nome = f"link{self.links}"
        self.saida.tag_bind(nome, "<Button-1>", lambda e: webbrowser.open(url))
        self.saida.tag_bind(nome, "<Enter>", lambda e: self.saida.config(cursor="hand2"))
        self.saida.tag_bind(nome, "<Leave>", lambda e: self.saida.config(cursor="arrow"))
        return nome

    def _escrever(self, partes):
        self.saida.configure(state="normal")
        self.saida.delete("1.0", "end")
        for texto, tags in partes:
            self.saida.insert("end", texto, tags)
        self.saida.see("1.0")
        self.saida.configure(state="disabled")

    def _limpar(self):
        if self.ocupado:
            return
        self._escrever([])
        for entry in (self.e_ator, self.e_dir, self.e_filme):
            self._mostrar_placeholder(entry)
        self.e_ator.focus_set()


if __name__ == "__main__":
    root = tk.Tk()
    MovieMatchApp(root)
    root.mainloop()
