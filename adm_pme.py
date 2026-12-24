#Pydroid run kivy
# -*- coding: utf-8 -*-
"""
adm_pme.py — Administração de Pequena/Média Empresa
App Kivy com processo administrativo (PODC), funções por complexidade,
aba de PDF com timer de liberação (diário/semanal/quinzenal/mensal).
Dados salvos em adm_pme.json.
"""

import json
import os
import re
from datetime import datetime, timedelta

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.tabbedpanel import TabbedPanel, TabbedPanelItem
from kivy.uix.textinput import TextInput
from kivy.utils import get_color_from_hex

# Cores — painel principal preto e branco
COR_FUNDO = get_color_from_hex("#000000")
COR_CARD = get_color_from_hex("#1A1A1A")
COR_VERDE = get_color_from_hex("#27AE60")
COR_VERMELHO = get_color_from_hex("#E74C3C")
COR_AMARELO = get_color_from_hex("#F39C12")
COR_AZUL = get_color_from_hex("#2980B9")
COR_ROXO = get_color_from_hex("#8E44AD")
COR_TEXTO = get_color_from_hex("#FFFFFF")
COR_CINZA = get_color_from_hex("#CCCCCC")

PASTA_SCRIPT = os.path.dirname(os.path.abspath(__file__))
ARQUIVO = os.path.join(PASTA_SCRIPT, "adm_pme.json")

DADOS_INICIAIS = {
    "receitas": [],
    "areas": {
        "Financeiro": {"limite": 5000.0, "itens": [], "responsavel": "Gestor"},
        "Pessoas": {"limite": 8000.0, "itens": [], "responsavel": "Gestor"},
        "Compras": {"limite": 3000.0, "itens": [], "responsavel": "Gestor"},
        "Operações": {"limite": 2000.0, "itens": [], "responsavel": "Gestor"},
    },
    "ordem": ["Financeiro", "Pessoas", "Compras", "Operações"],
    "ultimo_download": None,
    "periodo_download": "mensal",
    "ultima_entrada": None,
}

PERIODOS = {
    "diario": timedelta(days=1),
    "semanal": timedelta(days=7),
    "quinzenal": timedelta(days=15),
    "mensal": timedelta(days=30),
}


def brl(valor):
    try:
        v = float(valor)
    except (TypeError, ValueError):
        v = 0.0
    s = f"{v:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def parse_valor(texto):
    if texto is None:
        return None
    t = str(texto).strip().replace("R$", "").replace(" ", "")
    if not t:
        return None
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".")
    elif "," in t:
        t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _pdf_escapar(texto):
    t = "" if texto is None else str(texto)
    try:
        t = t.encode("cp1252", "replace").decode("cp1252")
    except Exception:
        t = t.encode("latin-1", "replace").decode("latin-1")
    return t.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class RelatorioPDF:
    """Gerador de PDF simples (sem bibliotecas externas)."""
    LARGURA = 595.27
    ALTURA = 841.89
    MARGEM = 40

    def __init__(self):
        self.paginas = []
        self._nova_pagina()

    def _nova_pagina(self):
        self.comandos = []
        self.y = self.ALTURA - self.MARGEM
        self.paginas.append(self.comandos)

    def _garantir_espaco(self, h):
        if self.y - h < self.MARGEM:
            self._nova_pagina()

    def texto(self, x, y, conteudo, tamanho=11, negrito=False):
        fonte = "F2" if negrito else "F1"
        self.comandos.append(
            "BT /%s %s Tf %s %s Td (%s) Tj ET"
            % (fonte, tamanho, "%.2f" % x, "%.2f" % y, _pdf_escapar(conteudo))
        )

    def linha_h(self, y, x1=None, x2=None):
        x1 = self.MARGEM if x1 is None else x1
        x2 = self.LARGURA - self.MARGEM if x2 is None else x2
        self.comandos.append("%.2f %.2f m %.2f %.2f l S" % (x1, y, x2, y))

    def titulo(self, conteudo):
        self._garantir_espaco(28)
        self.texto(self.MARGEM, self.y, conteudo, tamanho=16, negrito=True)
        self.y -= 22

    def subtitulo(self, conteudo):
        self._garantir_espaco(18)
        self.texto(self.MARGEM, self.y, conteudo, tamanho=12, negrito=True)
        self.y -= 16

    def paragrafo(self, conteudo, tamanho=10):
        max_chars = 90
        texto = "" if conteudo is None else str(conteudo)
        while texto:
            self._garantir_espaco(14)
            pedaco = texto[:max_chars]
            self.texto(self.MARGEM, self.y, pedaco, tamanho=tamanho)
            texto = texto[max_chars:]
            self.y -= 13

    def espaco(self, h=8):
        self.y -= h
        if self.y < self.MARGEM:
            self._nova_pagina()

    def gravar(self, caminho):
        objetos = []
        objetos.append("<< /Type /Catalog /Pages 2 0 R >>")
        n_pag = len(self.paginas)
        font_reg = 3
        font_bld = 4
        primeiro_page = 5
        kids_refs = []
        for i in range(n_pag):
            kids_refs.append("%d 0 R" % (primeiro_page + i * 2))
        objetos.append("<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(kids_refs), n_pag))
        objetos.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
        objetos.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
        conteudos = []
        for cmds in self.paginas:
            stream = "\n".join(cmds).encode("latin-1", "replace")
            conteudos.append(stream)
        for i, stream in enumerate(conteudos):
            page_id = primeiro_page + i * 2
            content_id = page_id + 1
            objetos.append(
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %.2f %.2f] "
                "/Contents %d 0 R /Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> >>"
                % (self.LARGURA, self.ALTURA, content_id, font_reg, font_bld)
            )
            objetos.append("<< /Length %d >>\nstream\n" % len(stream))
            objetos[-1] = (objetos[-1], stream)

        partes = [b"%PDF-1.4\n"]
        offsets = [0]
        for i, obj in enumerate(objetos, start=1):
            offsets.append(sum(len(p) for p in partes))
            if isinstance(obj, tuple):
                header, stream = obj
                bloco = ("%d 0 obj\n" % i).encode("latin-1") + header.encode("latin-1") + stream + b"\nendstream\nendobj\n"
            else:
                bloco = ("%d 0 obj\n%s\nendobj\n" % (i, obj)).encode("latin-1")
            partes.append(bloco)
        xref_pos = sum(len(p) for p in partes)
        nobj = len(objetos)
        xref = ["xref", "0 %d" % (nobj + 1), "0000000000 65535 f "]
        for off in offsets[1:]:
            xref.append("%010d 00000 n " % off)
        trailer = "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (nobj + 1, xref_pos)
        partes.append(("\n".join(xref) + "\n" + trailer).encode("latin-1"))
        with open(caminho, "wb") as f:
            for p in partes:
                f.write(p)


