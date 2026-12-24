#Pydroid run kivy
# -*- coding: utf-8 -*-
"""
Contabilidade de Estoque — Pydroid 3 / Kivy
Controle de estoque por categorias, produtos, quantidades, custos,
preços, métricas de rentabilidade, simulação de precificação,
validades, fechamento de caixa (com validação de saldo), fornecedores,
fluxo de caixa, alertas e históricos.
Os dados são salvos em contabilidade_estoque.json.
Botões de relatório usam apenas o texto "PDF".
"""

import json
import os
import re
from datetime import datetime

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

# Cores
COR_FUNDO = get_color_from_hex("#1B2838")
COR_CARD = get_color_from_hex("#243447")
COR_VERDE = get_color_from_hex("#2ECC71")
COR_VERMELHO = get_color_from_hex("#E74C3C")
COR_AMARELO = get_color_from_hex("#F1C40F")
COR_AZUL = get_color_from_hex("#3498DB")
COR_TEXTO = get_color_from_hex("#ECF0F1")
COR_CINZA = get_color_from_hex("#95A5A6")

PASTA_SCRIPT = os.path.dirname(os.path.abspath(__file__))
ARQUIVO = os.path.join(PASTA_SCRIPT, "contabilidade_estoque.json")

DADOS_INICIAIS = {
    "categorias": {
        "Alimentos": {"itens": []},
        "Limpeza": {"itens": []},
        "Bebidas": {"itens": []},
    },
    "ordem": ["Alimentos", "Limpeza", "Bebidas"],
    "movimentacoes": [],
    "correcoes": [],
    "validades": [],
    "caixas": [],
    "fornecedores": [],
    "nfce": [],
    "nfce_sequencial": 1,
}


def brl(valor):
    """Formata número no padrão brasileiro."""
    try:
        v = float(valor)
    except (TypeError, ValueError):
        v = 0.0
    s = f"{v:,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def qtd_fmt(valor):
    try:
        v = float(valor)
    except (TypeError, ValueError):
        v = 0.0
    if v == int(v):
        return str(int(v))
    return f"{v:.2f}".replace(".", ",")


def parse_valor(texto):
    """Aceita 10,50 / 10.50 / 1.500,90."""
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
    """Gera PDF A4 com fontes padrão (não precisa instalar reportlab/fpdf)."""

    LARGURA = 595.27
    ALTURA = 841.89
    MARGEM = 40

    def __init__(self):
        self.paginas = []
        self.data_header = ""
        self._nova_pagina()

    def definir_data_header(self, data_str):
        self.data_header = data_str
        # Recria a primeira página já com a data no cabeçalho
        if self.paginas:
            self.paginas = []
            self._nova_pagina()

    def _nova_pagina(self):
        self.comandos = []
        self.y = self.ALTURA - self.MARGEM
        self.paginas.append(self.comandos)
        if self.data_header:
            # Data no canto superior esquerdo
            self.texto(self.MARGEM, self.ALTURA - 22, self.data_header, tamanho=9, negrito=False)
            self.y = self.ALTURA - self.MARGEM - 14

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
        max_chars = 92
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

    def assinar(self, responsavel="Responsavel pelo sistema", certificado=""):
        """Adiciona bloco de assinatura visual + hash de integridade + identificação de certificado."""
        import hashlib
        self.espaco(16)
        self._garantir_espaco(100)
        self.linha_h(self.y)
        self.y -= 14
        self.texto(self.MARGEM, self.y, "ASSINATURA E INTEGRIDADE", tamanho=11, negrito=True)
        self.y -= 16
        self.texto(self.MARGEM, self.y, "Responsavel: %s" % responsavel, tamanho=10)
        self.y -= 13
        if certificado:
            self.texto(self.MARGEM, self.y, "Certificado: %s" % certificado, tamanho=10)
            self.y -= 13
        else:
            self.texto(self.MARGEM, self.y, "Certificado / Identificacao: _______________________________", tamanho=10)
            self.y -= 13
        self.texto(self.MARGEM, self.y, "Data: %s" % datetime.now().strftime("%d/%m/%Y %H:%M"), tamanho=10)
        self.y -= 13
        # Gera um hash simples do conteúdo acumulado até aqui
        conteudo = "\n".join("\n".join(p) for p in self.paginas)
        h = hashlib.sha256(conteudo.encode("utf-8", "replace")).hexdigest()[:32]
        self.texto(self.MARGEM, self.y, "Hash SHA-256: %s" % h, tamanho=8)
        self.y -= 14
        self.texto(self.MARGEM, self.y, "________________________________________", tamanho=10)
        self.y -= 12
        self.texto(self.MARGEM, self.y, "Assinatura do responsavel", tamanho=9)
        self.y -= 16
        self.texto(self.MARGEM, self.y, "Documento gerado eletronicamente. Verifique o hash para confirmar integridade.", tamanho=8)

    def gravar(self, caminho):
        objetos = []
        objetos.append("<< /Type /Catalog /Pages 2 0 R >>")
        kids = []
        conteudos = []
        for cmds in self.paginas:
            stream = "\n".join(cmds).encode("latin-1", "replace")
            conteudos.append(stream)
        n_pag = len(self.paginas)
        font_reg = 3
        font_bld = 4
        primeiro_page = 5
        kids_refs = []
        for i in range(n_pag):
            kids_refs.append("%d 0 R" % (primeiro_page + i * 2))
        objetos.append(
            "<< /Type /Pages /Kids [%s] /Count %d >>" % (" ".join(kids_refs), n_pag)
        )
        objetos.append(
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
        )
        objetos.append(
            "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
        )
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
                teste = os.path.join(pasta, ".teste_escrita_estoque")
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
        try:
            conteudo = raw.decode("latin-1", "replace")
        except Exception:
            conteudo = raw.decode("utf-8", "replace")

        padroes = [
            r'\((.*?)\)\s*Tj',
            r'\((.*?)\)\s*TJ',
            r'\[(.*?)\]\s*TJ',
        ]
        textos = []
        for padrao in padroes:
            encontrados = re.findall(padrao, conteudo, re.DOTALL)
            textos.extend(encontrados)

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


