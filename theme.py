"""Identidade visual global do Farmar Baby.

Centraliza a paleta, o fundo off-white em degradê e os botões em pílula
com degradê suave. ``instalar_tema()`` deve ser chamado antes de criar
qualquer tela: ele ajusta os padrões do CustomTkinter e substitui
``ctk.CTkButton`` por ``GradientButton`` para que todos os botões do
sistema (telas, modais e popups) sigam o mesmo padrão.
"""

from functools import lru_cache
import tkinter

import customtkinter as ctk
from customtkinter import ThemeManager
from PIL import Image, ImageDraw, ImageTk


# ---------------------------------------------------------------- paleta
FUNDO_TOPO = "#F8FAFC"
FUNDO_BASE = "#EEF2F6"
FUNDO = "#F3F6F9"          # tom médio, usado por áreas "transparentes"
SUPERFICIE = "#FFFFFF"
BORDA = "#E2E8F0"
BORDA_FOCO = "#D7658A"
TEXTO = "#0F172A"
TEXTO_SECUNDARIO = "#1E293B"
TEXTO_SUTIL = "#64748B"
TEXTO_PLACEHOLDER = "#94A3B8"
MARCA = "#C65378"
MARCA_CLARA = "#D7658A"
MARCA_SUAVE = "#FDF2F6"
RAIO_PILULA = 999
RAIO_CARD = 18
RAIO_CAMPO = 12


# ------------------------------------------------------- utilidades de cor
def _hex_para_rgb(cor):
    cor = cor.lstrip("#")
    if len(cor) == 3:
        cor = "".join(c * 2 for c in cor)
    return tuple(int(cor[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_para_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(c))) for c in rgb))


def clarear(cor, fator):
    r, g, b = _hex_para_rgb(cor)
    return _rgb_para_hex((c + (255 - c) * fator for c in (r, g, b)))


def escurecer(cor, fator):
    r, g, b = _hex_para_rgb(cor)
    return _rgb_para_hex((c * (1 - fator) for c in (r, g, b)))