def escolher_pasta_pdf():
    candidatos = [
        "/storage/emulated/0/Download",
        "/storage/emulated/0/Downloads",
        "/sdcard/Download",
        "/sdcard/Downloads",
        os.path.join(os.path.expanduser("~"), "Download"),
        os.path.join(os.path.expanduser("~"), "Downloads"),
        PASTA_SCRIPT,
        os.getcwd(),
    ]
    vistos = set()
    for pasta in candidatos:
        pasta = os.path.abspath(pasta)
        if pasta in vistos:
            continue
        vistos.add(pasta)
        try:
            if os.path.isdir(pasta) and os.access(pasta, os.W_OK):
                teste = os.path.join(pasta, ".teste_escrita_adm")
                with open(teste, "w") as f:
                    f.write("ok")
                os.remove(teste)
                return pasta
        except Exception:
            continue
    return PASTA_SCRIPT


def extrair_textos_pdf(caminho):
    """Extrai textos de PDF (OCR-like para PDFs de texto gerados pelos apps).
    Funciona com o formato simples de RelatorioPDF. Para PDFs escaneados
    (baseados em imagem) é necessário biblioteca externa de OCR.
    """
    try:
        with open(caminho, "rb") as f:
            raw = f.read()
        # Tenta decodificar de forma tolerante
        try:
            conteudo = raw.decode("latin-1", "replace")
        except Exception:
            conteudo = raw.decode("utf-8", "replace")

        # Padrões comuns de texto em PDFs simples: (texto) Tj ou (texto) TJ
        padroes = [
            r'\((.*?)\)\s*Tj',
            r'\((.*?)\)\s*TJ',
            r'\[(.*?)\]\s*TJ',
        ]
        textos = []
        for padrao in padroes:
            encontrados = re.findall(padrao, conteudo, re.DOTALL)
            textos.extend(encontrados)

        # Remove duplicatas preservando ordem e limpa escapes
        vistos = set()
        limpos = []
        for t in textos:
            if not t or t in vistos:
                continue
            vistos.add(t)
            t = t.replace("\\(", "(").replace("\\)", ")").replace("\\\\", "\\")
            t = t.replace("\\n", " ").replace("\\r", " ").strip()
            if t:
                limpos.append(t)
        return limpos
    except Exception:
        return []


def listar_pdfs_pasta(pasta):
    try:
        arquivos = [f for f in os.listdir(pasta) if f.lower().endswith(".pdf")]
        return sorted(arquivos, reverse=True)
    except Exception:
        return []