class ContabilidadeEstoqueApp(App):
    title = "Contabilidade de Estoque"

    def build(self):
        Window.clearcolor = COR_FUNDO
        self.dados = self.carregar()
        self.painel = TabbedPanel(
            do_default_tab=False,
            tab_pos="top_mid",
            tab_height=dp(42),
            tab_width=dp(110),
            background_color=COR_FUNDO,
            background_image="",
        )
        self.reconstruir_abas()
        return self.painel

    # ---------- persistência ----------
    def carregar(self):
        if os.path.exists(ARQUIVO):
            try:
                with open(ARQUIVO, "r", encoding="utf-8") as f:
                    dados = json.load(f)
                dados.setdefault("categorias", {})
                dados.setdefault("ordem", list(dados.get("categorias", {}).keys()))
                dados.setdefault("movimentacoes", [])
                dados.setdefault("correcoes", [])
                dados.setdefault("validades", [])
                dados.setdefault("caixas", [])
                dados.setdefault("fornecedores", [])
                dados.setdefault("nfce", [])
                dados.setdefault("nfce_sequencial", 1)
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

    # ---------- totais e status ----------
    def valor_item(self, item):
        return float(item.get("qtd", 0) or 0) * float(item.get("custo", 0) or 0)

    def lucro_potencial_item(self, item):
        qtd = float(item.get("qtd", 0) or 0)
        custo = float(item.get("custo", 0) or 0)
        preco = float(item.get("preco", 0) or 0)
        if preco > custo and qtd > 0:
            return qtd * (preco - custo)
        return 0.0

    def margem_pct(self, item):
        """Margem de lucro % = (preço - custo) / preço * 100"""
        custo = float(item.get("custo", 0) or 0)
        preco = float(item.get("preco", 0) or 0)
        if preco <= 0:
            return 0.0
        return ((preco - custo) / preco) * 100.0

    def markup_pct(self, item):
        """Markup % = (preço - custo) / custo * 100"""
        custo = float(item.get("custo", 0) or 0)
        preco = float(item.get("preco", 0) or 0)
        if custo <= 0:
            return 0.0
        return ((preco - custo) / custo) * 100.0

    def margem_media_ponderada(self):
        """Margem média ponderada pelo valor do estoque."""
        total_valor = 0.0
        total_ponderado = 0.0
        for nome in self.dados["ordem"]:
            if nome not in self.dados["categorias"]:
                continue
            for item in self.dados["categorias"][nome].get("itens", []):
                val = self.valor_item(item)
                if val > 0:
                    total_valor += val
                    total_ponderado += val * self.margem_pct(item)
        if total_valor <= 0:
            return 0.0
        return total_ponderado / total_valor

    def lucro_potencial_total(self):
        total = 0.0
        for nome in self.dados["ordem"]:
            if nome not in self.dados["categorias"]:
                continue
            for item in self.dados["categorias"][nome].get("itens", []):
                total += self.lucro_potencial_item(item)
        return total

    def valor_categoria(self, nome):
        cat = self.dados["categorias"].get(nome, {"itens": []})
        return sum(self.valor_item(i) for i in cat.get("itens", []))

    def valor_total_estoque(self):
        return sum(self.valor_categoria(n) for n in self.dados["categorias"])

    def total_produtos(self):
        return sum(len(c.get("itens", [])) for c in self.dados["categorias"].values())

    def status_item(self, item):
        qtd = float(item.get("qtd", 0) or 0)
        minimo = float(item.get("minimo", 0) or 0)
        if qtd <= 0:
            return "ZERADO", COR_VERMELHO
        if minimo > 0 and qtd <= minimo:
            return "BAIXO", COR_AMARELO
        return "OK", COR_VERDE

    def itens_alerta(self):
        alertas = []
        for nome in self.dados["ordem"]:
            if nome not in self.dados["categorias"]:
                continue
            for item in self.dados["categorias"][nome].get("itens", []):
                status, _ = self.status_item(item)
                if status != "OK":
                    alertas.append((nome, item, status))
        return alertas

    def registrar_movimentacao(self, categoria, produto, tipo, quantidade, qtd_anterior, qtd_nova, custo=0.0, obs=""):
        """Registra uma movimentação no histórico (máx. 500 entradas)."""
        qtd = abs(float(quantidade))
        valor_mov = round(qtd * float(custo or 0), 2)
        mov = {
            "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "categoria": categoria,
            "produto": produto,
            "tipo": tipo,  # entrada, saida, ajuste, criacao, exclusao
            "quantidade": round(float(quantidade), 3),
            "qtd_anterior": round(float(qtd_anterior), 3),
            "qtd_nova": round(float(qtd_nova), 3),
            "custo": round(float(custo or 0), 2),
            "valor_mov": valor_mov,
            "obs": obs or "",
        }
        self.dados.setdefault("movimentacoes", []).insert(0, mov)  # mais recentes primeiro
        # Limita o histórico para não crescer indefinidamente
        if len(self.dados["movimentacoes"]) > 500:
            self.dados["movimentacoes"] = self.dados["movimentacoes"][:500]

    # ---------- abas ----------
    def reconstruir_abas(self, selecionar=None):
        self.painel.clear_tabs()
        self.painel.add_widget(self.criar_aba_resumo())
        self.painel.add_widget(self.criar_aba_historico())
        self.painel.add_widget(self.criar_aba_correcoes())
        self.painel.add_widget(self.criar_aba_validades())
        self.painel.add_widget(self.criar_aba_caixa())
        self.painel.add_widget(self.criar_aba_fornecedores())
        self.painel.add_widget(self.criar_aba_nfce())
        for nome in self.dados["ordem"]:
            if nome in self.dados["categorias"]:
                self.painel.add_widget(self.criar_aba_categoria(nome))
        self.painel.add_widget(self.criar_aba_upload())
        self.painel.add_widget(self.criar_aba_mais())
        if selecionar:
            Clock.schedule_once(lambda *_: self._selecionar_aba(selecionar), 0.05)

    def _selecionar_aba(self, texto):
        for tab in self.painel.tab_list:
            if getattr(tab, "text", "") == texto:
                self.painel.switch_to(tab)
                break

    def criar_aba_resumo(self):
        aba = TabbedPanelItem(text="Resumo")
        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))

        root.add_widget(self._titulo("Resumo do Estoque"))

        cards = GridLayout(cols=1, spacing=dp(8), size_hint_y=None)
        cards.bind(minimum_height=cards.setter("height"))

        total_val = self.valor_total_estoque()
        lucro_pot = self.lucro_potencial_total()
        margem_med = self.margem_media_ponderada()
        n_prod = self.total_produtos()
        alertas = self.itens_alerta()

        cards.add_widget(self._card_valor("Valor total do estoque", brl(total_val), COR_AZUL))
        cards.add_widget(self._card_valor("Lucro potencial", brl(lucro_pot), COR_VERDE))
        cards.add_widget(self._card_valor("Margem média ponderada", f"{margem_med:.1f}%", COR_AMARELO))
        cards.add_widget(self._card_valor("Total de produtos", str(n_prod), COR_TEXTO))
        cards.add_widget(self._card_valor("Itens com alerta", str(len(alertas)), COR_AMARELO if alertas else COR_VERDE))

        cards.add_widget(Label(
            text="Alertas de estoque",
            color=COR_TEXTO,
            font_size=dp(16),
            bold=True,
            size_hint_y=None,
            height=dp(28),
            halign="left",
        ))

        if not alertas:
            cards.add_widget(self._card_texto("Nenhum item com estoque baixo ou zerado.", COR_VERDE))
        else:
            for nome_cat, item, status in alertas:
                qtd = qtd_fmt(item.get("qtd", 0))
                minimo = qtd_fmt(item.get("minimo", 0))
                texto = f"{nome_cat} — {item.get('desc', '')}\nQtd: {qtd}  |  Mínimo: {minimo}  |  {status}"
                cor = COR_VERMELHO if status == "ZERADO" else COR_AMARELO
                cards.add_widget(self._card_texto(texto, cor))

        cards.add_widget(Label(
            text="Valor por categoria",
            color=COR_TEXTO,
            font_size=dp(16),
            bold=True,
            size_hint_y=None,
            height=dp(28),
            halign="left",
        ))

        for nome in self.dados["ordem"]:
            if nome not in self.dados["categorias"]:
                continue
            val = self.valor_categoria(nome)
            n_itens = len(self.dados["categorias"][nome].get("itens", []))
            texto = f"{nome}\n{brl(val)}  ({n_itens} produto(s))"
            cards.add_widget(self._card_texto(texto, COR_AZUL))

        sv = ScrollView()
        sv.add_widget(cards)
        root.add_widget(sv)

        linha_btn = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        btn = Button(
            text="Atualizar resumo",
            background_color=COR_AZUL,
            background_normal="",
        )
        btn.bind(on_release=lambda *_: self.reconstruir_abas(selecionar="Resumo"))
        pdf_btn = Button(
            text="PDF",
            background_color=COR_VERDE,
            background_normal="",
        )
        pdf_btn.bind(on_release=lambda *_: self.exportar_pdf())
        linha_btn.add_widget(btn)
        linha_btn.add_widget(pdf_btn)
        root.add_widget(linha_btn)
        aba.add_widget(root)
        return aba

    def criar_aba_historico(self):
        aba = TabbedPanelItem(text="Histórico")
        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        root.add_widget(self._titulo("Histórico de Movimentações"))

        movs = self.dados.get("movimentacoes", [])
        root.add_widget(self._subtitulo(f"Últimas {len(movs)} movimentações (mais recentes primeiro)", COR_CINZA))

        sv = ScrollView()
        lista = GridLayout(cols=1, spacing=dp(4), size_hint_y=None, padding=dp(2))
        lista.bind(minimum_height=lista.setter("height"))

        if not movs:
            lista.add_widget(Label(
                text="Nenhuma movimentação registrada ainda.\nEntradas, saídas e ajustes aparecerão aqui.",
                color=COR_CINZA,
                font_size=dp(14),
                size_hint_y=None,
                height=dp(70),
            ))
        else:
            for mov in movs[:100]:  # mostra as 100 mais recentes na tela
                tipo = mov.get("tipo", "")
                cor = COR_VERDE if tipo in ("entrada", "criacao") else (COR_VERMELHO if tipo in ("saida", "exclusao") else COR_AMARELO)
                texto = (
                    f"{mov.get('data', '')}  |  {mov.get('categoria', '')}\n"
                    f"{mov.get('produto', '')}  —  {tipo.upper()}: {qtd_fmt(mov.get('quantidade', 0))}\n"
                    f"De {qtd_fmt(mov.get('qtd_anterior', 0))} para {qtd_fmt(mov.get('qtd_nova', 0))}\n"
                    f"Valor: {brl(mov.get('valor_mov', 0))}"
                )
                if mov.get("obs"):
                    texto += f"\nObs: {mov.get('obs')}"
                # Card um pouco mais alto para caber o valor
                card = self._card_texto(texto, cor)
                card.height = dp(78)
                if hasattr(card, "children") and card.children:
                    card.children[0].height = dp(70)
                lista.add_widget(card)

        sv.add_widget(lista)
        root.add_widget(sv)

        btn_atualizar = Button(
            text="Atualizar histórico",
            size_hint_y=None,
            height=dp(46),
            background_color=COR_AZUL,
            background_normal="",
        )
        btn_atualizar.bind(on_release=lambda *_: self.reconstruir_abas(selecionar="Histórico"))
        btn_limpar = Button(
            text="Limpar histórico",
            size_hint_y=None,
            height=dp(46),
            background_color=COR_VERMELHO,
            background_normal="",
        )
        btn_limpar.bind(on_release=self.limpar_historico_movimentacoes)
        linha = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        linha.add_widget(btn_atualizar)
        linha.add_widget(btn_limpar)
        root.add_widget(linha)
        aba.add_widget(root)
        return aba

    def limpar_historico_movimentacoes(self, *_):
        self.dados["movimentacoes"] = []
        self.salvar()
        self.reconstruir_abas(selecionar="Histórico")
        self.aviso("Limpo", "Histórico de movimentações apagado.")

    def criar_aba_correcoes(self):
        aba = TabbedPanelItem(text="Correções")
        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        root.add_widget(self._titulo("Correções de Valor"))
        root.add_widget(self._subtitulo(
            "Selecione um produto cadastrado, informe o valor real\ne calcule a diferença (cadastrado − real).",
            COR_CINZA
        ))

        # Botão para nova correção
        btn_nova = Button(
            text="+ Nova Correção",
            size_hint_y=None,
            height=dp(46),
            background_color=COR_AZUL,
            background_normal="",
        )
        btn_nova.bind(on_release=lambda *_: self.popup_selecionar_produto_correcao())
        root.add_widget(btn_nova)

        # Lista de correções
        correcoes = self.dados.get("correcoes", [])
        root.add_widget(self._subtitulo(f"{len(correcoes)} correção(ões) registrada(s)", COR_CINZA))

        sv = ScrollView()
        lista = GridLayout(cols=1, spacing=dp(4), size_hint_y=None, padding=dp(2))
        lista.bind(minimum_height=lista.setter("height"))

        if not correcoes:
            lista.add_widget(Label(
                text="Nenhuma correção ainda.\nToque em + Nova Correção.",
                color=COR_CINZA,
                font_size=dp(14),
                size_hint_y=None,
                height=dp(60),
            ))
        else:
            for corr in correcoes[:50]:
                dif = corr.get("diferenca", 0)
                cor = COR_VERDE if dif >= 0 else COR_VERMELHO
                texto = (
                    f"{corr.get('data', '')}  |  {corr.get('categoria', '')}\n"
                    f"{corr.get('produto', '')}\n"
                    f"Cadastrado: {brl(corr.get('valor_cadastrado', 0))}  |  Real: {brl(corr.get('valor_real', 0))}\n"
                    f"Diferença: {brl(dif)}  (qtd: {qtd_fmt(corr.get('qtd', 0))})"
                )
                card = self._card_texto(texto, cor)
                card.height = dp(80)
                if hasattr(card, "children") and card.children:
                    card.children[0].height = dp(72)
                lista.add_widget(card)

        sv.add_widget(lista)
        root.add_widget(sv)

        # Botões de ação
        linha_btn = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        btn_pdf = Button(
            text="PDF",
            background_color=COR_VERDE,
            background_normal="",
        )
        btn_pdf.bind(on_release=lambda *_: self.exportar_pdf_correcoes())
        btn_atual = Button(
            text="Atualizar",
            background_color=COR_AZUL,
            background_normal="",
        )
        btn_atual.bind(on_release=lambda *_: self.reconstruir_abas(selecionar="Correções"))
        linha_btn.add_widget(btn_atual)
        linha_btn.add_widget(btn_pdf)
        root.add_widget(linha_btn)

        aba.add_widget(root)
        return aba

    def popup_selecionar_produto_correcao(self):
        """Popup para escolher categoria e produto já cadastrado."""
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(Label(text="Selecione a categoria:", color=COR_TEXTO, size_hint_y=None, height=dp(24)))

        # Lista de categorias
        cats = [n for n in self.dados["ordem"] if n in self.dados["categorias"]]
        if not cats:
            self.aviso("Atenção", "Não há categorias com produtos cadastrados.")
            return

        scroll_cats = ScrollView(size_hint_y=None, height=dp(120))
        grid_cats = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        grid_cats.bind(minimum_height=grid_cats.setter("height"))

        def escolher_cat(cat_nome):
            pop.dismiss()
            self.popup_selecionar_produto_da_categoria(cat_nome)

        for cat in cats:
            n_itens = len(self.dados["categorias"][cat].get("itens", []))
            btn = Button(
                text=f"{cat} ({n_itens} produto(s))",
                size_hint_y=None,
                height=dp(40),
                background_color=COR_AZUL,
                background_normal="",
            )
            btn.bind(on_release=lambda _, c=cat: escolher_cat(c))
            grid_cats.add_widget(btn)

        scroll_cats.add_widget(grid_cats)
        box.add_widget(scroll_cats)

        cancel = Button(text="Cancelar", size_hint_y=None, height=dp(40), background_color=COR_CINZA, background_normal="")
        pop = Popup(title="Nova Correção — Categoria", content=box, size_hint=(0.9, None), height=dp(280))
        cancel.bind(on_release=pop.dismiss)
        box.add_widget(cancel)
        pop.open()

    def popup_selecionar_produto_da_categoria(self, categoria):
        itens = self.dados["categorias"].get(categoria, {}).get("itens", [])
        if not itens:
            self.aviso("Atenção", f"A categoria '{categoria}' não tem produtos.")
            return

        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(Label(text=f"Produtos em {categoria}:", color=COR_TEXTO, size_hint_y=None, height=dp(24)))

        scroll = ScrollView(size_hint_y=None, height=dp(180))
        grid = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))

        def escolher(idx):
            pop.dismiss()
            self.popup_form_correcao(categoria, idx)

        for idx, item in enumerate(itens):
            desc = item.get("desc", "?")
            qtd = qtd_fmt(item.get("qtd", 0))
            custo = brl(item.get("custo", 0))
            btn = Button(
                text=f"{desc}  |  Qtd: {qtd}  |  Custo: {custo}",
                size_hint_y=None,
                height=dp(42),
                background_color=COR_CARD,
                background_normal="",
                font_size=dp(12),
            )
            btn.bind(on_release=lambda _, i=idx: escolher(i))
            grid.add_widget(btn)

        scroll.add_widget(grid)
        box.add_widget(scroll)

        cancel = Button(text="Cancelar", size_hint_y=None, height=dp(40), background_color=COR_CINZA, background_normal="")
        pop = Popup(title=f"Selecione o produto — {categoria}", content=box, size_hint=(0.92, None), height=dp(340))
        cancel.bind(on_release=pop.dismiss)
        box.add_widget(cancel)
        pop.open()

    def popup_form_correcao(self, categoria, idx):
        item = self.dados["categorias"][categoria]["itens"][idx]
        desc = item.get("desc", "")
        qtd = float(item.get("qtd", 0) or 0)
        custo_unit = float(item.get("custo", 0) or 0)
        valor_cadastrado_unit = custo_unit  # valor unitário cadastrado

        def ok(vals, pop):
            nome_corr = (vals[0] or desc).strip() or desc
            valor_real = parse_valor(vals[1])
            if valor_real is None or valor_real < 0:
                self.aviso("Atenção", "Informe um valor real válido (ex.: 25,90).")
                return
            # Subtração: valor cadastrado (unitário) − valor real
            diferenca_unit = valor_cadastrado_unit - valor_real
            diferenca_total = diferenca_unit * qtd

            registro = {
                "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
                "categoria": categoria,
                "produto": nome_corr,
                "produto_original": desc,
                "qtd": round(qtd, 3),
                "valor_cadastrado": round(valor_cadastrado_unit, 2),
                "valor_real": round(valor_real, 2),
                "diferenca_unit": round(diferenca_unit, 2),
                "diferenca": round(diferenca_total, 2),
            }
            self.dados.setdefault("correcoes", []).insert(0, registro)
            if len(self.dados["correcoes"]) > 300:
                self.dados["correcoes"] = self.dados["correcoes"][:300]
            self.salvar()
            pop.dismiss()
            self.reconstruir_abas(selecionar="Correções")
            self.aviso(
                "Correção registrada",
                f"{nome_corr}\n"
                f"Cadastrado: {brl(valor_cadastrado_unit)}\n"
                f"Real: {brl(valor_real)}\n"
                f"Diferença unit.: {brl(diferenca_unit)}\n"
                f"Diferença total: {brl(diferenca_total)}"
            )

        self._popup_form(
            f"Correção — {desc}",
            [
                ("Nome do produto (opcional)", "Deixe em branco para usar o nome original", desc),
                ("Valor real unitário (R$)", "Ex.: 28,50", ""),
            ],
            ok,
            texto_ok="Calcular e Salvar",
        )

    def exportar_pdf_correcoes(self):
        pasta = escolher_pasta_pdf()
        nome = "correcoes_estoque_%s.pdf" % datetime.now().strftime("%Y-%m-%d_%H-%M")
        caminho = os.path.join(pasta, nome)
        try:
            self.montar_pdf_correcoes(caminho)
        except Exception as e:
            self.aviso("Erro ao gerar PDF", str(e))
            return
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(Label(
            text="PDF de correções salvo em:\n\n%s" % caminho,
            color=COR_TEXTO,
            font_size=dp(13),
            halign="center",
            valign="middle",
        ))
        box.children[0].bind(size=lambda w, *_: setattr(w, "text_size", (w.width, w.height)))
        btns = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        ok = Button(text="OK", background_color=COR_AZUL, background_normal="")
        pop = Popup(title="PDF Correções", content=box, size_hint=(0.92, None), height=dp(220))
        ok.bind(on_release=pop.dismiss)
        btns.add_widget(ok)
        box.add_widget(btns)
        pop.open()

    def montar_pdf_correcoes(self, caminho):
        agora = datetime.now().strftime("%d/%m/%Y %H:%M")
        correcoes = self.dados.get("correcoes", [])
        doc = RelatorioPDF()
        doc.definir_data_header(agora)
        doc.titulo("Histórico de Correções de Valor")
        doc.paragrafo("Relatorio gerado em %s" % agora)
        doc.espaco(6)
        doc.linha_h(doc.y)
        doc.espaco(12)

        doc.subtitulo("Resumo")
        doc.paragrafo("Total de correções: %d" % len(correcoes))
        if correcoes:
            soma_dif = sum(c.get("diferenca", 0) for c in correcoes)
            doc.paragrafo("Soma das diferenças (total): %s" % brl(soma_dif))
        doc.espaco(10)

        doc.subtitulo("Detalhamento")
        if not correcoes:
            doc.paragrafo("Nenhuma correção registrada.")
        else:
            for c in correcoes:
                doc.paragrafo(
                    "%s | %s | %s"
                    % (c.get("data", ""), c.get("categoria", ""), c.get("produto", "")),
                    tamanho=11
                )
                doc.paragrafo(
                    "   Cadastrado: %s  |  Real: %s  |  Dif. unit.: %s  |  Dif. total: %s  |  Qtd: %s"
                    % (
                        brl(c.get("valor_cadastrado", 0)),
                        brl(c.get("valor_real", 0)),
                        brl(c.get("diferenca_unit", 0)),
                        brl(c.get("diferenca", 0)),
                        qtd_fmt(c.get("qtd", 0)),
                    )
                )
                doc.espaco(4)
        doc.espaco(16)
        doc.paragrafo("Este relatório é independente do estoque principal.")
        doc.paragrafo("Arquivo gerado pelo app Contabilidade de Estoque (Pydroid 3).")
        doc.assinar()
        doc.gravar(caminho)

    # ---------- Validades ----------
    def criar_aba_validades(self):
        aba = TabbedPanelItem(text="Validades")
        root = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        root.add_widget(self._titulo("Gestor de Validades"))

        # Formulário com scroll
        sv_form = ScrollView(size_hint_y=0.42)
        col = GridLayout(cols=1, spacing=dp(6), size_hint_y=None, padding=dp(4))
        col.bind(minimum_height=col.setter("height"))
        self.in_val_nome = TextInput(hint_text="Nome do produto", multiline=False, size_hint_y=None, height=dp(42))
        self.in_val_lote = TextInput(hint_text="Lote (opcional)", multiline=False, size_hint_y=None, height=dp(42))
        self.in_val_validade = TextInput(hint_text="Validade dd/mm/aaaa", multiline=False, size_hint_y=None, height=dp(42))
        self.in_val_qtd = TextInput(hint_text="Quantidade (opcional)", multiline=False, size_hint_y=None, height=dp(42))
        for w in (self.in_val_nome, self.in_val_lote, self.in_val_validade, self.in_val_qtd):
            col.add_widget(w)
        btn_salvar = Button(text="Salvar validade", size_hint_y=None, height=dp(42),
                            background_color=COR_VERDE, background_normal="")
        btn_salvar.bind(on_release=self.salvar_validade)
        col.add_widget(btn_salvar)
        sv_form.add_widget(col)
        root.add_widget(sv_form)

        # Lista
        sv = ScrollView()
        self.lista_validades = GridLayout(cols=1, spacing=dp(4), size_hint_y=None, padding=dp(2))
        self.lista_validades.bind(minimum_height=self.lista_validades.setter("height"))
        sv.add_widget(self.lista_validades)
        root.add_widget(sv)

        linha = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(6))
        btn_atual = Button(text="Atualizar", background_color=COR_AZUL, background_normal="")
        btn_atual.bind(on_release=lambda *_: self.atualizar_lista_validades())
        btn_pdf = Button(text="PDF", background_color=COR_VERDE, background_normal="")
        btn_pdf.bind(on_release=self.exportar_pdf_validades)
        linha.add_widget(btn_atual)
        linha.add_widget(btn_pdf)
        root.add_widget(linha)

        aba.add_widget(root)
        Clock.schedule_once(lambda *_: self.atualizar_lista_validades(), 0.1)
        return aba

    def salvar_validade(self, *_):
        nome = (self.in_val_nome.text or "").strip()
        if not nome:
            return self.aviso("Atenção", "Informe o nome do produto.")
        val_txt = (self.in_val_validade.text or "").strip()
        if not val_txt:
            return self.aviso("Atenção", "Informe a validade.")
        try:
            validade = datetime.strptime(val_txt, "%d/%m/%Y").date()
        except ValueError:
            return self.aviso("Atenção", "Validade inválida. Use dd/mm/aaaa.")
        registro = {
            "id": datetime.now().strftime("%Y%m%d%H%M%S%f"),
            "nome": nome,
            "lote": (self.in_val_lote.text or "").strip(),
            "validade": validade.isoformat(),
            "qtd": (self.in_val_qtd.text or "").strip(),
        }
        self.dados.setdefault("validades", []).append(registro)
        self.salvar()
        for w in (self.in_val_nome, self.in_val_lote, self.in_val_validade, self.in_val_qtd):
            w.text = ""
        self.atualizar_lista_validades()
        self.aviso("Salvo", f"{nome} registrado.")

    def atualizar_lista_validades(self):
        self.lista_validades.clear_widgets()
        itens = self.dados.get("validades", [])
        if not itens:
            self.lista_validades.add_widget(Label(
                text="Nenhuma validade cadastrada.",
                color=COR_CINZA, size_hint_y=None, height=dp(50)
            ))
            return
        hoje = datetime.now().date()
        for p in sorted(itens, key=lambda x: x.get("validade", "")):
            try:
                d = datetime.fromisoformat(p["validade"]).date()
                dias = (d - hoje).days
            except Exception:
                dias = 999
            if dias < 0:
                status, cor = f"Vencido há {-dias}d", COR_VERMELHO
            elif dias == 0:
                status, cor = "Vence hoje", COR_VERMELHO
            elif dias <= 30:
                status, cor = f"Vence em {dias}d", COR_AMARELO
            else:
                status, cor = "Em dia", COR_VERDE
            texto = f"{p.get('nome','')}  |  {status}\nValidade: {d.strftime('%d/%m/%Y') if 'd' in locals() else '-'}"
            if p.get("lote"):
                texto += f"  |  Lote: {p['lote']}"
            if p.get("qtd"):
                texto += f"  |  Qtd: {p['qtd']}"
            card = self._card_texto(texto, cor)
            card.height = dp(70)
            linha = BoxLayout(size_hint_y=None, height=dp(36), spacing=dp(4))
            btn_del = Button(text="Excluir", size_hint_x=None, width=dp(80),
                             background_color=COR_VERMELHO, background_normal="")
            btn_del.bind(on_release=lambda _, pid=p["id"]: self.excluir_validade(pid))
            linha.add_widget(Label())
            linha.add_widget(btn_del)
            box = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(110))
            box.add_widget(card)
            box.add_widget(linha)
            self.lista_validades.add_widget(box)

    def excluir_validade(self, pid):
        self.dados["validades"] = [x for x in self.dados.get("validades", []) if x.get("id") != pid]
        self.salvar()
        self.atualizar_lista_validades()

    def exportar_pdf_validades(self, *_):
        pasta = escolher_pasta_pdf()
        nome = "validades_%s.pdf" % datetime.now().strftime("%Y-%m-%d_%H-%M")
        caminho = os.path.join(pasta, nome)
        try:
            doc = RelatorioPDF()
            agora = datetime.now().strftime("%d/%m/%Y %H:%M")
            doc.definir_data_header(agora)
            doc.titulo("Validades de Produtos")
            doc.paragrafo("Relatorio gerado em %s" % agora)
            doc.espaco(8)
            itens = self.dados.get("validades", [])
            if not itens:
                doc.paragrafo("Nenhuma validade cadastrada.")
            else:
                hoje = datetime.now().date()
                for p in sorted(itens, key=lambda x: x.get("validade", "")):
                    try:
                        d = datetime.fromisoformat(p["validade"]).date()
                        dias = (d - hoje).days
                        sit = "VENCIDO" if dias < 0 else ("HOJE" if dias == 0 else ("PROXIMO" if dias <= 30 else "OK"))
                    except Exception:
                        sit = "?"
                    doc.paragrafo("%s | %s | Validade: %s | %s | Lote: %s | Qtd: %s" % (
                        p.get("nome", ""), sit, p.get("validade", "")[:10], 
                        p.get("lote", "-"), p.get("qtd", "-")
                    ))
            doc.assinar()
            doc.gravar(caminho)
            self.aviso("PDF salvo", caminho)
        except Exception as e:
            self.aviso("Erro", str(e))

    # ---------- Caixa ----------
    def criar_aba_caixa(self):
        aba = TabbedPanelItem(text="Caixa")
        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        root.add_widget(self._titulo("Fechamento de Caixa"))

        # Área com scroll para os formulários
        sv_form = ScrollView()
        col = GridLayout(cols=1, spacing=dp(6), size_hint_y=None, padding=dp(4))
        col.bind(minimum_height=col.setter("height"))

        col.add_widget(self._subtitulo("Abrir caixa", COR_CINZA))
        self.in_cx_nome = TextInput(hint_text="Nome do caixa", multiline=False, size_hint_y=None, height=dp(42))
        self.in_cx_oper = TextInput(hint_text="Operador", multiline=False, size_hint_y=None, height=dp(42))
        self.in_cx_ini = TextInput(hint_text="Valor inicial", multiline=False, size_hint_y=None, height=dp(42))
        self.in_cx_empresa = TextInput(hint_text="Empresa / Razão social (fiscal)", multiline=False, size_hint_y=None, height=dp(42))
        self.in_cx_cnpj = TextInput(hint_text="CNPJ (opcional)", multiline=False, size_hint_y=None, height=dp(42))
        for w in (self.in_cx_nome, self.in_cx_oper, self.in_cx_ini, self.in_cx_empresa, self.in_cx_cnpj):
            col.add_widget(w)
        btn_abrir = Button(text="Abrir caixa", size_hint_y=None, height=dp(42),
                           background_color=COR_VERDE, background_normal="")
        btn_abrir.bind(on_release=self.abrir_caixa)
        col.add_widget(btn_abrir)

        col.add_widget(self._subtitulo("Movimentar caixa aberto", COR_CINZA))
        from kivy.uix.spinner import Spinner
        self.spin_caixa = Spinner(
            text="Nenhum caixa aberto", values=[], size_hint_y=None, height=dp(42),
            background_normal="", background_color=COR_CARD, color=COR_TEXTO
        )
        col.add_widget(self.spin_caixa)
        self.in_cx_valor = TextInput(hint_text="Valor", multiline=False, size_hint_y=None, height=dp(42))
        self.in_cx_desc = TextInput(hint_text="Descrição (opcional)", multiline=False, size_hint_y=None, height=dp(42))
        col.add_widget(self.in_cx_valor)
        col.add_widget(self.in_cx_desc)
        linha_mov = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        btn_ent = Button(text="Entrada", background_color=COR_VERDE, background_normal="")
        btn_sai = Button(text="Saída", background_color=COR_VERMELHO, background_normal="")
        btn_ent.bind(on_release=lambda *_: self.mover_caixa("entrada"))
        btn_sai.bind(on_release=lambda *_: self.mover_caixa("saida"))
        linha_mov.add_widget(btn_ent)
        linha_mov.add_widget(btn_sai)
        col.add_widget(linha_mov)

        col.add_widget(self._subtitulo("Fechar caixa", COR_CINZA))
        self.in_cx_contado = TextInput(hint_text="Valor contado no fechamento", multiline=False, size_hint_y=None, height=dp(42))
        self.in_cx_obs_fiscal = TextInput(hint_text="Observação fiscal (opcional)", multiline=False, size_hint_y=None, height=dp(42))
        col.add_widget(self.in_cx_contado)
        col.add_widget(self.in_cx_obs_fiscal)
        btn_fechar = Button(text="Fechar caixa", size_hint_y=None, height=dp(42),
                            background_color=COR_AMARELO, background_normal="", color=(0,0,0,1))
        btn_fechar.bind(on_release=self.fechar_caixa)
        col.add_widget(btn_fechar)

        sv_form.add_widget(col)
        root.add_widget(sv_form)

        # Botões de histórico / PDF / fluxo
        linha_h = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(4))
        btn_hist = Button(text="Histórico", background_color=COR_AZUL, background_normal="")
        btn_hist.bind(on_release=self.mostrar_historico_caixa)
        btn_fluxo = Button(text="Fluxo", background_color=COR_AZUL, background_normal="")
        btn_fluxo.bind(on_release=self.mostrar_fluxo_caixa)
        btn_pdf = Button(text="PDF", background_color=COR_VERDE, background_normal="")
        btn_pdf.bind(on_release=self.exportar_pdf_caixas)
        linha_h.add_widget(btn_hist)
        linha_h.add_widget(btn_fluxo)
        linha_h.add_widget(btn_pdf)
        root.add_widget(linha_h)

        aba.add_widget(root)
        Clock.schedule_once(lambda *_: self.atualizar_spin_caixa(), 0.2)
        return aba

    def atualizar_spin_caixa(self):
        abertos = [c["nome"] for c in self.dados.get("caixas", []) if not c.get("fechamento")]
        self.spin_caixa.values = abertos or ["Nenhum caixa aberto"]
        if self.spin_caixa.text not in abertos:
            self.spin_caixa.text = abertos[0] if abertos else "Nenhum caixa aberto"

    def abrir_caixa(self, *_):
        nome = (self.in_cx_nome.text or "").strip()
        if not nome:
            return self.aviso("Atenção", "Informe o nome do caixa.")
        if any(c["nome"].lower() == nome.lower() and not c.get("fechamento") for c in self.dados.get("caixas", [])):
            return self.aviso("Atenção", "Esse caixa já está aberto.")
        ini = parse_valor(self.in_cx_ini.text) or 0.0
        self.dados.setdefault("caixas", []).append({
            "nome": nome,
            "operador": (self.in_cx_oper.text or "").strip(),
            "empresa": (self.in_cx_empresa.text or "").strip(),
            "cnpj": (self.in_cx_cnpj.text or "").strip(),
            "abertura": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "valor_ab": round(float(ini), 2),
            "movimentos": [],
            "fechamento": None,
            "valor_fe": None,
            "obs_fiscal": "",
        })
        self.salvar()
        for w in (self.in_cx_nome, self.in_cx_oper, self.in_cx_ini, self.in_cx_empresa, self.in_cx_cnpj):
            w.text = ""
        self.atualizar_spin_caixa()
        self.aviso("Aberto", f"Caixa '{nome}' aberto.")

    def _caixa_aberto(self):
        nome = self.spin_caixa.text
        if nome == "Nenhum caixa aberto":
            return None
        for c in self.dados.get("caixas", []):
            if c.get("nome") == nome and not c.get("fechamento"):
                return c
        return None

    def mover_caixa(self, tipo):
        c = self._caixa_aberto()
        if not c:
            return self.aviso("Atenção", "Selecione um caixa aberto.")
        v = parse_valor(self.in_cx_valor.text)
        if v is None or v <= 0:
            return self.aviso("Atenção", "Informe um valor válido.")
        # Validação de saldo do caixa
        if tipo == "saida":
            movimentos = c.get("movimentos") or []
            ent = sum(m.get("valor", 0) for m in movimentos if m.get("tipo") == "entrada")
            sai = sum(m.get("valor", 0) for m in movimentos if m.get("tipo") == "saida")
            valor_ab = float(c.get("valor_ab") or 0)
            esperado = valor_ab + ent - sai
            if float(v) > esperado + 0.005:
                return self.aviso("Atenção", f"Saldo insuficiente no caixa.\nEsperado: {brl(esperado)}")
        if "movimentos" not in c:
            c["movimentos"] = []
        c["movimentos"].append({
            "tipo": tipo,
            "valor": round(float(v), 2),
            "desc": (self.in_cx_desc.text or "").strip(),
            "hora": datetime.now().strftime("%d/%m/%Y %H:%M"),
        })
        self.salvar()
        self.in_cx_valor.text = ""
        self.in_cx_desc.text = ""
        self.aviso("Registrado", "Movimentação salva.")

    def fechar_caixa(self, *_):
        c = self._caixa_aberto()
        if not c:
            return self.aviso("Atenção", "Selecione um caixa aberto.")
        contado = parse_valor(self.in_cx_contado.text)
        if contado is None:
            return self.aviso("Atenção", "Informe o valor contado.")
        movimentos = c.get("movimentos") or []
        ent = sum(m.get("valor", 0) for m in movimentos if m.get("tipo") == "entrada")
        sai = sum(m.get("valor", 0) for m in movimentos if m.get("tipo") == "saida")
        valor_ab = float(c.get("valor_ab") or 0)
        esperado = valor_ab + ent - sai
        c["fechamento"] = datetime.now().strftime("%d/%m/%Y %H:%M")
        c["valor_fe"] = round(float(contado), 2)
        c["obs_fiscal"] = (self.in_cx_obs_fiscal.text or "").strip()
        self.salvar()
        self.in_cx_contado.text = ""
        self.in_cx_obs_fiscal.text = ""
        self.atualizar_spin_caixa()
        dif = float(contado) - esperado
        self.aviso("Fechado", f"Diferença: {brl(dif)}")

    def mostrar_historico_caixa(self, *_):
        box = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(6))
        sv = ScrollView()
        lista = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        lista.bind(minimum_height=lista.setter("height"))
        caixas = list(reversed(self.dados.get("caixas", [])))
        if not caixas:
            lista.add_widget(Label(text="Nenhum caixa registrado.", color=COR_CINZA, size_hint_y=None, height=dp(40)))
        for idx, c in enumerate(caixas):
            ent = sum(m["valor"] for m in c.get("movimentos", []) if m["tipo"] == "entrada")
            sai = sum(m["valor"] for m in c.get("movimentos", []) if m["tipo"] == "saida")
            esp = c.get("valor_ab", 0) + ent - sai
            sit = "fechado" if c.get("fechamento") else "aberto"
            txt = f"{c.get('nome')} ({sit})\nAbertura: {c.get('abertura')}  Esperado: {brl(esp)}"
            if c.get("fechamento"):
                txt += f"\nContado: {brl(c.get('valor_fe', 0))}"
            card = self._card_texto(txt, COR_AZUL)
            card.height = dp(68)
            real_idx = len(self.dados["caixas"]) - 1 - idx
            btn = Button(text="Excluir este registro", size_hint_y=None, height=dp(36),
                         background_color=COR_VERMELHO, background_normal="")
            btn.bind(on_release=lambda _, i=real_idx, p=None: self._excluir_caixa_e_fechar(i, p))
            wrap = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(112))
            wrap.add_widget(card)
            wrap.add_widget(btn)
            lista.add_widget(wrap)
        sv.add_widget(lista)
        box.add_widget(sv)
        btn_limpar = Button(text="Limpar todo o histórico de caixas", size_hint_y=None, height=dp(42),
                            background_color=COR_VERMELHO, background_normal="")
        btn_limpar.bind(on_release=lambda *_: self.limpar_historico_caixas())
        box.add_widget(btn_limpar)
        pop = Popup(title="Histórico de Caixas", content=box, size_hint=(0.92, 0.88))
        self._pop_hist_caixa = pop
        pop.open()

    def _excluir_caixa_e_fechar(self, idx, pop_ref=None):
        if 0 <= idx < len(self.dados.get("caixas", [])):
            self.dados["caixas"].pop(idx)
            self.salvar()
            if hasattr(self, "_pop_hist_caixa"):
                self._pop_hist_caixa.dismiss()
            self.aviso("Excluído", "Registro removido.")
            self.atualizar_spin_caixa()

    def limpar_historico_caixas(self):
        self.dados["caixas"] = []
        self.salvar()
        if hasattr(self, "_pop_hist_caixa"):
            self._pop_hist_caixa.dismiss()
        self.aviso("Limpo", "Histórico de caixas apagado.")
        self.atualizar_spin_caixa()

    def mostrar_fluxo_caixa(self, *_):
        """Resumo simples de fluxo (entradas vs saídas de todos os caixas)."""
        total_ent = 0.0
        total_sai = 0.0
        for c in self.dados.get("caixas", []):
            for m in c.get("movimentos", []):
                if m["tipo"] == "entrada":
                    total_ent += m["valor"]
                else:
                    total_sai += m["valor"]
        saldo = total_ent - total_sai
        msg = (
            f"Fluxo de Caixa (todos os registros)\n\n"
            f"Total de entradas: {brl(total_ent)}\n"
            f"Total de saídas: {brl(total_sai)}\n"
            f"Saldo líquido: {brl(saldo)}"
        )
        self.aviso("Fluxo de Caixa", msg)

    def exportar_pdf_caixas(self, *_):
        pasta = escolher_pasta_pdf()
        nome = "caixa_fiscal_%s.pdf" % datetime.now().strftime("%Y-%m-%d_%H-%M")
        caminho = os.path.join(pasta, nome)
        try:
            doc = RelatorioPDF()
            agora = datetime.now().strftime("%d/%m/%Y %H:%M")
            doc.definir_data_header(agora)
            doc.titulo("CONTROLE FISCAL DE CAIXA")
            doc.paragrafo("Documento de controle interno gerado em %s" % agora)
            doc.paragrafo("Este relatorio serve para acompanhamento e conferencia de caixa.")
            doc.espaco(6)

            caixas = list(reversed(self.dados.get("caixas", [])))
            if not caixas:
                doc.paragrafo("Nenhum caixa registrado.")
                doc.assinar()
                doc.gravar(caminho)
                self.aviso("PDF salvo", caminho)
                return

            total_geral_ent = 0.0
            total_geral_sai = 0.0
            seq = 1
            for c in caixas:
                ent = sum(m["valor"] for m in c.get("movimentos", []) if m["tipo"] == "entrada")
                sai = sum(m["valor"] for m in c.get("movimentos", []) if m["tipo"] == "saida")
                total_geral_ent += ent
                total_geral_sai += sai
                esp = c.get("valor_ab", 0) + ent - sai
                dif = (c.get("valor_fe") or 0) - esp if c.get("fechamento") else 0

                doc.subtitulo("Documento %03d — %s" % (seq, c.get("nome", "Caixa")))
                seq += 1
                if c.get("empresa"):
                    doc.paragrafo("Empresa: %s" % c.get("empresa"))
                if c.get("cnpj"):
                    doc.paragrafo("CNPJ: %s" % c.get("cnpj"))
                doc.paragrafo("Operador: %s" % (c.get("operador") or "-"))
                doc.paragrafo("Abertura: %s   Valor inicial: %s" % (c.get("abertura", ""), brl(c.get("valor_ab", 0))))
                doc.espaco(3)

                # Movimentos detalhados
                movs = c.get("movimentos", [])
                if movs:
                    doc.paragrafo("Movimentacoes:", tamanho=11)
                    for m in movs:
                        sinal = "+" if m["tipo"] == "entrada" else "-"
                        desc = ("  " + m.get("desc", "")) if m.get("desc") else ""
                        doc.paragrafo(
                            "  %s  %s%s  %s%s" % (m.get("hora", ""), sinal, brl(m["valor"]), m["tipo"].upper(), desc),
                            tamanho=10
                        )
                else:
                    doc.paragrafo("Sem movimentacoes registradas.", tamanho=10)
                doc.espaco(3)

                doc.paragrafo("Entradas: %s" % brl(ent))
                doc.paragrafo("Saidas: %s" % brl(sai))
                doc.paragrafo("Esperado em caixa: %s" % brl(esp))
                if c.get("fechamento"):
                    doc.paragrafo("Fechamento: %s" % c["fechamento"])
                    doc.paragrafo("Valor contado: %s" % brl(c.get("valor_fe", 0)))
                    doc.paragrafo("Diferenca: %s" % brl(dif))
                    if c.get("obs_fiscal"):
                        doc.paragrafo("Obs. fiscal: %s" % c["obs_fiscal"])
                else:
                    doc.paragrafo("Status: ABERTO")
                doc.espaco(6)
                doc.paragrafo("________________________________________")
                doc.paragrafo("Responsavel pelo caixa", tamanho=9)
                doc.espaco(8)

            # Resumo geral fiscal
            doc.subtitulo("RESUMO FISCAL GERAL")
            doc.paragrafo("Total de entradas (todos os caixas): %s" % brl(total_geral_ent))
            doc.paragrafo("Total de saidas (todos os caixas): %s" % brl(total_geral_sai))
            doc.paragrafo("Saldo liquido do periodo: %s" % brl(total_geral_ent - total_geral_sai))
            doc.espaco(10)
            doc.paragrafo("Documento gerado pelo sistema Contabilidade de Estoque.")
            doc.paragrafo("Uso interno para controle e conferencia fiscal.")

            doc.assinar()
            doc.gravar(caminho)
            self.aviso("PDF salvo", caminho)
        except Exception as e:
            self.aviso("Erro", str(e))

    # ---------- Fornecedores ----------
    def criar_aba_fornecedores(self):
        aba = TabbedPanelItem(text="Fornecedores")
        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        root.add_widget(self._titulo("Controle de Fornecedores"))

        sv_form = ScrollView(size_hint_y=0.45)
        col = GridLayout(cols=1, spacing=dp(6), size_hint_y=None, padding=dp(4))
        col.bind(minimum_height=col.setter("height"))
        self.in_forn_nome = TextInput(hint_text="Nome do fornecedor", multiline=False, size_hint_y=None, height=dp(42))
        self.in_forn_contato = TextInput(hint_text="Contato / telefone", multiline=False, size_hint_y=None, height=dp(42))
        self.in_forn_obs = TextInput(hint_text="Observações", multiline=False, size_hint_y=None, height=dp(42))
        for w in (self.in_forn_nome, self.in_forn_contato, self.in_forn_obs):
            col.add_widget(w)
        btn_add = Button(text="+ Adicionar fornecedor", size_hint_y=None, height=dp(42),
                         background_color=COR_VERDE, background_normal="")
        btn_add.bind(on_release=self.adicionar_fornecedor)
        col.add_widget(btn_add)
        sv_form.add_widget(col)
        root.add_widget(sv_form)

        sv_lista = ScrollView()
        self.lista_forn = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        self.lista_forn.bind(minimum_height=self.lista_forn.setter("height"))
        sv_lista.add_widget(self.lista_forn)
        root.add_widget(sv_lista)

        linha = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(4))
        btn_atual = Button(text="Atualizar", background_color=COR_AZUL, background_normal="")
        btn_atual.bind(on_release=lambda *_: self.atualizar_lista_fornecedores())
        btn_pdf = Button(text="PDF", background_color=COR_VERDE, background_normal="")
        btn_pdf.bind(on_release=self.exportar_pdf_fornecedores)
        btn_limpar = Button(text="Limpar lista", background_color=COR_VERMELHO, background_normal="")
        btn_limpar.bind(on_release=self.limpar_fornecedores)
        linha.add_widget(btn_atual)
        linha.add_widget(btn_pdf)
        linha.add_widget(btn_limpar)
        root.add_widget(linha)

        aba.add_widget(root)
        Clock.schedule_once(lambda *_: self.atualizar_lista_fornecedores(), 0.15)
        return aba

    def adicionar_fornecedor(self, *_):
        nome = (self.in_forn_nome.text or "").strip()
        if not nome:
            return self.aviso("Atenção", "Informe o nome do fornecedor.")
        self.dados.setdefault("fornecedores", []).append({
            "nome": nome,
            "contato": (self.in_forn_contato.text or "").strip(),
            "obs": (self.in_forn_obs.text or "").strip(),
            "data": datetime.now().strftime("%d/%m/%Y"),
        })
        self.salvar()
        for w in (self.in_forn_nome, self.in_forn_contato, self.in_forn_obs):
            w.text = ""
        self.atualizar_lista_fornecedores()
        self.aviso("Adicionado", f"{nome} cadastrado.")

    def atualizar_lista_fornecedores(self):
        self.lista_forn.clear_widgets()
        fornecs = self.dados.get("fornecedores", [])
        if not fornecs:
            self.lista_forn.add_widget(Label(text="Nenhum fornecedor cadastrado.", color=COR_CINZA,
                                             size_hint_y=None, height=dp(50)))
            return
        for i, f in enumerate(fornecs):
            txt = f"{f.get('nome','')}\nContato: {f.get('contato') or '-'}  |  {f.get('data','')}"
            if f.get("obs"):
                txt += f"\nObs: {f['obs']}"
            card = self._card_texto(txt, COR_AZUL)
            card.height = dp(64)
            btn = Button(text="Excluir", size_hint_y=None, height=dp(34),
                         background_color=COR_VERMELHO, background_normal="")
            btn.bind(on_release=lambda _, idx=i: self.excluir_fornecedor(idx))
            wrap = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(104))
            wrap.add_widget(card)
            wrap.add_widget(btn)
            self.lista_forn.add_widget(wrap)

    def excluir_fornecedor(self, idx):
        if 0 <= idx < len(self.dados.get("fornecedores", [])):
            self.dados["fornecedores"].pop(idx)
            self.salvar()
            self.atualizar_lista_fornecedores()

    def limpar_fornecedores(self, *_):
        self.dados["fornecedores"] = []
        self.salvar()
        self.atualizar_lista_fornecedores()
        self.aviso("Limpo", "Lista de fornecedores apagada.")

    def exportar_pdf_fornecedores(self, *_):
        pasta = escolher_pasta_pdf()
        nome = "fornecedores_%s.pdf" % datetime.now().strftime("%Y-%m-%d_%H-%M")
        caminho = os.path.join(pasta, nome)
        try:
            doc = RelatorioPDF()
            agora = datetime.now().strftime("%d/%m/%Y %H:%M")
            doc.definir_data_header(agora)
            doc.titulo("Controle de Fornecedores")
            doc.paragrafo("Relatorio gerado em %s" % agora)
            doc.espaco(8)
            for f in self.dados.get("fornecedores", []):
                doc.paragrafo("%s | Contato: %s | %s" % (
                    f.get("nome", ""), f.get("contato") or "-", f.get("data", "")
                ))
                if f.get("obs"):
                    doc.paragrafo("   Obs: %s" % f["obs"])
                doc.espaco(3)
            if not self.dados.get("fornecedores"):
                doc.paragrafo("Nenhum fornecedor cadastrado.")
            doc.assinar()
            doc.gravar(caminho)
            self.aviso("PDF salvo", caminho)
        except Exception as e:
            self.aviso("Erro", str(e))

    # ---------- NFC-e ----------
    def criar_aba_nfce(self):
        aba = TabbedPanelItem(text="NFC-e")
        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        root.add_widget(self._titulo("Emissão de NFC-e"))
        root.add_widget(self._subtitulo("Controle interno + PDF fiscal e exportação de dados", COR_CINZA))

        # Formulário de nova emissão
        sv_form = ScrollView(size_hint_y=0.38)
        col = GridLayout(cols=1, spacing=dp(6), size_hint_y=None, padding=dp(4))
        col.bind(minimum_height=col.setter("height"))
        self.in_nfce_cliente = TextInput(hint_text="Cliente (nome ou CPF - opcional)", multiline=False, size_hint_y=None, height=dp(42))
        self.in_nfce_obs = TextInput(hint_text="Observação da venda", multiline=False, size_hint_y=None, height=dp(42))
        col.add_widget(self.in_nfce_cliente)
        col.add_widget(self.in_nfce_obs)
        btn_nova = Button(text="+ Nova NFC-e (selecionar produtos)", size_hint_y=None, height=dp(42),
                          background_color=COR_AZUL, background_normal="")
        btn_nova.bind(on_release=self.popup_nova_nfce)
        col.add_widget(btn_nova)
        sv_form.add_widget(col)
        root.add_widget(sv_form)

        # Lista de NFC-e emitidas
        sv = ScrollView()
        self.lista_nfce = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        self.lista_nfce.bind(minimum_height=self.lista_nfce.setter("height"))
        sv.add_widget(self.lista_nfce)
        root.add_widget(sv)

        linha = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(4))
        btn_atual = Button(text="Atualizar", background_color=COR_AZUL, background_normal="")
        btn_atual.bind(on_release=lambda *_: self.atualizar_lista_nfce())
        btn_pdf = Button(text="PDF", background_color=COR_VERDE, background_normal="")
        btn_pdf.bind(on_release=self.exportar_pdf_nfce)
        btn_exp = Button(text="Exportar JSON", background_color=COR_AMARELO, background_normal="", color=(0,0,0,1))
        btn_exp.bind(on_release=self.exportar_json_nfce)
        linha.add_widget(btn_atual)
        linha.add_widget(btn_pdf)
        linha.add_widget(btn_exp)
        root.add_widget(linha)

        aba.add_widget(root)
        Clock.schedule_once(lambda *_: self.atualizar_lista_nfce(), 0.15)
        return aba

    def popup_nova_nfce(self, *_):
        """Seleciona produtos do estoque para a NFC-e."""
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(Label(text="Selecione a categoria:", color=COR_TEXTO, size_hint_y=None, height=dp(24)))
        from kivy.uix.spinner import Spinner
        cats = self.dados.get("ordem", [])
        spin_cat = Spinner(text=cats[0] if cats else "Nenhuma", values=cats or ["Nenhuma"],
                           size_hint_y=None, height=dp(42), background_normal="",
                           background_color=COR_CARD, color=COR_TEXTO)
        box.add_widget(spin_cat)

        lista_prods = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        lista_prods.bind(minimum_height=lista_prods.setter("height"))
        sv = ScrollView()
        sv.add_widget(lista_prods)
        box.add_widget(sv)

        selecionados = []  # list of dicts {cat, idx, qtd}

        def carregar_prods(*_):
            lista_prods.clear_widgets()
            cat = spin_cat.text
            if cat not in self.dados.get("categorias", {}):
                return
            for idx, item in enumerate(self.dados["categorias"][cat].get("itens", [])):
                if float(item.get("qtd", 0) or 0) <= 0:
                    continue
                preco = float(item.get("preco", 0) or 0)
                txt = f"{item.get('desc','')}  |  Estoque: {qtd_fmt(item.get('qtd',0))}  |  {brl(preco)}"
                btn = Button(text=txt, size_hint_y=None, height=dp(40),
                             background_color=COR_CARD, background_normal="", color=COR_TEXTO)
                btn.bind(on_release=lambda _, c=cat, i=idx: adicionar_item(c, i))
                lista_prods.add_widget(btn)

        def adicionar_item(cat, idx):
            item = self.dados["categorias"][cat]["itens"][idx]
            # Pergunta quantidade
            def ok_qtd(vals, pop):
                q = parse_valor(vals[0])
                if q is None or q <= 0:
                    self.aviso("Atenção", "Quantidade inválida.")
                    return
                if q > float(item.get("qtd", 0) or 0):
                    self.aviso("Atenção", "Quantidade maior que o estoque.")
                    return
                selecionados.append({
                    "categoria": cat,
                    "produto": item.get("desc", ""),
                    "qtd": round(float(q), 3),
                    "preco": float(item.get("preco", 0) or 0),
                    "custo": float(item.get("custo", 0) or 0),
                    "idx": idx,
                })
                pop.dismiss()
                self.aviso("Adicionado", f"{item.get('desc')} x {qtd_fmt(q)}")
            self._popup_form("Quantidade", [("Qtd a vender", "Ex.: 1 ou 2,5", "1")], ok_qtd, texto_ok="Adicionar")

        spin_cat.bind(text=carregar_prods)
        carregar_prods()

        btn_finalizar = Button(text="Finalizar e emitir NFC-e", size_hint_y=None, height=dp(46),
                               background_color=COR_VERDE, background_normal="")
        def finalizar(*_):
            if not selecionados:
                return self.aviso("Atenção", "Adicione pelo menos um produto.")
            self.emitir_nfce(selecionados)
            pop.dismiss()
        btn_finalizar.bind(on_release=finalizar)
        box.add_widget(btn_finalizar)

        pop = Popup(title="Nova NFC-e", content=box, size_hint=(0.94, 0.9))
        pop.open()

    def emitir_nfce(self, itens):
        if not itens:
            return
        numero = int(self.dados.get("nfce_sequencial", 1))
        total = sum(i["qtd"] * i["preco"] for i in itens)
        # Baixa no estoque
        for it in itens:
            cat = it["categoria"]
            idx = it["idx"]
            lista = self.dados["categorias"][cat]["itens"]
            if 0 <= idx < len(lista):
                prod = lista[idx]
                qtd_ant = float(prod.get("qtd", 0) or 0)
                nova = max(0.0, qtd_ant - it["qtd"])
                prod["qtd"] = round(nova, 3)
                self.registrar_movimentacao(
                    cat, it["produto"], "saida", it["qtd"], qtd_ant, nova,
                    custo=it["custo"], obs=f"NFC-e {numero:06d}"
                )
        registro = {
            "numero": numero,
            "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
            "cliente": (self.in_nfce_cliente.text or "").strip(),
            "obs": (self.in_nfce_obs.text or "").strip(),
            "itens": itens,
            "total": round(total, 2),
            "status": "EMITIDA",
        }
        self.dados.setdefault("nfce", []).insert(0, registro)
        self.dados["nfce_sequencial"] = numero + 1
        self.salvar()
        if hasattr(self, "in_nfce_cliente"):
            self.in_nfce_cliente.text = ""
            self.in_nfce_obs.text = ""
        self.atualizar_lista_nfce()
        self.aviso("NFC-e emitida", f"Número {numero:06d}  |  Total {brl(total)}")

    def atualizar_lista_nfce(self):
        self.lista_nfce.clear_widgets()
        docs = self.dados.get("nfce", [])
        if not docs:
            self.lista_nfce.add_widget(Label(text="Nenhuma NFC-e emitida.", color=COR_CINZA,
                                             size_hint_y=None, height=dp(50)))
            return
        for doc in docs[:40]:
            txt = f"NFC-e {doc.get('numero',0):06d}  |  {doc.get('data','')}\nTotal: {brl(doc.get('total',0))}  |  {doc.get('cliente') or 'Consumidor'}"
            card = self._card_texto(txt, COR_VERDE)
            card.height = dp(58)
            btn = Button(text="PDF deste", size_hint_y=None, height=dp(34),
                         background_color=COR_AZUL, background_normal="")
            btn.bind(on_release=lambda _, d=doc: self.exportar_pdf_nfce_unica(d))
            wrap = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(98))
            wrap.add_widget(card)
            wrap.add_widget(btn)
            self.lista_nfce.add_widget(wrap)

    def exportar_pdf_nfce(self, *_):
        """PDF de todas as NFC-e ou da última."""
        docs = self.dados.get("nfce", [])
        if not docs:
            return self.aviso("Atenção", "Nenhuma NFC-e para gerar PDF.")
        self.exportar_pdf_nfce_unica(docs[0])

    def exportar_pdf_nfce_unica(self, doc):
        pasta = escolher_pasta_pdf()
        nome = "nfce_%06d_%s.pdf" % (doc.get("numero", 0), datetime.now().strftime("%Y-%m-%d_%H-%M"))
        caminho = os.path.join(pasta, nome)
        try:
            pdf = RelatorioPDF()
            agora = datetime.now().strftime("%d/%m/%Y %H:%M")
            pdf.definir_data_header(agora)
            pdf.titulo("NFC-e — CONTROLE INTERNO")
            pdf.paragrafo("Documento de controle (nao substitui a NFC-e oficial da SEFAZ)")
            pdf.espaco(4)
            pdf.paragrafo("Numero: %06d" % doc.get("numero", 0))
            pdf.paragrafo("Data: %s" % doc.get("data", ""))
            pdf.paragrafo("Cliente: %s" % (doc.get("cliente") or "Consumidor nao identificado"))
            if doc.get("obs"):
                pdf.paragrafo("Obs: %s" % doc["obs"])
            pdf.espaco(6)
            pdf.subtitulo("Itens")
            for it in doc.get("itens", []):
                sub = it["qtd"] * it["preco"]
                pdf.paragrafo(
                    "%s  |  %s x %s  =  %s" % (
                        it.get("produto", ""), qtd_fmt(it.get("qtd", 0)),
                        brl(it.get("preco", 0)), brl(sub)
                    ),
                    tamanho=11
                )
            pdf.espaco(6)
            pdf.paragrafo("TOTAL: %s" % brl(doc.get("total", 0)), tamanho=14)
            pdf.espaco(10)
            pdf.paragrafo("________________________________________")
            pdf.paragrafo("Documento gerado para controle interno.", tamanho=9)
            pdf.paragrafo("Para validade fiscal oficial, utilize um emissor autorizado pela SEFAZ.", tamanho=9)
            pdf.assinar("Emitente da NFC-e")
            pdf.gravar(caminho)
            self.aviso("PDF salvo", caminho)
        except Exception as e:
            self.aviso("Erro", str(e))

    def exportar_json_nfce(self, *_):
        """Exporta os dados das NFC-e em JSON para uso em emissor externo."""
        pasta = escolher_pasta_pdf()
        nome = "nfce_dados_%s.json" % datetime.now().strftime("%Y-%m-%d_%H-%M")
        caminho = os.path.join(pasta, nome)
        try:
            dados_export = {
                "sistema": "Contabilidade de Estoque",
                "gerado_em": datetime.now().isoformat(),
                "nfce": self.dados.get("nfce", []),
            }
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump(dados_export, f, ensure_ascii=False, indent=2)
            self.aviso("JSON exportado", caminho)
        except Exception as e:
            self.aviso("Erro", str(e))

    def criar_aba_categoria(self, nome):
        aba = TabbedPanelItem(text=nome)
        cat = self.dados["categorias"][nome]
        valor_cat = self.valor_categoria(nome)

        root = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        root.add_widget(self._titulo(nome))
        root.add_widget(self._subtitulo(f"Valor da categoria: {brl(valor_cat)}", COR_AZUL))

        sv = ScrollView()
        lista = GridLayout(cols=1, spacing=dp(4), size_hint_y=None, padding=dp(2))
        lista.bind(minimum_height=lista.setter("height"))
        itens = cat.get("itens", [])
        if not itens:
            lista.add_widget(Label(
                text="Nenhum produto nesta categoria.\nToque em + Produto.",
                color=COR_CINZA,
                font_size=dp(14),
                size_hint_y=None,
                height=dp(60),
            ))
        else:
            for idx, item in enumerate(itens):
                lista.add_widget(self._linha_produto(nome, idx, item))
        sv.add_widget(lista)
        root.add_widget(sv)

        linha1 = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        b_add = Button(text="+ Produto", background_color=COR_VERDE, background_normal="")
        b_add.bind(on_release=lambda *_: self.popup_produto(nome))
        linha1.add_widget(b_add)
        root.add_widget(linha1)

        linha2 = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(6))
        b_nome = Button(text="Editar nome da aba", background_color=COR_AZUL, background_normal="")
        b_nome.bind(on_release=lambda *_: self.popup_renomear(nome))
        b_del = Button(text="Apagar aba", background_color=COR_VERMELHO, background_normal="")
        b_del.bind(on_release=lambda *_: self.confirmar_apagar_aba(nome))
        linha2.add_widget(b_nome)
        linha2.add_widget(b_del)
        root.add_widget(linha2)

        aba.add_widget(root)
        return aba

    def criar_aba_upload(self):
        """Aba para upload/visualização de PDFs gerados (dinâmica de upload)."""
        aba = TabbedPanelItem(text="Upload")
        root = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        root.add_widget(self._titulo("Upload / Importar PDF"))
        root.add_widget(self._subtitulo(
            "Selecione um PDF gerado por este app para visualizar\nou reprocessar informações extraídas.",
            COR_CINZA
        ))

        btn_sel = Button(
            text="Selecionar PDF",
            size_hint_y=None, height=dp(50),
            background_color=COR_AZUL, background_normal="",
        )
        btn_sel.bind(on_release=self.popup_selecionar_pdf_geral)
        root.add_widget(btn_sel)

        self.lbl_upload_status = Label(
            text="Nenhum PDF carregado.",
            color=COR_CINZA, font_size=dp(13),
            size_hint_y=None, height=dp(80),
            halign="center",
        )
        root.add_widget(self.lbl_upload_status)

        aba.add_widget(root)
        return aba

    def popup_selecionar_pdf_geral(self, *_):
        pasta = escolher_pasta_pdf()
        pdfs = listar_pdfs_pasta(pasta)
        if not pdfs:
            self.aviso("Nenhum PDF", f"Nenhum PDF encontrado em:\n{pasta}")
            return

        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(6))
        box.add_widget(Label(text="Selecione um PDF:", color=COR_TEXTO, size_hint_y=None, height=dp(28)))

        sv = ScrollView(size_hint_y=None, height=dp(220))
        grid = GridLayout(cols=1, spacing=dp(4), size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))

        def escolher(nome_arq):
            pop.dismiss()
            caminho = os.path.join(pasta, nome_arq)
            self.processar_pdf_geral(caminho)

        for nome in pdfs[:30]:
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
        pop = Popup(title="Upload PDF", content=box, size_hint=(0.92, None), height=dp(340))
        cancel.bind(on_release=pop.dismiss)
        box.add_widget(cancel)
        pop.open()

    def processar_pdf_geral(self, caminho):
        textos = extrair_textos_pdf(caminho)
        if not textos:
            self.aviso(
                "OCR / Extração",
                "Nenhum texto encontrado no PDF.\n\n"
                "• PDFs gerados por este app (texto embutido): a extração funciona.\n"
                "• PDFs escaneados (imagem): OCR completo precisa de biblioteca externa\n"
                "  (ex.: pytesseract no dispositivo).\n\n"
                "Use um PDF gerado pelo próprio app."
            )
            return
        resumo = "\n".join(textos[:15])  # primeiras linhas
        if len(textos) > 15:
            resumo += "\n... (mais conteúdo extraído)"
        if hasattr(self, "lbl_upload_status"):
            self.lbl_upload_status.text = f"PDF carregado: {os.path.basename(caminho)}\n\nTrecho:\n{resumo[:200]}"
        self.aviso("PDF Processado (OCR)", f"Extraídos {len(textos)} trechos de texto.\n\nPrimeiros:\n{resumo[:400]}")
        self.reconstruir_abas(selecionar="Upload")

    def criar_aba_mais(self):
        aba = TabbedPanelItem(text="+ Aba")
        root = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(10))
        root.add_widget(self._titulo("Nova categoria"))
        root.add_widget(Label(
            text="Crie uma nova categoria de produtos.\nDepois adicione os itens de estoque.",
            color=COR_CINZA,
            font_size=dp(14),
            halign="center",
        ))
        btn = Button(
            text="+ Acrescentar nova categoria",
            size_hint_y=None,
            height=dp(50),
            background_color=COR_AZUL,
            background_normal="",
        )
        btn.bind(on_release=lambda *_: self.popup_nova_aba())
        root.add_widget(btn)
        root.add_widget(Label(text=""))
        aba.add_widget(root)
        return aba

    # ---------- widgets auxiliares ----------
    def _titulo(self, texto):
        return Label(
            text=texto,
            color=COR_TEXTO,
            font_size=dp(20),
            bold=True,
            size_hint_y=None,
            height=dp(36),
        )

    def _subtitulo(self, texto, cor=None):
        return Label(
            text=texto,
            color=cor or COR_CINZA,
            font_size=dp(14),
            size_hint_y=None,
            height=dp(28),
        )

    def _card_valor(self, titulo, valor, cor):
        box = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(72),
            padding=dp(10),
        )
        with box.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            Color(*COR_CARD)
            box._bg = RoundedRectangle(pos=box.pos, size=box.size, radius=[dp(8)])
        box.bind(pos=lambda w, *_: setattr(w._bg, "pos", w.pos),
                 size=lambda w, *_: setattr(w._bg, "size", w.size))
        box.add_widget(Label(text=titulo, color=COR_CINZA, font_size=dp(13), size_hint_y=None, height=dp(20)))
        box.add_widget(Label(text=valor, color=cor, font_size=dp(22), bold=True))
        return box

    def _card_texto(self, texto, cor):
        lab = Label(
            text=texto,
            color=cor,
            font_size=dp(13),
            size_hint_y=None,
            height=dp(56),
            halign="left",
            valign="middle",
        )
        lab.bind(size=lambda w, *_: setattr(w, "text_size", (w.width - dp(16), None)))
        box = BoxLayout(size_hint_y=None, height=dp(60), padding=dp(8))
        with box.canvas.before:
            from kivy.graphics import Color, RoundedRectangle
            Color(*COR_CARD)
            box._bg = RoundedRectangle(pos=box.pos, size=box.size, radius=[dp(8)])
        box.bind(pos=lambda w, *_: setattr(w._bg, "pos", w.pos),
                 size=lambda w, *_: setattr(w._bg, "size", w.size))
        box.add_widget(lab)
        return box

    def _linha_produto(self, chave, idx, item):
        linha = BoxLayout(size_hint_y=None, height=dp(70), spacing=dp(3))
        desc = str(item.get("desc", ""))
        qtd = qtd_fmt(item.get("qtd", 0))
        valor = brl(self.valor_item(item))
        lucro = self.lucro_potencial_item(item)
        margem = self.margem_pct(item)
        lucro_txt = f"  |  Lucro: {brl(lucro)}" if lucro > 0 else ""
        margem_txt = f"  |  Margem: {margem:.0f}%" if margem > 0 else ""
        status, cor = self.status_item(item)
        minimo = qtd_fmt(item.get("minimo", 0))
        texto = f"{desc}\nQtd: {qtd}  |  Mín: {minimo}  |  {valor}{lucro_txt}{margem_txt}  |  {status}"
        lab = Label(text=texto, color=cor, font_size=dp(11), halign="left", valign="middle")
        lab.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, w.height)))

        ed = Button(text="Editar", size_hint_x=None, width=dp(55), background_color=COR_AZUL, background_normal="", font_size=dp(10))
        ed.bind(on_release=lambda *_: self.popup_produto(chave, idx=idx))
        mov = Button(text="Mov.", size_hint_x=None, width=dp(46), background_color=COR_AMARELO, background_normal="", color=(0, 0, 0, 1), font_size=dp(10))
        mov.bind(on_release=lambda *_: self.popup_movimentar(chave, idx))
        sim = Button(text="Sim.", size_hint_x=None, width=dp(46), background_color=get_color_from_hex("#9B59B6"), background_normal="", font_size=dp(10))
        sim.bind(on_release=lambda *_: self.popup_simular_preco(chave, idx))
        ap = Button(text="X", size_hint_x=None, width=dp(32), background_color=COR_VERMELHO, background_normal="")
        ap.bind(on_release=lambda *_: self.apagar_produto(chave, idx))

        linha.add_widget(lab)
        linha.add_widget(ed)
        linha.add_widget(mov)
        linha.add_widget(sim)
        linha.add_widget(ap)
        return linha

    # ---------- popups ----------
    def _popup_form(self, titulo, campos, ao_ok, texto_ok="Salvar"):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        inputs = []
        for rotulo, hint, inicial in campos:
            box.add_widget(Label(text=rotulo, color=COR_TEXTO, size_hint_y=None, height=dp(22), font_size=dp(14)))
            ti = TextInput(
                text=str(inicial) if inicial is not None else "",
                hint_text=hint,
                multiline=False,
                size_hint_y=None,
                height=dp(42),
                font_size=dp(16),
            )
            inputs.append(ti)
            box.add_widget(ti)
        btns = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        pop = Popup(title=titulo, content=box, size_hint=(0.92, None), height=dp(90 + 80 * len(campos)),
                    title_color=COR_TEXTO, separator_color=COR_AZUL)
        ok = Button(text=texto_ok, background_color=COR_VERDE, background_normal="")
        cancel = Button(text="Cancelar", background_color=COR_CINZA, background_normal="")
        ok.bind(on_release=lambda *_: (ao_ok([i.text for i in inputs], pop)))
        cancel.bind(on_release=pop.dismiss)
        btns.add_widget(cancel)
        btns.add_widget(ok)
        box.add_widget(btns)
        pop.open()
        return pop

    def popup_produto(self, chave, idx=None):
        lista = self.dados["categorias"][chave]["itens"]
        titulo = "Editar produto" if idx is not None else f"Novo produto em {chave}"
        desc0 = qtd0 = custo0 = preco0 = min0 = ""
        if idx is not None:
            it = lista[idx]
            desc0 = it.get("desc", "")
            qtd0 = str(it.get("qtd", "")).replace(".", ",")
            custo0 = str(it.get("custo", "")).replace(".", ",")
            preco0 = str(it.get("preco", "")).replace(".", ",")
            min0 = str(it.get("minimo", "")).replace(".", ",")

        def ok(vals, pop):
            desc = (vals[0] or "").strip()
            qtd = parse_valor(vals[1])
            custo = parse_valor(vals[2])
            preco = parse_valor(vals[3]) or 0.0
            minimo = parse_valor(vals[4]) or 0.0
            if not desc:
                self.aviso("Atenção", "Informe o nome do produto.")
                return
            if qtd is None or qtd < 0:
                self.aviso("Atenção", "Informe uma quantidade válida.")
                return
            if custo is None or custo < 0:
                self.aviso("Atenção", "Informe um custo unitário válido.")
                return
            registro = {
                "desc": desc,
                "qtd": round(float(qtd), 3),
                "custo": round(float(custo), 2),
                "preco": round(float(preco), 2),
                "minimo": round(float(minimo), 3),
            }
            if idx is None:
                lista.append(registro)
                self.registrar_movimentacao(
                    chave, desc, "criacao", float(qtd), 0.0, float(qtd), custo=float(custo), obs="Produto criado"
                )
            else:
                antigo = lista[idx]
                qtd_ant = float(antigo.get("qtd", 0) or 0)
                lista[idx] = registro
                if abs(qtd_ant - float(qtd)) > 0.001:
                    self.registrar_movimentacao(
                        chave, desc, "ajuste", float(qtd) - qtd_ant, qtd_ant, float(qtd), custo=float(custo), obs="Edição manual de quantidade"
                    )
            self.salvar()
            pop.dismiss()
            self.reconstruir_abas(selecionar=chave)

        self._popup_form(
            titulo,
            [
                ("", "Ex.: Arroz 5kg", desc0),
                ("Quantidade em estoque", "Ex.: 12 ou 5,5", qtd0),
                ("Custo unitário (R$)", "Ex.: 25,90", custo0),
                ("Preço de venda (R$) — opcional", "Ex.: 34,90", preco0),
                ("Estoque mínimo — opcional", "Ex.: 5", min0),
            ],
            ok,
        )

    def popup_movimentar(self, chave, idx):
        lista = self.dados["categorias"][chave]["itens"]
        item = lista[idx]
        desc = item.get("desc", "")
        qtd_atual = float(item.get("qtd", 0) or 0)

        def ok(vals, pop):
            delta = parse_valor(vals[0])
            if delta is None:
                self.aviso("Atenção", "Informe uma quantidade válida (positiva para entrada, negativa para saída).")
                return
            nova = qtd_atual + delta
            if nova < 0:
                self.aviso("Atenção", "Saldo insuficiente. A quantidade não pode ficar negativa.")
                return
            if abs(delta) < 0.001:
                self.aviso("Atenção", "Informe uma quantidade diferente de zero.")
                return
            item["qtd"] = round(nova, 3)
            tipo = "entrada" if delta > 0 else "saida"
            custo_item = float(item.get("custo", 0) or 0)
            self.registrar_movimentacao(
                chave, desc, tipo, abs(delta), qtd_atual, nova, custo=custo_item, obs=""
            )
            self.salvar()
            pop.dismiss()
            self.reconstruir_abas(selecionar=chave)

        self._popup_form(
            f"Movimentar — {desc}",
            [("Quantidade (+ entrada / - saída)", f"Atual: {qtd_fmt(qtd_atual)}  Ex.: 10 ou -3", "")],
            ok,
            texto_ok="Aplicar",
        )

    def popup_simular_preco(self, chave, idx):
        lista = self.dados["categorias"][chave]["itens"]
        item = lista[idx]
        desc = item.get("desc", "")
        custo = float(item.get("custo", 0) or 0)
        preco_atual = float(item.get("preco", 0) or 0)
        qtd = float(item.get("qtd", 0) or 0)

        def calcular(vals, pop):
            novo_preco = parse_valor(vals[0])
            if novo_preco is None or novo_preco < 0:
                self.aviso("Atenção", "Informe um preço válido.")
                return
            margem_nova = ((novo_preco - custo) / novo_preco * 100) if novo_preco > 0 else 0
            markup_novo = ((novo_preco - custo) / custo * 100) if custo > 0 else 0
            lucro_unit = novo_preco - custo
            lucro_total = lucro_unit * qtd if lucro_unit > 0 else 0
            resultado = (
                f"Produto: {desc}\n"
                f"Custo: {brl(custo)}  |  Qtd: {qtd_fmt(qtd)}\n"
                f"Preço atual: {brl(preco_atual)}\n"
                f"Preço simulado: {brl(novo_preco)}\n\n"
                f"Margem: {margem_nova:.1f}%\n"
                f"Markup: {markup_novo:.1f}%\n"
                f"Lucro unitário: {brl(lucro_unit)}\n"
                f"Lucro potencial total: {brl(lucro_total)}"
            )
            self.aviso("Simulação de Preço", resultado)
            pop.dismiss()

        preco_sugerido = str(preco_atual).replace(".", ",") if preco_atual else ""
        self._popup_form(
            f"Simular preço — {desc}",
            [("Novo preço de venda (R$)", "Ex.: 39,90", preco_sugerido)],
            calcular,
            texto_ok="Simular",
        )

    def popup_renomear(self, nome):
        def ok(vals, pop):
            novo = (vals[0] or "").strip()
            if not novo:
                self.aviso("Atenção", "O nome não pode ficar vazio.")
                return
            reservados = {"Resumo", "Histórico", "Correções", "Validades", "Caixa", "Fornecedores", "NFC-e", "+ Aba", "Upload"}
            if novo in reservados:
                self.aviso("Atenção", "Esse nome é reservado.")
                return
            if novo != nome and novo in self.dados["categorias"]:
                self.aviso("Atenção", "Já existe uma categoria com esse nome.")
                return
            self.dados["categorias"][novo] = self.dados["categorias"].pop(nome)
            self.dados["ordem"] = [novo if n == nome else n for n in self.dados["ordem"]]
            self.salvar()
            pop.dismiss()
            self.reconstruir_abas(selecionar=novo)

        self._popup_form(
            "Editar nome da categoria",
            [("Novo nome", "Ex.: Higiene, Eletrônicos", nome)],
            ok,
            texto_ok="Renomear",
        )

    def popup_nova_aba(self):
        def ok(vals, pop):
            nome = (vals[0] or "").strip()
            if not nome:
                self.aviso("Atenção", "Informe o nome da nova categoria.")
                return
            reservados = {"Resumo", "Histórico", "Correções", "Validades", "Caixa", "Fornecedores", "NFC-e", "+ Aba", "Upload"}
            if nome in reservados or nome in self.dados["categorias"]:
                self.aviso("Atenção", "Esse nome já existe ou é reservado.")
                return
            self.dados["categorias"][nome] = {"itens": []}
            self.dados["ordem"].append(nome)
            self.salvar()
            pop.dismiss()
            self.reconstruir_abas(selecionar=nome)

        self._popup_form(
            "Acrescentar nova categoria",
            [("Nome da categoria", "Ex.: Higiene", "")],
            ok,
            texto_ok="Criar categoria",
        )

    def apagar_produto(self, chave, idx):
        lista = self.dados["categorias"][chave]["itens"]
        if 0 <= idx < len(lista):
            item = lista[idx]
            desc = item.get("desc", "")
            qtd = float(item.get("qtd", 0) or 0)
            custo_item = float(item.get("custo", 0) or 0)
            self.registrar_movimentacao(
                chave, desc, "exclusao", qtd, qtd, 0.0, custo=custo_item, obs="Produto excluído"
            )
            lista.pop(idx)
            self.salvar()
            self.reconstruir_abas(selecionar=chave)

    def confirmar_apagar_aba(self, nome):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        box.add_widget(Label(
            text=f"Apagar a categoria '{nome}' e todos os produtos?",
            color=COR_TEXTO,
        ))
        btns = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        pop = Popup(title="Confirmar", content=box, size_hint=(0.85, None), height=dp(180))
        sim = Button(text="Apagar", background_color=COR_VERMELHO, background_normal="")
        nao = Button(text="Cancelar", background_color=COR_CINZA, background_normal="")

        def apagar(*_):
            self.dados["categorias"].pop(nome, None)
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
        total_val = self.valor_total_estoque()
        lucro_pot = self.lucro_potencial_total()
        margem_med = self.margem_media_ponderada()
        n_prod = self.total_produtos()
        alertas = self.itens_alerta()
        doc = RelatorioPDF()
        doc.definir_data_header(agora)
        doc.titulo("Contabilidade de Estoque")
        doc.paragrafo("Relatorio gerado em %s" % agora)
        doc.espaco(6)
        doc.linha_h(doc.y)
        doc.espaco(12)

        doc.subtitulo("Resumo geral")
        doc.paragrafo("Valor total do estoque: %s" % brl(total_val))
        doc.paragrafo("Lucro potencial total: %s" % brl(lucro_pot))
        doc.paragrafo("Margem media ponderada: %.1f%%" % margem_med)
        doc.paragrafo("Total de produtos cadastrados: %d" % n_prod)
        doc.paragrafo("Itens com alerta (baixo ou zerado): %d" % len(alertas))
        doc.espaco(10)

        doc.subtitulo("Alertas de estoque")
        if not alertas:
            doc.paragrafo("Nenhum item com estoque baixo ou zerado.")
        else:
            for nome_cat, item, status in alertas:
                doc.paragrafo(
                    "%s — %s | Qtd: %s | Min: %s | %s"
                    % (nome_cat, item.get("desc", ""), qtd_fmt(item.get("qtd", 0)),
                       qtd_fmt(item.get("minimo", 0)), status)
                )
        doc.espaco(10)

        doc.subtitulo("Últimas movimentações (com valores)")
        movs = self.dados.get("movimentacoes", [])[:30]  # últimas 30 no PDF
        if not movs:
            doc.paragrafo("Nenhuma movimentação registrada.")
        else:
            for mov in movs:
                doc.paragrafo(
                    "%s | %s | %s | %s: %s | Valor: %s (de %s para %s)"
                    % (
                        mov.get("data", ""),
                        mov.get("categoria", ""),
                        mov.get("produto", ""),
                        mov.get("tipo", "").upper(),
                        qtd_fmt(mov.get("quantidade", 0)),
                        brl(mov.get("valor_mov", 0)),
                        qtd_fmt(mov.get("qtd_anterior", 0)),
                        qtd_fmt(mov.get("qtd_nova", 0)),
                    )
                )
        doc.espaco(10)

        doc.subtitulo("Estoque por categoria")
        for nome in self.dados["ordem"]:
            if nome not in self.dados["categorias"]:
                continue
            cat = self.dados["categorias"][nome]
            valor_cat = self.valor_categoria(nome)
            doc.espaco(4)
            doc.paragrafo("%s  |  valor %s" % (nome, brl(valor_cat)), tamanho=11)
            itens = cat.get("itens", [])
            if not itens:
                doc.paragrafo("   (nenhum produto)")
            else:
                for item in itens:
                    status, _ = self.status_item(item)
                    lucro = self.lucro_potencial_item(item)
                    margem = self.margem_pct(item)
                    lucro_txt = " | Lucro: %s" % brl(lucro) if lucro > 0 else ""
                    margem_txt = " | Margem: %.0f%%" % margem if margem > 0 else ""
                    doc.paragrafo(
                        "   - %s | Qtd: %s | Custo: %s | Valor: %s%s%s | Min: %s | %s"
                        % (
                            item.get("desc", ""),
                            qtd_fmt(item.get("qtd", 0)),
                            brl(item.get("custo", 0)),
                            brl(self.valor_item(item)),
                            lucro_txt,
                            margem_txt,
                            qtd_fmt(item.get("minimo", 0)),
                            status,
                        )
                    )
        doc.espaco(16)
        doc.paragrafo("Arquivo gerado pelo app Contabilidade de Estoque (Pydroid 3).")
        doc.assinar()
        doc.gravar(caminho)

    def exportar_pdf(self):
        pasta = escolher_pasta_pdf()
        nome = "contabilidade_estoque_%s.pdf" % datetime.now().strftime("%Y-%m-%d_%H-%M")
        caminho = os.path.join(pasta, nome)
        try:
            self.montar_relatorio_pdf(caminho)
        except Exception as e:
            self.aviso("Erro ao gerar PDF", str(e))
            return
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(Label(
            text="PDF salvo em:\n\n%s" % caminho,
            color=COR_TEXTO,
            font_size=dp(13),
            halign="center",
            valign="middle",
        ))
        box.children[0].bind(size=lambda w, *_: setattr(w, "text_size", (w.width, w.height)))
        btns = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        ok = Button(text="OK", background_color=COR_AZUL, background_normal="")
        pop = Popup(title="Download do PDF", content=box, size_hint=(0.92, None), height=dp(240))
        ok.bind(on_release=pop.dismiss)
        btns.add_widget(ok)
        box.add_widget(btns)
        pop.open()

    def aviso(self, titulo, msg):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        lab = Label(text=msg, color=COR_TEXTO, font_size=dp(13), halign="center", valign="middle")
        lab.bind(size=lambda w, *_: setattr(w, "text_size", (w.width, None)))
        box.add_widget(lab)
        btn = Button(text="OK", size_hint_y=None, height=dp(42), background_color=COR_AZUL, background_normal="")
        # Altura dinâmica aproximada
        linhas = max(3, msg.count("\n") + 2)
        altura = dp(80 + linhas * 22)
        pop = Popup(title=titulo, content=box, size_hint=(0.9, None), height=altura)
        btn.bind(on_release=pop.dismiss)
        box.add_widget(btn)
        pop.open()


if __name__ == "__main__":
    ContabilidadeEstoqueApp().run()