def _normalizar(widget, cor):
    """Converte nomes Tk (ex.: 'white') para hexadecimal."""
    if cor.startswith("#") and len(cor) in (4, 7):
        return cor
    r, g, b = widget.winfo_rgb(cor)
    return _rgb_para_hex((r // 256, g // 256, b // 256))


@lru_cache(maxsize=64)
def _imagem_degrade(largura, altura, topo, base):
    """Degradê vertical suave do topo para a base."""
    largura, altura = max(1, largura), max(1, altura)
    coluna = Image.new("RGB", (1, altura))
    r1, g1, b1 = _hex_para_rgb(topo)
    r2, g2, b2 = _hex_para_rgb(base)
    for y in range(altura):
        t = y / max(1, altura - 1)
        coluna.putpixel(
            (0, y),
            (
                round(r1 + (r2 - r1) * t),
                round(g1 + (g2 - g1) * t),
                round(b1 + (b2 - b1) * t),
            ),
        )
    return coluna.resize((largura, altura))


@lru_cache(maxsize=256)
def _imagem_botao(largura, altura, raio, topo, base, fundo):
    """Retângulo arredondado com degradê, suavizado (supersampling)."""
    escala = 3
    w, h = max(1, largura) * escala, max(1, altura) * escala
    degrade = _imagem_degrade(w, h, topo, base)
    mascara = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mascara).rounded_rectangle(
        (0, 0, w - 1, h - 1),
        radius=min(raio * escala, h // 2, w // 2),
        fill=255,
    )
    imagem = Image.new("RGB", (w, h), _hex_para_rgb(fundo))
    imagem.paste(degrade, (0, 0), mascara)
    return imagem.resize((max(1, largura), max(1, altura)), Image.LANCZOS)


# ------------------------------------------------------------- componentes
class GradientFrame(ctk.CTkFrame):
    """Frame de página com fundo off-white em degradê vertical.

    O degradê é desenhado no canvas interno do próprio frame, que não é
    listado em ``winfo_children()``; assim telas que limpam o painel
    destruindo os filhos não removem o fundo.
    """

    def __init__(self, master, topo=FUNDO_TOPO, base=FUNDO_BASE, **kwargs):
        kwargs.setdefault("fg_color", FUNDO)
        kwargs.setdefault("corner_radius", 0)
        self._topo = topo
        self._base = base
        self._foto_degrade = None
        super().__init__(master, **kwargs)
        self._canvas.bind("<Configure>", self._pintar_degrade, add="+")

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        self._pintar_degrade()

    def _pintar_degrade(self, _event=None):
        if not self._canvas.winfo_exists():
            return
        largura = self._canvas.winfo_width()
        altura = self._canvas.winfo_height()
        if largura <= 1 or altura <= 1:
            return
        imagem = _imagem_degrade(largura, altura, self._topo, self._base)
        self._foto_degrade = ImageTk.PhotoImage(imagem, master=self._canvas)
        self._canvas.delete("fb_degrade")
        self._canvas.create_image(
            0, 0, image=self._foto_degrade, anchor="nw", tags="fb_degrade"
        )
        self._canvas.tag_raise("fb_degrade")


def aplicar_fundo_degrade(janela, topo=FUNDO_TOPO, base=FUNDO_BASE):
    """Aplica o fundo em degradê a uma janela (CTk/CTkToplevel)."""
    janela.configure(fg_color=FUNDO)
    rotulo = tkinter.Label(janela, borderwidth=0, highlightthickness=0)
    rotulo.place(x=0, y=0, relwidth=1, relheight=1)
    rotulo.lower()

    def pintar(_event=None):
        if not rotulo.winfo_exists():
            return
        largura, altura = janela.winfo_width(), janela.winfo_height()
        if largura <= 1 or altura <= 1:
            return
        foto = ImageTk.PhotoImage(
            _imagem_degrade(largura, altura, topo, base), master=rotulo
        )
        rotulo.configure(image=foto)
        rotulo.image = foto

    janela.bind("<Configure>", pintar, add="+")
    janela.after(30, pintar)
    return rotulo


class GradientButton(ctk.CTkButton):
    """CTkButton em pílula, com degradê suave e estados hover/active.

    Botões preenchidos mantêm a cor da marca recebida em ``fg_color``:
    o topo fica levemente mais claro e a base levemente mais escura.
    No hover o botão fica mais brilhante; ao clicar, mais escuro.
    Botões transparentes (links e navegação) mantêm o comportamento
    padrão, apenas com cantos arredondados.
    """

    def __init__(self, master=None, **kwargs):
        kwargs["corner_radius"] = RAIO_PILULA
        kwargs.setdefault("border_width", 0)
        self._fb_foto = None
        self._fb_estado = "normal"
        super().__init__(master, **kwargs)
        self._canvas.bind("<ButtonPress-1>", self._fb_pressionar, add="+")
        self._canvas.bind("<Configure>", lambda _e: self._fb_pintar(), add="+")

    # -- cores -----------------------------------------------------------
    def _fb_preenchido(self):
        return self._fg_color != "transparent"

    def _fb_cor_base(self):
        base = _normalizar(self, self._apply_appearance_mode(self._fg_color))
        if self._state == tkinter.DISABLED:
            return clarear(base, 0.35)
        if self._fb_estado == "hover":
            return clarear(base, 0.10)
        if self._fb_estado == "active":
            return escurecer(base, 0.10)
        return base

    # -- pintura ---------------------------------------------------------
    def _fb_pintar(self):
        if not self._canvas.winfo_exists():
            return
        if not self._fb_preenchido():
            self._canvas.delete("fb_degrade")
            return
        largura = self._canvas.winfo_width()
        altura = self._canvas.winfo_height()
        if largura <= 1 or altura <= 1:
            largura = round(self._apply_widget_scaling(self._current_width))
            altura = round(self._apply_widget_scaling(self._current_height))
        borda = round(self._apply_widget_scaling(self._border_width))
        cor = self._fb_cor_base()
        fundo = _normalizar(self, self._apply_appearance_mode(self._bg_color))
        imagem = _imagem_botao(
            largura - 2 * borda,
            altura - 2 * borda,
            round(self._apply_widget_scaling(self._corner_radius)) - borda,
            clarear(cor, 0.14),
            escurecer(cor, 0.08),
            _normalizar(self, self._apply_appearance_mode(self._border_color))
            if borda else fundo,
        )
        self._fb_foto = ImageTk.PhotoImage(imagem, master=self._canvas)
        self._canvas.delete("fb_degrade")
        self._canvas.create_image(
            borda, borda, image=self._fb_foto, anchor="nw", tags="fb_degrade"
        )
        self._canvas.tag_raise("fb_degrade")
        # o centro do degradê corresponde à cor base: rótulos usam essa cor
        meio = _rgb_para_hex(
            (a + b) / 2
            for a, b in zip(
                _hex_para_rgb(clarear(cor, 0.14)),
                _hex_para_rgb(escurecer(cor, 0.08)),
            )
        )
        for rotulo in (self._text_label, self._image_label):
            if rotulo is not None:
                rotulo.configure(bg=meio)
                if not getattr(rotulo, "_fb_vinculado", False):
                    rotulo.bind("<ButtonPress-1>", self._fb_pressionar, add="+")
                    rotulo._fb_vinculado = True

    def _draw(self, no_color_updates=False):
        super()._draw(no_color_updates)
        self._fb_pintar()

    # -- estados -----------------------------------------------------------
    def _on_enter(self, event=None):
        super()._on_enter(event)
        if self._fb_preenchido() and self._state == "normal" and self._hover:
            self._fb_estado = "hover"
            self._fb_pintar()

    def _on_leave(self, event=None):
        super()._on_leave(event)
        if self._fb_preenchido():
            self._fb_estado = "normal"
            self._fb_pintar()

    def _fb_pressionar(self, _event=None):
        if self._fb_preenchido() and self._state == "normal":
            self._fb_estado = "active"
            self._fb_pintar()


def card_flutuante(master, relwidth=0.86, relheight=0.86, raio=24):
    """Card branco centralizado com sombra difusa em camadas.

    As camadas de sombra são frames levemente mais escuros que o fundo,
    deslocados para baixo, simulando uma *soft shadow*.
    """
    camadas = (
        (0.014, 10, "#E9EEF4"),
        (0.008, 6, "#E3E9F0"),
        (0.003, 3, "#DCE3EB"),
    )
    for expansao, deslocamento, cor in camadas:
        ctk.CTkFrame(
            master, fg_color=cor, corner_radius=raio + 4,
            bg_color=FUNDO,
        ).place(
            relx=0.5, rely=0.5, anchor="center",
            relwidth=relwidth + expansao, relheight=relheight + expansao,
            y=deslocamento,
        )
    card = ctk.CTkFrame(
        master, fg_color=SUPERFICIE, border_color=BORDA, border_width=1,
        corner_radius=raio,
    )
    card.place(
        relx=0.5, rely=0.5, anchor="center",
        relwidth=relwidth, relheight=relheight,
    )
    return card


# ---------------------------------------------------------------- instalação
_instalado = False


def instalar_tema():
    """Aplica padrões globais do CustomTkinter (idempotente)."""
    global _instalado
    if _instalado:
        return
    _instalado = True
    ctk.set_appearance_mode("Light")
    tema = ThemeManager.theme

    def definir(widget, **valores):
        for chave, valor in valores.items():
            atual = tema.get(widget, {}).get(chave)
            if isinstance(atual, list):
                valor = [valor, atual[1]]
            tema.setdefault(widget, {})[chave] = valor

    definir("CTk", fg_color=FUNDO)
    definir("CTkToplevel", fg_color=FUNDO)
    definir("CTkFrame", fg_color=SUPERFICIE, top_fg_color=SUPERFICIE,
            border_color=BORDA)
    definir("CTkButton", corner_radius=RAIO_PILULA, fg_color=MARCA,
            hover_color=clarear(MARCA, 0.1), text_color="#FFFFFF")
    definir("CTkEntry", corner_radius=RAIO_CAMPO, fg_color=SUPERFICIE,
            border_color=BORDA, text_color=TEXTO,
            placeholder_text_color=TEXTO_PLACEHOLDER)
    definir("CTkTextbox", corner_radius=RAIO_CAMPO, fg_color=SUPERFICIE,
            border_color=BORDA, text_color=TEXTO)
    definir("CTkOptionMenu", corner_radius=RAIO_CAMPO, fg_color=MARCA_CLARA,
            button_color=MARCA, button_hover_color=clarear(MARCA, 0.1))
    definir("CTkComboBox", corner_radius=RAIO_CAMPO, fg_color=SUPERFICIE,
            border_color=BORDA, button_color=BORDA, text_color=TEXTO)
    definir("CTkSegmentedButton", corner_radius=RAIO_CAMPO,
            selected_color=MARCA_CLARA,
            selected_hover_color=clarear(MARCA_CLARA, 0.1))
    definir("CTkLabel", text_color=TEXTO)
    definir("CTkScrollbar", button_color="#CBD5E1",
            button_hover_color=TEXTO_PLACEHOLDER)
    definir("CTkCheckBox", corner_radius=6, fg_color=MARCA_CLARA,
            border_color="#CBD5E1")
    definir("CTkProgressBar", corner_radius=RAIO_PILULA,
            progress_color=MARCA_CLARA, fg_color=BORDA)

    ctk.CTkButton = GradientButton