class AdmPmeApp(App):
    title = "Adm PME"

    def build(self):
        Window.clearcolor = COR_FUNDO
        self.dados = self.carregar()
        self.painel = TabbedPanel(
            do_default_tab=False,
            tab_pos="top_mid",
            tab_height=dp(44),
            tab_width=dp(100),
            background_color=COR_FUNDO,
            background_image="",
        )
        self.reconstruir_abas()
        return self.painel

    def carregar(self):
        if os.path.exists(ARQUIVO):
            try:
                with open(ARQUIVO, "r", encoding="utf-8") as f:
                    dados = json.load(f)
                dados.setdefault("receitas", [])
                dados.setdefault("areas", {})
                dados.setdefault("ordem", list(dados.get("areas", {}).keys()))
                dados.setdefault("ultimo_download", None)
                dados.setdefault("periodo_download", "mensal")
                dados.setdefault("ultima_entrada", None)
                return dados
            except Exception:
                pass
        return json.loads(json.dumps(DADOS_INICIAIS))

    def salvar(self):
        try:
            with open(ARQUIVO, "w", encoding="utf-8") as f:
                json.dump(self.dados, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.aviso("Erro ao salvar", str(e))

    def registrar_entrada(self):
        self.dados["ultima_entrada"] = datetime.now().isoformat()
        self.salvar()

    def pode_baixar(self):
        periodo = self.dados.get("periodo_download", "mensal")
        delta = PERIODOS.get(periodo, PERIODOS["mensal"])
        ultimo = self.dados.get("ultimo_download")
        if not ultimo:
            return True
        try:
            dt = datetime.fromisoformat(ultimo)
            return datetime.now() - dt >= delta
        except Exception:
            return True

    def status_timer(self):
        periodo = self.dados.get("periodo_download", "mensal")
        ultimo = self.dados.get("ultimo_download")
        if not ultimo:
            return "Liberado (primeiro download)"
        try:
            dt = datetime.fromisoformat(ultimo)
            delta = PERIODOS.get(periodo, PERIODOS["mensal"])
            proximo = dt + delta
            if datetime.now() >= proximo:
                return "Liberado"
            restante = proximo - datetime.now()
            dias = restante.days
            horas = restante.seconds // 3600
            return f"Próximo em {dias}d {horas}h"
        except Exception:
            return "Liberado"

    def total_receitas(self):
        return sum(float(i.get("valor", 0) or 0) for i in self.dados["receitas"])

    def total_area(self, nome):
        area = self.dados["areas"].get(nome, {"itens": []})
        return sum(float(i.get("valor", 0) or 0) for i in area.get("itens", []))

    def total_despesas(self):
        return sum(self.total_area(n) for n in self.dados["areas"])

    def saldo(self):
        return self.total_receitas() - self.total_despesas()

    def reconstruir_abas(self, selecionar=None):
        self.painel.clear_tabs()
        self.painel.add_widget(self.criar_aba_processo())
        self.painel.add_widget(self.criar_aba_resumo())
        self.painel.add_widget(self.criar_aba_receitas())
        for nome in self.dados["ordem"]:
            if nome in self.dados["areas"]:
                self.painel.add_widget(self.criar_aba_area(nome))
        self.painel.add_widget(self.criar_aba_mais())
        self.painel.add_widget(self.criar_aba_upload())
        self.painel.add_widget(self.criar_aba_pdf())
        if selecionar:
            Clock.schedule_once(lambda *_: self._selecionar_aba(selecionar), 0.05)

    def _selecionar_aba(self, texto):
        for tab in self.painel.tab_list:
            if getattr(tab, "text", "") == texto:
                self.painel.switch_to(tab)
                break

    def criar_aba_processo(self):
        aba = TabbedPanelItem(text="Processo")
        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        root.add_widget(self._titulo("Processo Administrativo PME"))

        sv = ScrollView()
        conteudo = GridLayout(cols=1, spacing=dp(5), size_hint_y=None, padding=dp(4))
        conteudo.bind(minimum_height=conteudo.setter("height"))

        conteudo.add_widget(self._secao("Ciclo PODC", COR_AZUL))
        for linha in [
            "1. PLANEJAR — Definir metas, limites e orçamento por área",
            "2. ORGANIZAR — Estruturar áreas, responsáveis e processos",
            "3. DIRIGIR — Registrar lançamentos e acompanhar execução",
            "4. CONTROLAR — Monitorar desvios no Resumo e corrigir",
        ]:
            conteudo.add_widget(self._texto(linha, COR_AZUL))

        conteudo.add_widget(self._secao("Baixa complexidade (Operacional)", COR_VERDE))
        for linha in [
            "• Registrar despesas e receitas diárias",
            "• Lançar contas a pagar / receber",
            "• Conferir notas e comprovantes",
            "• Atualizar inventário simples",
            "• Controle de ponto e férias básicas",
        ]:
            conteudo.add_widget(self._texto(linha, COR_VERDE))

        conteudo.add_widget(self._secao("Média complexidade (Tática)", COR_AMARELO))
        for linha in [
            "• Definir e ajustar limites por área",
            "• Analisar percentuais de uso do orçamento",
            "• Negociar com fornecedores",
            "• Coordenar calendário fiscal e trabalhista",
            "• Gerar relatórios de acompanhamento",
        ]:
            conteudo.add_widget(self._texto(linha, COR_AMARELO))

        conteudo.add_widget(self._secao("Alta complexidade (Estratégica)", COR_VERMELHO))
        for linha in [
            "• Definir estratégia e metas de crescimento",
            "• Alocar recursos entre áreas",
            "• Gestão de risco e compliance",
            "• Decisões de investimento ou corte",
            "• Prestação de contas e representação legal",
        ]:
            conteudo.add_widget(self._texto(linha, COR_VERMELHO))

        sv.add_widget(conteudo)
        root.add_widget(sv)
        aba.add_widget(root)
        return aba

    def criar_aba_resumo(self):
        aba = TabbedPanelItem(text="Resumo")
        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        root.add_widget(self._titulo("Resumo — Controle"))

        cards = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        cards.bind(minimum_height=cards.setter("height"))

        rec = self.total_receitas()
        desp = self.total_despesas()
        sal = self.saldo()
        cor_sal = COR_VERDE if sal >= 0 else COR_VERMELHO

        cards.add_widget(self._card("Receitas totais", brl(rec), COR_VERDE))
        cards.add_widget(self._card("Despesas totais", brl(desp), COR_VERMELHO))
        cards.add_widget(self._card("Saldo", brl(sal), cor_sal))

        cards.add_widget(Label(
            text="Limites por área",
            color=COR_TEXTO, font_size=dp(16), bold=True,
            size_hint_y=None, height=dp(30),
        ))

        for nome in self.dados["ordem"]:
            if nome not in self.dados["areas"]:
                continue
            gasto = self.total_area(nome)
            limite = float(self.dados["areas"][nome].get("limite", 0) or 0)
            if limite > 0:
                pct = gasto / limite * 100
                if pct >= 100:
                    cor, status = COR_VERMELHO, "ESTOUROU"
                elif pct >= 80:
                    cor, status = COR_AMARELO, f"{pct:.0f}%"
                else:
                    cor, status = COR_VERDE, f"{pct:.0f}%"
                texto = f"{nome}\n{brl(gasto)} / {brl(limite)}  ({status})"
            else:
                cor = COR_AZUL
                texto = f"{nome}\n{brl(gasto)}  (sem limite)"
            cards.add_widget(self._card_texto(texto, cor))

        sv = ScrollView()
        sv.add_widget(cards)
        root.add_widget(sv)

        btn = Button(
            text="Atualizar",
            size_hint_y=None, height=dp(46),
            background_color=COR_AZUL, background_normal="",
        )
        btn.bind(on_release=lambda *_: self.reconstruir_abas(selecionar="Resumo"))
        root.add_widget(btn)
        aba.add_widget(root)
        return aba

    def criar_aba_receitas(self):
        aba = TabbedPanelItem(text="Receitas")
        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        root.add_widget(self._titulo("Receitas — Dirigir"))
        root.add_widget(self._subtitulo(f"Total: {brl(self.total_receitas())}"))

        sv = ScrollView()
        lista = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        lista.bind(minimum_height=lista.setter("height"))
        if not self.dados["receitas"]:
            lista.add_widget(Label(
                text="Nenhuma receita.\nToque em + Adicionar.",
                color=COR_CINZA, font_size=dp(14),
                size_hint_y=None, height=dp(50),
            ))
        else:
            for idx, item in enumerate(self.dados["receitas"]):
                lista.add_widget(self._linha_item("receitas", idx, item, COR_VERDE))
        sv.add_widget(lista)
        root.add_widget(sv)

        btn = Button(
            text="+ Adicionar receita",
            size_hint_y=None, height=dp(46),
            background_color=COR_VERDE, background_normal="",
        )
        btn.bind(on_release=lambda *_: self.popup_item("receitas"))
        root.add_widget(btn)
        aba.add_widget(root)
        return aba

    def criar_aba_area(self, nome):
        aba = TabbedPanelItem(text=nome)
        area = self.dados["areas"][nome]
        gasto = self.total_area(nome)
        limite = float(area.get("limite", 0) or 0)

        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        root.add_widget(self._titulo(f"{nome}"))

        if limite > 0:
            pct = gasto / limite * 100
            cor = COR_VERMELHO if pct >= 100 else (COR_AMARELO if pct >= 80 else COR_VERDE)
            info = f"Gasto: {brl(gasto)}  |  Limite: {brl(limite)}  ({pct:.0f}%)"
        else:
            cor = COR_AZUL
            info = f"Gasto: {brl(gasto)}  (sem limite)"
        root.add_widget(self._subtitulo(info, cor))

        sv = ScrollView()
        lista = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        lista.bind(minimum_height=lista.setter("height"))
        itens = area.get("itens", [])
        if not itens:
            lista.add_widget(Label(
                text="Nenhum item.\nToque em + Item.",
                color=COR_CINZA, font_size=dp(14),
                size_hint_y=None, height=dp(50),
            ))
        else:
            for idx, item in enumerate(itens):
                lista.add_widget(self._linha_item(nome, idx, item, COR_VERMELHO))
        sv.add_widget(lista)
        root.add_widget(sv)

        l1 = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        b_add = Button(text="+ Item", background_color=COR_VERDE, background_normal="")
        b_add.bind(on_release=lambda *_: self.popup_item(nome))
        b_lim = Button(text="Limite", background_color=COR_AMARELO, background_normal="", color=(0, 0, 0, 1))
        b_lim.bind(on_release=lambda *_: self.popup_limite(nome))
        l1.add_widget(b_add)
        l1.add_widget(b_lim)
        root.add_widget(l1)

        l2 = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        b_nome = Button(text="Renomear", background_color=COR_AZUL, background_normal="")
        b_nome.bind(on_release=lambda *_: self.popup_renomear(nome))
        b_del = Button(text="Apagar", background_color=COR_VERMELHO, background_normal="")
        b_del.bind(on_release=lambda *_: self.confirmar_apagar(nome))
        l2.add_widget(b_nome)
        l2.add_widget(b_del)
        root.add_widget(l2)

        aba.add_widget(root)
        return aba

    def criar_aba_mais(self):
        aba = TabbedPanelItem(text="+ Área")
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        root.add_widget(self._titulo("Nova área"))
        root.add_widget(Label(
            text="Crie uma nova área administrativa\n(ex.: Fiscal, Marketing, Estoque).",
            color=COR_CINZA, font_size=dp(14), halign="center",
        ))
        btn = Button(
            text="+ Criar área",
            size_hint_y=None, height=dp(50),
            background_color=COR_AZUL, background_normal="",
        )
        btn.bind(on_release=lambda *_: self.popup_nova_area())
        root.add_widget(btn)
        aba.add_widget(root)
        return aba

    def criar_aba_upload(self):
        """Aba restrita para upload de documentações (PDF) do gestor_busingles."""
        aba = TabbedPanelItem(text="Importar")
        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        root.add_widget(self._titulo("Upload Documentação Estoque"))
        root.add_widget(self._subtitulo(
            "Importe o PDF gerado pelo app Contabilidade de Estoque\n(gestor_busingles). Distribui automaticamente\npelas abas (áreas) com o mesmo nome.",
            COR_CINZA
        ))
        root.add_widget(Label(
            text="Se a aba (área) não existir, será necessário criá-la\ncom o nome exato para aceitar a informação do PDF.",
            color=COR_AMARELO, font_size=dp(13),
            size_hint_y=None, height=dp(50),
            halign="center",
        ))

        btn_sel = Button(
            text="Selecionar PDF do Estoque",
            size_hint_y=None, height=dp(50),
            background_color=COR_AZUL, background_normal="",
        )
        btn_sel.bind(on_release=self.popup_selecionar_pdf_estoque)
        root.add_widget(btn_sel)

        self.lbl_status_upload = Label(
            text="Nenhum arquivo processado ainda.",
            color=COR_CINZA, font_size=dp(13),
            size_hint_y=None, height=dp(60),
            halign="center",
        )
        root.add_widget(self.lbl_status_upload)

        aba.add_widget(root)
        return aba

    def popup_selecionar_pdf_estoque(self, *_):
        pasta = escolher_pasta_pdf()
        pdfs = listar_pdfs_pasta(pasta)
        if not pdfs:
            self.aviso("Nenhum PDF", f"Nenhum arquivo PDF encontrado em:\n{pasta}\n\nGere um PDF no app de Estoque primeiro.")
            return

        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(6))
        box.add_widget(Label(text="Selecione o PDF do Estoque:", color=COR_TEXTO, size_hint_y=None, height=dp(28)))

        sv = ScrollView(size_hint_y=None, height=dp(220))
        grid = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))

        def escolher(nome_arq):
            pop.dismiss()
            caminho = os.path.join(pasta, nome_arq)
            self.processar_pdf_estoque(caminho)

        for nome in pdfs[:30]:  # limita a 30
            btn = Button(
                text=nome,
                size_hint_y=None, height=dp(40),
                background_color=COR_CARD, background_normal="",
                font_size=dp(12),
            )
            btn.bind(on_release=lambda _, n=nome: escolher(n))
            grid.add_widget(btn)

        sv.add_widget(grid)
        box.add_widget(sv)

        cancel = Button(text="Cancelar", size_hint_y=None, height=dp(40), background_color=COR_CINZA, background_normal="")
        pop = Popup(title="Upload PDF Estoque", content=box, size_hint=(0.92, None), height=dp(340))
        cancel.bind(on_release=pop.dismiss)
        box.add_widget(cancel)
        pop.open()

    def processar_pdf_estoque(self, caminho):
        textos = extrair_textos_pdf(caminho)
        if not textos:
            self.aviso(
                "OCR / Extração",
                "Nenhum texto encontrado no PDF.\n\n"
                "• PDFs gerados pelos apps (texto embutido): a extração funciona.\n"
                "• PDFs escaneados (imagem): OCR completo precisa de biblioteca externa\n"
                "  (ex.: pytesseract + tesseract no dispositivo).\n\n"
                "Certifique-se de usar o PDF gerado pelo app de Estoque."
            )
            return

        # Verifica se é do gestor (procura por marcadores típicos)
        texto_unido = " ".join(textos).lower()
        if "contabilidade de estoque" not in texto_unido and "estoque por categoria" not in texto_unido:
            self.aviso("PDF inválido", "Este PDF não parece ser do app Contabilidade de Estoque.\nO upload nesta aba é restrito a documentações do gestor_busingles.")
            return

        # Parse categorias e itens
        categorias_encontradas = {}
        categoria_atual = None
        avisos = []
        distribuidos = []

        for t in textos:
            t = t.strip()
            if not t:
                continue
            # Detecta linha de categoria: "Nome  |  valor R$ ..."
            if " |  valor " in t or "| valor " in t.lower():
                nome_cat = t.split("|")[0].strip()
                if nome_cat and len(nome_cat) < 40:
                    categoria_atual = nome_cat
                    categorias_encontradas[categoria_atual] = []
                continue
            # Detecta item: começa com "   - " ou "- "
            if t.startswith("- ") or t.startswith("   - ") or t.startswith("  - "):
                if categoria_atual:
                    # Extrai descrição e tenta pegar valor
                    parte = t.lstrip("- ").strip()
                    # Valor geralmente no final após | Valor: ou similar
                    valor = 0.0
                    desc = parte
                    if "Valor:" in parte or "valor " in parte.lower():
                        # tenta parsear o último valor BRL
                        match = re.search(r'R\$\s*[\d\.,]+', parte)
                        if match:
                            valor_txt = match.group(0)
                            valor = parse_valor(valor_txt) or 0.0
                            desc = parte[:match.start()].strip(" |")
                    if desc:
                        categorias_encontradas[categoria_atual].append({"desc": desc[:80], "valor": valor})
                continue

        if not categorias_encontradas:
            self.aviso("Nada encontrado", "Nenhuma categoria/área identificada no PDF.\nVerifique o formato do relatório.")
            return

        # Distribuição automática
        for cat, itens in categorias_encontradas.items():
            if cat in self.dados["areas"]:
                area = self.dados["areas"][cat]
                for it in itens:
                    # Evita duplicatas simples por descrição
                    if not any(i.get("desc") == it["desc"] for i in area.get("itens", [])):
                        area.setdefault("itens", []).append({
                            "desc": f"[Estoque] {it['desc']}",
                            "valor": round(it["valor"], 2)
                        })
                distribuidos.append(f"{cat}: {len(itens)} item(ns)")
            else:
                avisos.append(f"É necessário criar a aba com o nome '{cat}' para aceitação da informação contida no PDF.")

        self.salvar()
        msg = "Processamento concluído.\n\n"
        if distribuidos:
            msg += "Distribuído:\n" + "\n".join(distribuidos) + "\n\n"
        if avisos:
            msg += "Avisos (crie as abas):\n" + "\n".join(avisos)
        else:
            msg += "Todas as categorias encontradas já possuíam abas correspondentes."

        if hasattr(self, "lbl_status_upload"):
            self.lbl_status_upload.text = msg[:300] + ("..." if len(msg) > 300 else "")
        self.aviso("Upload Estoque", msg)
        self.reconstruir_abas(selecionar="Importar")

    def criar_aba_pdf(self):
        aba = TabbedPanelItem(text="PDF")
        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        root.add_widget(self._titulo("Download PDF do Processo"))

        status = self.status_timer()
        liberado = self.pode_baixar()
        cor_status = COR_VERDE if liberado else COR_AMARELO
        root.add_widget(self._subtitulo(f"Status: {status}", cor_status))

        root.add_widget(Label(
            text="Periodicidade do download:",
            color=COR_TEXTO, font_size=dp(14),
            size_hint_y=None, height=dp(28),
        ))

        linha_p = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(4))
        atual = self.dados.get("periodo_download", "mensal")
        for key, label in [("diario", "Diário"), ("semanal", "Semanal"), ("quinzenal", "Quinzenal"), ("mensal", "Mensal")]:
            btn = Button(
                text=label,
                background_color=COR_AZUL if key == atual else COR_CINZA,
                background_normal="",
                font_size=dp(12),
            )
            btn.bind(on_release=lambda _, k=key: self.definir_periodo(k))
            linha_p.add_widget(btn)
        root.add_widget(linha_p)

        root.add_widget(Label(
            text="O PDF registra o ciclo PODC, níveis de complexidade\ne todos os dados atuais (receitas, áreas, itens, limites).",
            color=COR_CINZA, font_size=dp(13),
            size_hint_y=None, height=dp(50),
            halign="center",
        ))

        btn_pdf = Button(
            text="Baixar PDF" if liberado else "Download bloqueado",
            size_hint_y=None, height=dp(50),
            background_color=COR_VERDE if liberado else COR_CINZA,
            background_normal="",
            disabled=not liberado,
        )
        if liberado:
            btn_pdf.bind(on_release=lambda *_: self.exportar_pdf())
        root.add_widget(btn_pdf)

        btn_info = Button(
            text="Atualizar status",
            size_hint_y=None, height=dp(40),
            background_color=COR_AZUL, background_normal="",
        )
        btn_info.bind(on_release=lambda *_: self.reconstruir_abas(selecionar="PDF"))
        root.add_widget(btn_info)

        aba.add_widget(root)
        return aba

    def definir_periodo(self, periodo):
        self.dados["periodo_download"] = periodo
        self.salvar()
        self.reconstruir_abas(selecionar="PDF")

    # ---------- auxiliares ----------
    def _titulo(self, texto):
        return Label(
            text=texto, color=COR_TEXTO, font_size=dp(18), bold=True,
            size_hint_y=None, height=dp(36),
        )

    def _subtitulo(self, texto, cor=None):
        return Label(
            text=texto, color=cor or COR_CINZA, font_size=dp(13),
            size_hint_y=None, height=dp(26),
        )

    def _secao(self, texto, cor):
        return Label(
            text=texto, color=cor, font_size=dp(15), bold=True,
            size_hint_y=None, height=dp(30), halign="left",
        )

    def _texto(self, texto, cor):
        lab = Label(
            text=texto, color=cor, font_size=dp(13),
            size_hint_y=None, height=dp(36), halign="left", valign="middle",
        )
        lab.bind(size=lambda w, *_: setattr(w, "text_size", (w.width - dp(6), None)))
        return lab

    def _card(self, titulo, valor, cor):
        box = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(70), padding=dp(8))
        with box.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            Color(*COR_CARD)
            box._bg = RoundedRectangle(pos=box.pos, size=box.size, radius=[dp(8)])
        box.bind(pos=lambda w, *_: setattr(w._bg, "pos", w.pos),
                 size=lambda w, *_: setattr(w._bg, "size", w.size))
        box.add_widget(Label(text=titulo, color=COR_CINZA, font_size=dp(12), size_hint_y=None, height=dp(18)))
        box.add_widget(Label(text=valor, color=cor, font_size=dp(20), bold=True))
        return box

    def _card_texto(self, texto, cor):
        lab = Label(
            text=texto, color=cor, font_size=dp(13),
            size_hint_y=None, height=dp(52), halign="left", valign="middle",
        )
        lab.bind(size=lambda w, *_: setattr(w, "text_size", (w.width - dp(12), None)))
        box = BoxLayout(size_hint_y=None, height=dp(56), padding=dp(6))
        with box.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            Color(*COR_CARD)
            box._bg = RoundedRectangle(pos=box.pos, size=box.size, radius=[dp(8)])
        box.bind(pos=lambda w, *_: setattr(w._bg, "pos", w.pos),
                 size=lambda w, *_: setattr(w._bg, "size", w.size))
        box.add_widget(lab)
        return box

    def _linha_item(self, chave, idx, item, cor):
        linha = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(4))
        desc = str(item.get("desc", ""))
        valor = brl(item.get("valor", 0))
        lab = Label(text=f"{desc}  {valor}", color=cor, font_size=dp(13), halign="left", valign="middle")
        lab.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, w.height)))
        ed = Button(text="Editar", size_hint_x=None, width=dp(68), background_color=COR_AZUL, background_normal="", font_size=dp(12))
        ed.bind(on_release=lambda *_: self.popup_item(chave, idx=idx))
        ap = Button(text="X", size_hint_x=None, width=dp(38), background_color=COR_VERMELHO, background_normal="")
        ap.bind(on_release=lambda *_: self.apagar_item(chave, idx))
        linha.add_widget(lab)
        linha.add_widget(ed)
        linha.add_widget(ap)
        return linha

    # ---------- popups ----------
    def _popup_form(self, titulo, campos, ao_ok, texto_ok="Salvar"):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        inputs = []
        for rotulo, hint, inicial in campos:
            box.add_widget(Label(text=rotulo, color=COR_TEXTO, size_hint_y=None, height=dp(20), font_size=dp(13)))
            ti = TextInput(
                text=str(inicial) if inicial is not None else "",
                hint_text=hint, multiline=False,
                size_hint_y=None, height=dp(40), font_size=dp(15),
            )
            inputs.append(ti)
            box.add_widget(ti)
        btns = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        pop = Popup(title=titulo, content=box, size_hint=(0.92, None),
                    height=dp(80 + 72 * len(campos)),
                    title_color=COR_TEXTO, separator_color=COR_AZUL)
        ok = Button(text=texto_ok, background_color=COR_VERDE, background_normal="")
        cancel = Button(text="Cancelar", background_color=COR_CINZA, background_normal="")
        ok.bind(on_release=lambda *_: ao_ok([i.text for i in inputs], pop))
        cancel.bind(on_release=pop.dismiss)
        btns.add_widget(cancel)
        btns.add_widget(ok)
        box.add_widget(btns)
        pop.open()

    def popup_item(self, chave, idx=None):
        if chave == "receitas":
            lista = self.dados["receitas"]
            titulo = "Editar receita" if idx is not None else "Nova receita"
        else:
            lista = self.dados["areas"][chave]["itens"]
            titulo = "Editar item" if idx is not None else f"Novo item — {chave}"
        desc0, val0 = "", ""
        if idx is not None:
            desc0 = lista[idx].get("desc", "")
            val0 = str(lista[idx].get("valor", "")).replace(".", ",")

        def ok(vals, pop):
            desc = (vals[0] or "").strip()
            valor = parse_valor(vals[1])
            if not desc:
                self.aviso("Atenção", "Informe a descrição.")
                return
            if valor is None or valor < 0:
                self.aviso("Atenção", "Informe um valor válido.\nEx.: 1500,90")
                return
            registro = {"desc": desc, "valor": round(valor, 2)}
            if idx is None:
                lista.append(registro)
            else:
                lista[idx] = registro
            self.registrar_entrada()
            self.salvar()
            pop.dismiss()
            sel = "Receitas" if chave == "receitas" else chave
            self.reconstruir_abas(selecionar=sel)

        self._popup_form(
            titulo,
            [("Descrição", "Ex.: Vendas / Aluguel", desc0),
             ("Valor", "Ex.: 1500,90", val0)],
            ok,
        )

    def popup_limite(self, nome):
        atual = self.dados["areas"][nome].get("limite", 0)
        atual_txt = str(atual).replace(".", ",") if atual else ""

        def ok(vals, pop):
            valor = parse_valor(vals[0])
            if valor is None or valor < 0:
                self.aviso("Atenção", "Informe um limite válido (0 = sem limite).")
                return
            self.dados["areas"][nome]["limite"] = round(valor, 2)
            self.salvar()
            pop.dismiss()
            self.reconstruir_abas(selecionar=nome)

        self._popup_form(
            f"Limite — {nome}",
            [("Limite mensal (R$)", "Ex.: 5000,00", atual_txt)],
            ok,
        )

    def popup_renomear(self, nome):
        def ok(vals, pop):
            novo = (vals[0] or "").strip()
            if not novo:
                self.aviso("Atenção", "Nome não pode ser vazio.")
                return
            reservados = {"Resumo", "Receitas", "+ Área", "Processo", "PDF", "Importar"}
            if novo in reservados:
                self.aviso("Atenção", "Nome reservado.")
                return
            if novo != nome and novo in self.dados["areas"]:
                self.aviso("Atenção", "Já existe uma área com esse nome.")
                return
            self.dados["areas"][novo] = self.dados["areas"].pop(nome)
            self.dados["ordem"] = [novo if n == nome else n for n in self.dados["ordem"]]
            self.salvar()
            pop.dismiss()
            self.reconstruir_abas(selecionar=novo)

        self._popup_form(
            "Renomear área",
            [("Novo nome", "Ex.: Fiscal, Estoque", nome)],
            ok, "Renomear",
        )

    def popup_nova_area(self):
        def ok(vals, pop):
            nome = (vals[0] or "").strip()
            limite = parse_valor(vals[1]) or 0.0
            if not nome:
                self.aviso("Atenção", "Informe o nome da área.")
                return
            reservados = {"Resumo", "Receitas", "+ Área", "Processo", "PDF", "Importar"}
            if nome in reservados or nome in self.dados["areas"]:
                self.aviso("Atenção", "Nome já existe ou é reservado.")
                return
            self.dados["areas"][nome] = {"limite": round(float(limite), 2), "itens": [], "responsavel": "Gestor"}
            self.dados["ordem"].append(nome)
            self.salvar()
            pop.dismiss()
            self.reconstruir_abas(selecionar=nome)

        self._popup_form(
            "Nova área",
            [("Nome da área", "Ex.: Fiscal", ""),
             ("Limite (opcional)", "Ex.: 2000,00", "")],
            ok, "Criar",
        )

    def apagar_item(self, chave, idx):
        if chave == "receitas":
            lista = self.dados["receitas"]
            sel = "Receitas"
        else:
            lista = self.dados["areas"][chave]["itens"]
            sel = chave
        if 0 <= idx < len(lista):
            lista.pop(idx)
            self.salvar()
            self.reconstruir_abas(selecionar=sel)

    def confirmar_apagar(self, nome):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        box.add_widget(Label(text=f"Apagar a área '{nome}' e todos os itens?", color=COR_TEXTO))
        btns = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(8))
        pop = Popup(title="Confirmar", content=box, size_hint=(0.85, None), height=dp(170))
        sim = Button(text="Apagar", background_color=COR_VERMELHO, background_normal="")
        nao = Button(text="Cancelar", background_color=COR_CINZA, background_normal="")

        def apagar(*_):
            self.dados["areas"].pop(nome, None)
            self.dados["ordem"] = [n for n in self.dados["ordem"] if n != nome]
            self.salvar()
            pop.dismiss()
            self.reconstruir_abas(selecionar="Resumo")

        sim.bind(on_release=apagar)
        nao.bind(on_release=pop.dismiss)
        btns.add_widget(nao)
        btns.add_widget(sim)
        box.add_widget(btns)
        pop.open()

    def montar_relatorio_pdf(self, caminho):
        agora = datetime.now().strftime("%d/%m/%Y %H:%M")
        rec = self.total_receitas()
        desp = self.total_despesas()
        sal = self.saldo()
        doc = RelatorioPDF()
        doc.titulo("Relatorio Administrativo PME")
        doc.paragrafo("Gerado em %s" % agora)
        doc.paragrafo("Periodo configurado: %s" % self.dados.get("periodo_download", "mensal"))
        doc.espaco(6)
        doc.linha_h(doc.y)
        doc.espaco(10)

        doc.subtitulo("Processo PODC")
        doc.paragrafo("1. Planejar: metas e limites por area")
        doc.paragrafo("2. Organizar: estrutura de areas e responsabilidades")
        doc.paragrafo("3. Dirigir: registro de receitas e despesas")
        doc.paragrafo("4. Controlar: monitoramento de desvios e saldo")
        doc.espaco(8)

        doc.subtitulo("Resumo financeiro")
        doc.paragrafo("Receitas totais: %s" % brl(rec))
        doc.paragrafo("Despesas totais: %s" % brl(desp))
        doc.paragrafo("Saldo: %s" % brl(sal))
        doc.espaco(8)

        doc.subtitulo("Receitas")
        if not self.dados["receitas"]:
            doc.paragrafo("Nenhuma receita lancada.")
        else:
            for item in self.dados["receitas"]:
                doc.paragrafo("- %s ........ %s" % (item.get("desc", ""), brl(item.get("valor", 0))))
        doc.espaco(8)

        doc.subtitulo("Areas e despesas")
        for nome in self.dados["ordem"]:
            if nome not in self.dados["areas"]:
                continue
            area = self.dados["areas"][nome]
            gasto = self.total_area(nome)
            limite = float(area.get("limite", 0) or 0)
            if limite > 0:
                doc.paragrafo("%s | gasto %s | limite %s" % (nome, brl(gasto), brl(limite)))
            else:
                doc.paragrafo("%s | gasto %s" % (nome, brl(gasto)))
            for item in area.get("itens", []):
                doc.paragrafo("   - %s ........ %s" % (item.get("desc", ""), brl(item.get("valor", 0))))
            doc.espaco(4)

        doc.espaco(10)
        doc.paragrafo("Niveis de complexidade registrados no processo:")
        doc.paragrafo("- Baixa: registros operacionais diarios")
        doc.paragrafo("- Media: analise de limites e coordenacao")
        doc.paragrafo("- Alta: decisoes estrategicas e alocacao de recursos")
        doc.espaco(12)
        doc.paragrafo("Arquivo gerado pelo app Adm PME.")
        doc.gravar(caminho)

    def exportar_pdf(self):
        if not self.pode_baixar():
            self.aviso("Bloqueado", "O download ainda não está liberado conforme a periodicidade.")
            return
        pasta = escolher_pasta_pdf()
        nome = "adm_pme_%s.pdf" % datetime.now().strftime("%Y-%m-%d_%H-%M")
        caminho = os.path.join(pasta, nome)
        try:
            self.montar_relatorio_pdf(caminho)
            self.dados["ultimo_download"] = datetime.now().isoformat()
            self.salvar()
        except Exception as e:
            self.aviso("Erro ao gerar PDF", str(e))
            return
        self.aviso("PDF salvo", "Arquivo gerado em:\n%s" % caminho)
        self.reconstruir_abas(selecionar="PDF")

    def aviso(self, titulo, msg):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(Label(text=msg, color=COR_TEXTO))
        btn = Button(text="OK", size_hint_y=None, height=dp(40), background_color=COR_AZUL, background_normal="")
        pop = Popup(title=titulo, content=box, size_hint=(0.85, None), height=dp(180))
        btn.bind(on_release=pop.dismiss)
        box.add_widget(btn)
        pop.open()


if __name__ == "__main__":
    AdmPmeApp().run()
