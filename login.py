import customtkinter as ctk
from tkinter import messagebox
import re

import banco
from ui_components import (
    IconEntry,
    PainelInstitucional,
    PasswordField,
    montar_layout_acesso,
    preparar_logo as _preparar_logo,
)
import theme


def email_valido(email):
    """Verifica o formato básico de um endereço de e-mail."""
    return re.fullmatch(r"[^@\s]+@(?:[^.@\s]+\.)+[^.@\s]+", email) is not None


def preparar_logo(caminho, altura_desejada):
    """Mantém a função disponível usando a implementação compartilhada."""
    return _preparar_logo(caminho, altura_desejada)


class TelaLogin:
    def __init__(self, master):
        self.master = master

        (
            self.painel_principal,
            self.painel_institucional,
            self.painel_formulario,
        ) = montar_layout_acesso(
            self.master,
            mensagem=(
                "Um espaço de acolhimento e informação\n"
                "para acompanhar cada etapa da gestação."
            ),
        )

        self.conteudo_centro = ctk.CTkFrame(
            self.painel_formulario,
            fg_color="transparent",
            width=380,
        )
        self.conteudo_centro.grid(row=0, column=0, padx=30, pady=24)
        self.conteudo_centro.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self.conteudo_centro,
            text="Bem-vinda de volta",
            font=("Segoe UI", 28, "bold"),
            text_color=theme.TEXTO,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", pady=(0, 4))
        ctk.CTkLabel(
            self.conteudo_centro,
            text="Entre com seus dados para continuar.",
            font=("Segoe UI", 13),
            text_color=theme.TEXTO_SUTIL,
            anchor="w",
        ).grid(row=1, column=0, sticky="ew", pady=(0, 26))

        self.perfil_selecionado = ctk.StringVar(value="Gestante")
        self.seletor_perfil = ctk.CTkSegmentedButton(
            self.conteudo_centro,
            values=["Gestante", "Profissional"],
            variable=self.perfil_selecionado,
            selected_color=theme.MARCA_CLARA,
            selected_hover_color=theme.clarear(theme.MARCA_CLARA, 0.1),
            fg_color=theme.FUNDO_BASE,
            unselected_color=theme.FUNDO_BASE,
            unselected_hover_color=theme.BORDA,
            text_color=theme.TEXTO_SECUNDARIO,
            font=("Segoe UI", 13, "bold"),
            width=360,
            height=40,
        )
        self.seletor_perfil.grid(
            row=2,
            column=0,
            sticky="ew",
            pady=(0, 22),
        )

        ctk.CTkLabel(
            self.conteudo_centro,
            text="E-mail",
            font=("Segoe UI", 12, "bold"),
            text_color=theme.TEXTO_SECUNDARIO,
            anchor="w",
        ).grid(row=3, column=0, sticky="ew", pady=(0, 7))
        self.usuario = IconEntry(
            self.conteudo_centro,
            icon="envelope",
            placeholder_text="voce@exemplo.com",
            width=360,
            height=50,
        )
        self.usuario.grid(row=4, column=0, sticky="ew", pady=(0, 16))

        ctk.CTkLabel(
            self.conteudo_centro,
            text="Senha",
            font=("Segoe UI", 12, "bold"),
            text_color=theme.TEXTO_SECUNDARIO,
            anchor="w",
        ).grid(row=5, column=0, sticky="ew", pady=(0, 7))
        self.senha = PasswordField(
            self.conteudo_centro,
            width=360,
            height=50,
        )
        self.senha.grid(row=6, column=0, sticky="ew")

        self.usuario.bind("<Return>", self._ao_pressionar_enter)
        self.senha.bind("<Return>", self._ao_pressionar_enter)

        self.botao_entrar = ctk.CTkButton(
            self.conteudo_centro,
            height=48,
            text="Entrar",
            font=("Segoe UI", 15, "bold"),
            fg_color=theme.MARCA,
            command=self.validar_login,
        )
        self.botao_entrar.grid(
            row=7,
            column=0,
            sticky="ew",
            pady=(24, 10),
        )

        self.botao_convidado = ctk.CTkButton(
            self.conteudo_centro,
            height=44,
            text="Entrar como convidado",
            font=("Segoe UI", 13, "bold"),
            fg_color="transparent",
            border_width=1,
            border_color=theme.BORDA,
            text_color=theme.TEXTO_SECUNDARIO,
            hover_color=theme.FUNDO_BASE,
            command=self.entrar_como_convidado,
        )
        self.botao_convidado.grid(
            row=8,
            column=0,
            sticky="ew",
            pady=(0, 12),
        )

        self.link_cadastro = ctk.CTkButton(
            self.conteudo_centro,
            text="Ainda não tem uma conta?  Criar cadastro",
            font=("Segoe UI", 12, "bold"),
            fg_color="transparent",
            text_color=theme.MARCA,
            hover_color=theme.MARCA_SUAVE,
            command=self.master.abrir_cadastro,
        )
        self.link_cadastro.grid(row=9, column=0, pady=(0, 10))

        ctk.CTkLabel(
            self.conteudo_centro,
            text="Farmar Baby  •  Cuidado e informação",
            font=("Segoe UI", 10),
            text_color=theme.TEXTO_PLACEHOLDER,
        ).grid(row=10, column=0, pady=(4, 0))

        self._focus_after_id = self.master.after(100, self.usuario.focus_set)

    def alternar_visibilidade_senha(self):
        self.senha.toggle_visibility()

    def _ao_pressionar_enter(self, _event):
        self.validar_login()
        return "break"

    def entrar_como_convidado(self):
        """Permite acesso imediato em modo demonstração sem informar e-mail ou senha."""
        tipo_perfil = self.perfil_selecionado.get().lower()
        nome = (
            "Convidada (Demo)"
            if tipo_perfil == "gestante"
            else "Profissional Convidado (Demo)"
        )
        usuario = {
            "id": 1,
            "nome": nome,
            "email": "convidado@farmarbaby.demo",
            "tipo": tipo_perfil,
            "convidado": True,
        }
        if tipo_perfil == "gestante":
            self.master.abrir_dashboard(usuario)
        else:
            self.master.abrir_dashboard_profissional(usuario)

    def validar_login(self):
        email = self.usuario.get().strip()
        senha_digitada = self.senha.get()
        tipo_perfil = self.perfil_selecionado.get().lower()  # "gestante" ou "profissional"

        if not email:
            messagebox.showerror(
                "Dados incompletos",
                "Informe seu e-mail para entrar.",
            )
            return

        if not email_valido(email):
            messagebox.showerror(
                "E-mail inválido",
                "Digite um endereço de e-mail válido.",
            )
            return

        # Modo demonstração: tenta autenticar no banco; se não existir ou o banco
        # estiver indisponível, permite entrar com qualquer e-mail válido.
        usuario = None
        try:
            if senha_digitada:
                usuario = banco.validar_login(email, senha_digitada, tipo_perfil)
        except banco.ErroBanco:
            usuario = None

        if usuario is None:
            nome_demo = email.split("@")[0].replace(".", " ").title() or "Usuário Demo"
            usuario = {
                "id": 1,
                "nome": nome_demo,
                "email": email,
                "tipo": tipo_perfil,
            }

        if usuario["tipo"] == "gestante":
            self.master.abrir_dashboard(usuario)
        else:
            self.master.abrir_dashboard_profissional(usuario)