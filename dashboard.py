import logging
import tkinter as tk
from datetime import date, datetime
from tkinter import messagebox

import customtkinter as ctk
import mysql.connector

from config_database import DatabaseConnectionError
from repositorio_clinico import ErroPersistenciaClinica, RepositorioClinico
from ui_components import Sidebar


class TelaDashboard:
    logger = logging.getLogger(__name__)

    CORES = {
        "fundo": "#f7f8fb",
        "superficie": "#ffffff",
        "rosa_claro": "#fff3f7",
        "rosa_borda": "#f3d9e3",
        "rosa": "#d7658a",
        "rosa_escuro": "#a94e70",
        "texto": "#293447",
        "texto_sutil": "#748094",
        "grade": "#e9edf3",
    }

    # Respostas prontas do Assistente IA (palavra-chave -> resposta)
    RESPOSTAS = {
        "cólica": "Cólicas leves e esporádicas costumam ser normais, pelo crescimento do útero. Se forem fortes, frequentes ou vierem com sangramento, procure atendimento médico.",
        "alimento": "Evite carnes, ovos e peixes crus, leite e queijos não pasteurizados, excesso de cafeína e álcool. Lave bem frutas e verduras. Seu pré-natalista pode ajustar essa lista para você.",
        "exerc": "Caminhada leve, hidroginástica, yoga e alongamentos costumam ser bem indicados na gestação. Confirme com seu médico antes de começar qualquer atividade.",
    }
    RESPOSTA_PADRAO = "Entendi sua dúvida. Lembre-se de manter repouso adequado e consultar o seu pré-natalista para orientações clínicas personalizadas!"

    PERGUNTAS_RAPIDAS = [
        "É normal sentir cólicas?",
        "Quais alimentos devo evitar?",
        "Exercícios recomendados?",
    ]

    # Conteúdo da Caderneta (dados de exemplo; informações gerais, não substituem o pré-natalista)
    CADERNETA = [
        {
            "icone": "📅", "titulo": "Meu Pré-natal", "resumo": "Consultas, exames e vacinas",
            "secoes": [
                ("Consultas", [
                    "As consultas pessoais registradas no MySQL aparecem na seção Consultas.",
                    "Confirme datas, locais e orientações com sua equipe de pré-natal.",
                ]),
                ("Vacinas (informações gerais)", [
                    "dTpa (difteria, tétano e coqueluche): a partir da 20ª semana",
                    "Gripe (influenza): conforme a campanha do ano",
                    "Hepatite B: se o esquema não estiver completo",
                ]),
            ],
        },
        {
            "icone": "👶", "titulo": "Desenvolvimento do Bebê", "resumo": "Acompanhe cada fase",
            "secoes": [
                ("Semana 24 (referência geral; valores aproximados)", [
                    "Mede cerca de 30 cm e pesa perto de 600 g",
                    "Os pulmões continuam amadurecendo",
                    "Já percebe sons do ambiente, como a sua voz",
                    "Os movimentos ficam mais fortes e frequentes",
                ]),
            ],
        },
        {
            "icone": "🥗", "titulo": "Alimentação e Saúde", "resumo": "Dicas para uma gestação saudável",
            "secoes": [
                ("O que priorizar", [
                    "Alimentos ricos em ferro e cálcio",
                    "Hidratação constante ao longo do dia",
                    "Frutas, verduras e legumes da estação",
                ]),
                ("O que evitar", [
                    "Carnes, ovos e peixes crus ou mal passados",
                    "Leite e queijos não pasteurizados",
                    "Excesso de cafeína e qualquer bebida alcoólica",
                ]),
            ],
        },
        {
            "icone": "🩺", "titulo": "Sintomas e Cuidados", "resumo": "Saiba o que é normal",
            "secoes": [
                ("Costumam ser normais", [
                    "Azia e sensação de estômago cheio",
                    "Inchaço leve nos pés ao fim do dia",
                    "Dor nas costas e cansaço",
                ]),
                ("Procure atendimento se houver", [
                    "Sangramento ou perda de líquido",
                    "Dor de cabeça forte que não passa, ou visão turva",
                    "Inchaço repentino no rosto ou nas mãos",
                    "Febre ou dor ao urinar",
                    "Diminuição dos movimentos do bebê",
                    "Contrações regulares antes de 37 semanas",
                ]),
            ],
        },
        {
            "icone": "🧪", "titulo": "Exames e Resultados", "resumo": "Acompanhe seus exames",
            "secoes": [
                ("Resultados pessoais", [
                    "Esta caderneta não contém resultados de exames pessoais.",
                    "Converse com sua equipe de pré-natal sobre seus resultados.",
                ]),
                ("Sobre os exames", [
                    "A solicitação e a interpretação dos exames dependem da avaliação profissional.",
                ]),
            ],
        },
        {
            "icone": "🏥", "titulo": "Plano de Parto", "resumo": "Suas preferências e desejos",
            "secoes": [
                ("Preferências (a definir com a equipe)", [
                    "Local do parto: a definir",
                    "Acompanhante: a definir",
                    "Alívio da dor: a definir",
                    "Contato pele a pele logo após o nascimento",
                ]),
            ],
        },
        {
            "icone": "ℹ️", "titulo": "Informações Importantes", "resumo": "Orientações e materiais úteis",
            "secoes": [
                ("Telefones úteis", [
                    "SAMU: 192",
                    "Disque Saúde: 136",
                    "Central de Atendimento à Mulher: 180",
                ]),
                ("Seus direitos", [
                    "Direito a acompanhante durante o trabalho de parto e o parto",
                    "Licença-maternidade de 120 dias",
                ]),
            ],
        },
    ]

    def __init__(self, master, usuario=None):
        self.master = master
        self.usuario = usuario
        self.repositorio = RepositorioClinico()
        self.gestacao = None
        self.registros_clinicos = []
        self.consultas = []
        self.vacinas = []
        self.erro_dados = None
        self.carregar_dados_clinicos()

        self.container_geral = ctk.CTkFrame(
            self.master,
            fg_color=self.CORES["fundo"],
            corner_radius=0,
        )
        self.container_geral.pack(fill="both", expand=True)

        nome_usuario = (
            self.usuario.get("nome", "Gestante")
            if isinstance(self.usuario, dict)
            else "Gestante"
        )
        itens_menu = (
            ("inicio", "Início", "home", lambda: self.mudar_aba("inicio")),
            (
                "caderneta",
                "Caderneta Digital",
                "book",
                lambda: self.mudar_aba("caderneta"),
            ),
            ("ia", "Assistente IA", "comments", lambda: self.mudar_aba("ia")),
            (
                "monitoramento",
                "Monitoramento",
                "heartbeat",
                lambda: self.mudar_aba("monitoramento"),
            ),
        )
        self.sidebar = Sidebar(
            self.container_geral,
            nome_usuario=nome_usuario,
            perfil="Gestante",
            itens=itens_menu,
            comando_sair=self.master.abrir_login,
        )
        self.sidebar.pack(side="left", fill="y")
        self.menu_lateral = self.sidebar
        self.btn_inicio = self.sidebar.buttons["inicio"]
        self.btn_caderneta = self.sidebar.buttons["caderneta"]
        self.btn_ia = self.sidebar.buttons["ia"]
        self.btn_monitoramento = self.sidebar.buttons["monitoramento"]
        self.btn_sair = self.sidebar.btn_sair

        self.painel_conteudo = ctk.CTkFrame(
            self.container_geral,
            fg_color=self.CORES["fundo"],
            corner_radius=0,
        )
        self.painel_conteudo.pack(side="right", fill="both", expand=True)

        self.mudar_aba("inicio")

    def criar_cabecalho_pagina(self, titulo, descricao):
        """Padroniza o título e a descrição das páginas do dashboard."""
        cabecalho = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color="transparent",
        )
        cabecalho.pack(fill="x", padx=30, pady=(24, 16))
        ctk.CTkLabel(
            cabecalho,
            text=titulo,
            font=("Segoe UI", 26, "bold"),
            text_color=self.CORES["texto"],
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            cabecalho,
            text=descricao,
            font=("Segoe UI", 12),
            text_color=self.CORES["texto_sutil"],
            anchor="w",
            wraplength=self.largura_conteudo(60),
            justify="left",
        ).pack(fill="x", pady=(3, 0))
        return cabecalho

    def largura_conteudo(self, margem=0):
        """Calcula uma largura de texto segura para o painel atual."""
        largura = self.painel_conteudo.winfo_width()
        if largura <= 1:
            largura_sidebar = self.sidebar.winfo_width()
            if largura_sidebar <= 1:
                largura_sidebar = int(self.sidebar.cget("width"))
            largura = self.master.winfo_width() - largura_sidebar
        return max(largura - margem, 200)

    def id_usuario(self):
        if not isinstance(self.usuario, dict):
            return None
        usuario_id = self.usuario.get("id")
        return usuario_id if isinstance(usuario_id, int) and usuario_id > 0 else None

    def carregar_dados_clinicos(self):
        usuario_id = self.id_usuario()
        if usuario_id is None:
            return
        try:
            self.gestacao = self.repositorio.obter_gestacao_usuario(usuario_id)
            self.registros_clinicos = (
                self.repositorio.listar_sinais_vitais_usuario(usuario_id)
            )
            self.consultas = self.repositorio.listar_consultas_gestante(
                usuario_id
            )
            self.vacinas = self.repositorio.listar_vacinas_gestante(usuario_id)
            self.erro_dados = None
        except (DatabaseConnectionError, mysql.connector.Error) as erro:
            self.logger.error(
                "Falha ao carregar dados da gestante: tipo=%s mysql_errno=%s "
                "sqlstate=%s",
                type(erro).__name__,
                getattr(erro, "errno", None),
                getattr(erro, "sqlstate", None),
            )
            self.erro_dados = (
                "Não foi possível carregar os dados do MySQL. "
                "Verifique a conexão e tente novamente."
            )
            self.gestacao = None
            self.registros_clinicos = []
            self.consultas = []
            self.vacinas = []

    def criar_botao_menu(self, texto, nome_aba):
        """Mantém compatibilidade com chamadas antigas de criação de navegação."""
        return self.sidebar.buttons[nome_aba]

    def limpar_painel(self):
        """Limpa o lado direito antes de desenhar a nova aba"""
        for componente in self.painel_conteudo.winfo_children():
            componente.destroy()

    def mudar_aba(self, nome_aba):
        self.limpar_painel()

        self.sidebar.set_active(nome_aba)

        if nome_aba == "inicio":
            self.carregar_inicio()
        elif nome_aba == "caderneta":
            self.carregar_caderneta()
        elif nome_aba == "ia":
            self.carregar_assistente_ia()
        elif nome_aba == "monitoramento":
            self.carregar_monitoramento()

    def saudacao(self):
        """Mostra o primeiro nome da gestante logada (ou "Mamãe" no acesso de teste)"""
        if self.usuario:
            return f"Olá, {self.usuario['nome'].split()[0].title()}! 👋"
        return "Olá, Mamãe! 👋"

    def mostrar_aviso_demonstracao(self):
        if self.registros_clinicos and self.erro_dados is None:
            return

        aviso = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color="#fff8ed" if self.erro_dados else self.CORES["rosa_claro"],
            border_color="#f2dfb6" if self.erro_dados else self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=12,
        )
        aviso.pack(fill="x", padx=30, pady=(0, 14))
        ctk.CTkLabel(
            aviso,
            text=(
                "NÃO FOI POSSÍVEL CARREGAR OS DADOS"
                if self.erro_dados
                else "AINDA NÃO HÁ MEDIÇÕES PESSOAIS"
            ),
            font=("Segoe UI", 10, "bold"),
            text_color=self.CORES["rosa_escuro"],
            anchor="w",
        ).pack(fill="x", padx=15, pady=(10, 2))
        ctk.CTkLabel(
            aviso,
            text=self.erro_dados
            or (
                "Os registros serão salvos no MySQL. "
                "Use “Registrar medição” para adicionar sinais vitais reais."
                if self.id_usuario() is not None
                else "Entre em uma conta para consultar e registrar dados no MySQL."
            ),
            font=("Segoe UI", 11),
            text_color=self.CORES["texto_sutil"],
            anchor="w",
            wraplength=self.largura_conteudo(60),
        ).pack(fill="x", padx=15, pady=(0, 10))

    # --- ABA 0: INÍCIO ---
    def carregar_inicio(self):
        self.criar_cabecalho_pagina(
            self.saudacao(),
            "Um espaço para acompanhar sua jornada com mais tranquilidade.",
        )

        self.mostrar_aviso_demonstracao()

        acao = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color="transparent",
        )
        acao.pack(fill="x", padx=30, pady=(0, 12))
        ctk.CTkLabel(
            acao,
            text="Resumo do seu acompanhamento",
            font=("Segoe UI", 15, "bold"),
            text_color=self.CORES["texto"],
        ).pack(side="left", anchor="center")
        ctk.CTkButton(
            acao,
            text="＋ Registrar medição",
            height=36,
            corner_radius=10,
            fg_color=self.CORES["rosa"],
            hover_color=self.CORES["rosa_escuro"],
            font=("Segoe UI", 11, "bold"),
            command=self.abrir_formulario_medicao,
        ).pack(side="right")

        card_progresso = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color=self.CORES["superficie"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=18,
        )
        card_progresso.pack(fill="x", padx=30, pady=(0, 14))

        data_parto = (
            self.gestacao.get("data_provavel_parto")
            if self.gestacao
            else None
        )
        data_concepcao = (
            self.gestacao.get("data_provavel_concepcao")
            if self.gestacao
            else None
        )
        topo_progresso = ctk.CTkFrame(
            card_progresso,
            fg_color="transparent",
        )
        topo_progresso.pack(fill="x", padx=20, pady=(15, 0))
        ctk.CTkLabel(
            topo_progresso,
            text=(
                self.formatar_data(data_parto)
                if data_parto
                else "Sem gestação cadastrada"
            ),
            font=("Segoe UI", 23, "bold"),
            text_color=self.CORES["texto"],
        ).pack(side="left")
        ctk.CTkLabel(
            topo_progresso,
            text=(
                self.gestacao.get("tipo_sanguineo") or "Tipo sanguíneo não informado"
                if self.gestacao
                else "Aguardando dados"
            ),
            font=("Segoe UI", 10, "bold"),
            text_color=self.CORES["rosa_escuro"],
            fg_color=self.CORES["rosa_claro"],
            corner_radius=10,
        ).pack(side="right", padx=2, pady=5, ipadx=10, ipady=5)

        ctk.CTkLabel(
            card_progresso,
        text=(
            f"Data provável de concepção: {self.formatar_data(data_concepcao)}"
            if data_concepcao
            else (
                "Data provável do parto cadastrada no MySQL."
                if data_parto
                else "As datas da gestação aparecerão quando estiverem cadastradas."
            )
        ),
            font=("Segoe UI", 10),
            text_color=self.CORES["texto_sutil"],
            anchor="w",
        ).pack(fill="x", padx=20, pady=(0, 15))

        registro_atual = (
        self.registros_clinicos[-1]
        if self.registros_clinicos
        else None
        )
        consultas_futuras = [
        consulta
        for consulta in self.consultas
        if consulta.get("situacao") == "agendado"
        and consulta.get("data_consulta") is not None
        and consulta["data_consulta"] >= date.today()
        ]
        proxima_consulta = min(
        consultas_futuras,
        key=lambda consulta: (
            consulta.get("data_consulta"),
            consulta.get("horario") or "",
        ),
        default=None,
        )
        linha_cards = ctk.CTkFrame(self.painel_conteudo, fg_color="transparent")
        linha_cards.pack(fill="x", padx=25, pady=(0, 14))
        for coluna in range(3):
            linha_cards.columnconfigure(coluna, weight=1)
        largura_resumo_card = max(
            (self.largura_conteudo(50) // 3) - 12,
            100,
        )

        resumos = [
            (
                "📅 Próxima consulta",
                (
                    f'{self.formatar_data(proxima_consulta["data_consulta"])}'
                    + (
                        f' às {proxima_consulta["horario"]}'
                        if proxima_consulta.get("horario")
                        else ""
                    )
                    if proxima_consulta
                    else "Não informada"
                ),
                "Consulta vinculada ao seu cadastro"
                if proxima_consulta
                else "Nenhuma consulta agendada no MySQL",
            ),
            (
                "🩺 Última pressão",
                (
                    f'{registro_atual["pa_sistolica"]}/'
                    f'{registro_atual["pa_diastolica"]} mmHg'
                    if registro_atual
                    else "—"
                ),
                "Registro manual no MySQL"
                if registro_atual
                else "Sem sinais vitais registrados",
            ),
            (
                "💓 Frequência cardíaca",
                f'{registro_atual["bpm"]} BPM' if registro_atual else "—",
                "Último registro disponível"
                if registro_atual
                else "Sem sinais vitais registrados",
            ),
        ]
        for coluna, (titulo, valor, detalhe) in enumerate(resumos):
            card = ctk.CTkFrame(
                linha_cards,
                fg_color=self.CORES["superficie"],
                border_color=self.CORES["rosa_borda"],
                border_width=1,
                corner_radius=15,
            )
            card.grid(row=0, column=coluna, padx=5, sticky="nsew")
            ctk.CTkLabel(
                card,
                text=titulo,
                font=("Segoe UI", 10, "bold"),
                text_color=self.CORES["texto_sutil"],
                wraplength=largura_resumo_card,
            ).pack(fill="x", padx=11, pady=(12, 4))
            ctk.CTkLabel(
                card,
                text=valor,
                font=("Segoe UI", 20, "bold"),
                text_color=self.CORES["rosa_escuro"],
            ).pack(anchor="w", padx=11)
            ctk.CTkLabel(
                card,
                text=detalhe,
                font=("Segoe UI", 10),
                text_color=self.CORES["texto_sutil"],
            ).pack(anchor="w", padx=11, pady=(1, 12))

        area_perguntas = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color=self.CORES["superficie"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=15,
        )
        area_perguntas.pack(fill="x", padx=30, pady=(0, 20))
        ctk.CTkLabel(
            area_perguntas,
            text="Quer conversar com a assistente?",
            font=("Segoe UI", 13, "bold"),
            text_color=self.CORES["texto"],
            anchor="w",
        ).pack(fill="x", padx=15, pady=(12, 7))
        botoes_perguntas = ctk.CTkFrame(
            area_perguntas,
            fg_color="transparent",
        )
        botoes_perguntas.pack(fill="x", padx=12, pady=(0, 12))
        for indice, pergunta in enumerate(self.PERGUNTAS_RAPIDAS):
            ctk.CTkButton(
                botoes_perguntas,
                text=pergunta,
                fg_color=self.CORES["rosa_claro"],
                text_color=self.CORES["rosa_escuro"],
                hover_color="#f8e1e9",
                border_width=1,
                border_color=self.CORES["rosa_borda"],
                corner_radius=10,
                height=34,
                font=("Segoe UI", 10),
                command=lambda p=pergunta: self.perguntar_pela_inicio(p),
            ).grid(
                row=indice // 2,
                column=indice % 2,
                padx=3,
                pady=3,
                sticky="ew",
            )
        botoes_perguntas.columnconfigure(0, weight=1)
        botoes_perguntas.columnconfigure(1, weight=1)

    @staticmethod
    def formatar_data(data_iso):
        if isinstance(data_iso, datetime):
            return data_iso.strftime("%d/%m/%Y")
        if isinstance(data_iso, date):
            return data_iso.strftime("%d/%m/%Y")
        if data_iso is None:
            return "Não informada"
        try:
            return datetime.strptime(str(data_iso)[:10], "%Y-%m-%d").strftime(
                "%d/%m/%Y"
            )
        except ValueError:
            return str(data_iso)

    def abrir_formulario_medicao(self):
        janela = ctk.CTkToplevel(self.master)
        janela.title("Registrar sinais vitais")
        largura = max(320, min(480, janela.winfo_screenwidth() - 40))
        altura = max(400, min(610, janela.winfo_screenheight() - 70))
        pos_x = max((janela.winfo_screenwidth() - largura) // 2, 0)
        pos_y = max((janela.winfo_screenheight() - altura) // 2, 0)
        janela.geometry(f"{largura}x{altura}+{pos_x}+{pos_y}")
        janela.minsize(min(largura, 360), min(altura, 420))
        janela.configure(fg_color=self.CORES["fundo"])
        janela.transient(self.master)
        janela.grab_set()

        ctk.CTkLabel(
            janela,
            text="Registrar sinais vitais",
            font=("Segoe UI", 20, "bold"),
            text_color=self.CORES["texto"],
        ).pack(fill="x", padx=22, pady=(18, 3))
        ctk.CTkLabel(
            janela,
            text=(
                "Informe somente valores medidos. O registro será salvo no "
                "MySQL com origem identificada como entrada manual."
            ),
            font=("Segoe UI", 10),
            text_color=self.CORES["texto_sutil"],
            wraplength=max(largura - 48, 220),
            anchor="w",
            justify="left",
        ).pack(fill="x", padx=22, pady=(0, 12))

        formulario = ctk.CTkScrollableFrame(
            janela,
            fg_color=self.CORES["superficie"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=15,
            scrollbar_button_color="#e6c4d1",
            scrollbar_button_hover_color=self.CORES["rosa"],
        )
        formulario.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        campos = {}
        for chave, rotulo, exemplo in (
            ("bpm", "Frequência cardíaca (BPM)", "78"),
            ("pa_sistolica", "Pressão sistólica (mmHg)", "120"),
            ("pa_diastolica", "Pressão diastólica (mmHg)", "80"),
            ("spo2", "Saturação de oxigênio (%)", "98"),
            ("temperatura", "Temperatura (°C)", "36.6"),
        ):
            ctk.CTkLabel(
                formulario,
                text=rotulo,
                font=("Segoe UI", 11, "bold"),
                text_color=self.CORES["texto"],
                anchor="w",
            ).pack(fill="x", padx=16, pady=(12, 4))
            campo = ctk.CTkEntry(
                formulario,
                placeholder_text=exemplo,
                fg_color="#fbf9fb",
                border_color=self.CORES["rosa_borda"],
                corner_radius=10,
                height=38,
                font=("Segoe UI", 11),
            )
            campo.pack(fill="x", padx=16, pady=(0, 3))
            campos[chave] = campo
        self.campos_medicao = campos

        def salvar():
            usuario_id = self.id_usuario()
            if usuario_id is None:
                messagebox.showerror(
                    "Conta necessária",
                    "Entre em uma conta de gestante para salvar sinais vitais.",
                    parent=janela,
                )
                return

            try:
                if any(not campo.get().strip() for campo in campos.values()):
                    raise ValueError("Preencha todos os sinais vitais.")
                valores = {
                    "bpm": int(campos["bpm"].get().strip()),
                    "pa_sistolica": int(
                        campos["pa_sistolica"].get().strip()
                    ),
                    "pa_diastolica": int(
                        campos["pa_diastolica"].get().strip()
                    ),
                    "spo2": campos["spo2"].get().strip().replace(",", "."),
                    "temperatura": (
                        campos["temperatura"].get().strip().replace(",", ".")
                    ),
                }
                self.repositorio.registrar_sinais_vitais(
                    usuario_id=usuario_id,
                    **valores,
                )
            except ValueError as erro:
                messagebox.showerror("Dados inválidos", str(erro), parent=janela)
                return
            except (DatabaseConnectionError, mysql.connector.Error) as erro:
                self.logger.error(
                    "Falha ao salvar sinais vitais: tipo=%s mysql_errno=%s "
                    "sqlstate=%s",
                    type(erro).__name__,
                    getattr(erro, "errno", None),
                    getattr(erro, "sqlstate", None),
                )
                messagebox.showerror(
                    "Falha ao salvar",
                    "Não foi possível salvar os sinais vitais no MySQL. "
                    "Tente novamente.",
                    parent=janela,
                )
                return

            self.carregar_dados_clinicos()
            janela.destroy()
            self.mudar_aba("inicio")

        ctk.CTkButton(
            janela,
            text="Salvar registro",
            height=40,
            corner_radius=10,
            fg_color=self.CORES["rosa"],
            hover_color=self.CORES["rosa_escuro"],
            font=("Segoe UI", 11, "bold"),
            command=salvar,
        ).pack(fill="x", padx=18, pady=(0, 16))
        return janela

    def perguntar_pela_inicio(self, pergunta):
        """Abre a aba da IA e já envia a pergunta escolhida"""
        self.mudar_aba("ia")
        self.enviar_mensagem(pergunta)

    # --- ABA 1: CADERNETA DIGITAL ---
    def carregar_caderneta(self):
        self.criar_cabecalho_pagina(
            "Caderneta Digital",
            "Registros disponíveis no MySQL e conteúdos educativos claramente identificados.",
        )
        self.mostrar_aviso_caderneta()

        lista = ctk.CTkScrollableFrame(
            self.painel_conteudo,
            fg_color="transparent",
            scrollbar_button_color="#e6c4d1",
            scrollbar_button_hover_color=self.CORES["rosa"],
        )
        lista.pack(fill="both", expand=True, padx=25, pady=(0, 15))
        largura_painel = self.largura_conteudo()
        colunas = (
            3 if self.master.winfo_width() >= 1450
            else 2 if largura_painel >= 700
            else 1
        )
        largura_cartao = max(
            (self.largura_conteudo(50) - 10 * colunas) // colunas,
            180,
        )
        wrap_titulo = max(min(largura_cartao - 80, 230), 110)
        wrap_resumo = max(largura_cartao - 24, 120)
        for coluna in range(colunas):
            lista.columnconfigure(coluna, weight=1)

        cartao_pessoal = ctk.CTkFrame(
            lista,
            fg_color=self.CORES["superficie"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=15,
        )
        cartao_pessoal.grid(
            row=0,
            column=0,
            columnspan=colunas,
            sticky="ew",
            padx=5,
            pady=5,
        )
        ctk.CTkLabel(
            cartao_pessoal,
            text="Informações pessoais disponíveis",
            font=("Segoe UI", 13, "bold"),
            text_color=self.CORES["texto"],
            anchor="w",
        ).pack(fill="x", padx=15, pady=(12, 4))

        informacoes = ctk.CTkFrame(cartao_pessoal, fg_color="transparent")
        informacoes.pack(fill="x", padx=8, pady=(0, 10))
        colunas_pessoais = min(3, colunas)
        for coluna in range(colunas_pessoais):
            informacoes.columnconfigure(coluna, weight=1)

        gestacao_texto = (
            f'Data provável do parto: '
            f'{self.formatar_data(self.gestacao["data_provavel_parto"])}\n'
            f'Data provável de concepção: '
            f'{self.formatar_data(self.gestacao["data_provavel_concepcao"])}\n'
            f'Tipo sanguíneo: {self.gestacao.get("tipo_sanguineo") or "Não informado"}'
            if self.gestacao
            else "Nenhuma gestação pessoal cadastrada no MySQL."
        )
        consultas_texto = "\n".join(
            (
                f'{self.formatar_data(item.get("data_consulta"))}'
                + (
                    f' às {item["horario"]}'
                    if item.get("horario")
                    else ""
                )
                + f' • {item.get("situacao", "Sem situação")}'
            )
            for item in self.consultas[:3]
        ) or "Nenhuma consulta pessoal registrada no MySQL."
        vacinas_texto = "\n".join(
            (
                f'{item.get("nome", "Vacina")}'
                + (
                    f' • {self.formatar_data(item["data_vacina"])}'
                    if item.get("data_vacina")
                    else " • sem data registrada"
                )
            )
            for item in self.vacinas[:3]
        ) or "Nenhuma vacina pessoal registrada no MySQL."

        for coluna, (titulo, texto) in enumerate(
            (
                ("Gestação", gestacao_texto),
                ("Consultas", consultas_texto),
                ("Vacinas", vacinas_texto),
            )
        ):
            secao = ctk.CTkFrame(
                informacoes,
                fg_color=self.CORES["rosa_claro"],
                corner_radius=11,
            )
            secao.grid(
                row=coluna // colunas_pessoais,
                column=coluna % colunas_pessoais,
                sticky="nsew",
                padx=4,
                pady=4,
            )
            ctk.CTkLabel(
                secao,
                text=titulo,
                font=("Segoe UI", 11, "bold"),
                text_color=self.CORES["rosa_escuro"],
                anchor="w",
            ).pack(fill="x", padx=10, pady=(9, 3))
            ctk.CTkLabel(
                secao,
                text=texto,
                font=("Segoe UI", 10),
                text_color=self.CORES["texto"],
                anchor="w",
                justify="left",
                wraplength=max(
                    largura_painel // colunas_pessoais - 35,
                    150,
                ),
            ).pack(fill="x", padx=10, pady=(0, 9))

        for indice, item in enumerate(self.CADERNETA):
            linha = ctk.CTkFrame(
                lista,
                fg_color=self.CORES["superficie"],
                border_color=self.CORES["rosa_borda"],
                border_width=1,
                corner_radius=15,
            )
            linha.grid(
                row=1 + indice // colunas,
                column=indice % colunas,
                sticky="nsew",
                padx=5,
                pady=5,
            )
            linha.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(
                linha,
                text=item["icone"],
                font=("Segoe UI Emoji", 20),
                fg_color=self.CORES["rosa_claro"],
                corner_radius=11,
                width=42,
                height=42,
            ).grid(row=0, column=0, padx=(12, 8), pady=(12, 7), sticky="nw")
            ctk.CTkLabel(
                linha,
                text=item["titulo"],
                font=("Segoe UI", 12, "bold"),
                text_color=self.CORES["texto"],
                anchor="w",
                wraplength=wrap_titulo,
                justify="left",
            ).grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=(13, 5))
            ctk.CTkLabel(
                linha,
                text=item["resumo"],
                font=("Segoe UI", 10),
                text_color=self.CORES["texto_sutil"],
                anchor="w",
                wraplength=wrap_resumo,
                justify="left",
            ).grid(row=1, column=0, columnspan=2, sticky="ew", padx=12)
            ctk.CTkButton(
                linha,
                text="Abrir conteúdo  ›",
                height=32,
                corner_radius=9,
                fg_color=self.CORES["rosa_claro"],
                text_color=self.CORES["rosa_escuro"],
                hover_color="#f8e1e9",
                font=("Segoe UI", 10, "bold"),
                command=lambda i=item: self.abrir_item_caderneta(i),
            ).grid(row=2, column=0, columnspan=2, sticky="ew", padx=12, pady=12)

    def abrir_item_caderneta(self, item):
        """Mostra o conteúdo de um item da caderneta, com botão para voltar à lista"""
        self.limpar_painel()

        self.mostrar_aviso_caderneta()

        cabecalho = ctk.CTkFrame(self.painel_conteudo, fg_color="transparent")
        cabecalho.pack(fill="x", padx=30, pady=(24, 12))
        ctk.CTkButton(
            cabecalho,
            text="← Voltar",
            width=88,
            height=34,
            corner_radius=10,
            fg_color=self.CORES["rosa_claro"],
            text_color=self.CORES["rosa_escuro"],
            hover_color="#f8e1e9",
            command=self.voltar_caderneta,
        ).pack(side="left")
        ctk.CTkLabel(
            cabecalho,
            text=f'{item["icone"]} {item["titulo"]}',
            font=("Segoe UI", 19, "bold"),
            text_color=self.CORES["texto"],
        ).pack(side="left", padx=15)

        conteudo = ctk.CTkScrollableFrame(
            self.painel_conteudo,
            fg_color=self.CORES["superficie"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=16,
        )
        conteudo.pack(fill="both", expand=True, padx=30, pady=(0, 12))

        for titulo_secao, linhas in item["secoes"]:
            cartao_secao = ctk.CTkFrame(
                conteudo,
                fg_color=self.CORES["rosa_claro"],
                border_color=self.CORES["rosa_borda"],
                border_width=1,
                corner_radius=13,
            )
            cartao_secao.pack(fill="x", padx=12, pady=(12, 4))
            ctk.CTkLabel(
                cartao_secao,
                text=titulo_secao,
                font=("Segoe UI", 13, "bold"),
                text_color=self.CORES["rosa_escuro"],
                anchor="w",
            ).pack(fill="x", padx=14, pady=(12, 6))
            for linha in linhas:
                ctk.CTkLabel(
                    cartao_secao,
                    text=f"•  {linha}",
                    font=("Segoe UI", 12),
                    text_color=self.CORES["texto"],
                    anchor="w",
                    justify="left",
                    wraplength=self.largura_conteudo(90),
                ).pack(fill="x", padx=15, pady=4)
            ctk.CTkFrame(
                cartao_secao,
                height=4,
                fg_color="transparent",
            ).pack()

        ctk.CTkLabel(
            self.painel_conteudo,
            text="Conteúdo educativo geral; não substitui a orientação do seu pré-natalista.",
            font=("Segoe UI", 10),
            text_color=self.CORES["texto_sutil"],
        ).pack(pady=(0, 14))

    def voltar_caderneta(self):
        self.limpar_painel()
        self.carregar_caderneta()

    def mostrar_aviso_caderneta(self):
        aviso = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color=self.CORES["rosa_claro"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=12,
        )
        aviso.pack(fill="x", padx=30, pady=(0, 14))
        ctk.CTkLabel(
            aviso,
            text="CONTEÚDO EDUCATIVO GERAL",
            font=("Segoe UI", 10, "bold"),
            text_color=self.CORES["rosa_escuro"],
            anchor="w",
        ).pack(fill="x", padx=15, pady=(10, 2))
        ctk.CTkLabel(
            aviso,
            text=(
                "Estas informações não são consultas, exames ou dados "
                "pessoais da sua gestação."
            ),
            font=("Segoe UI", 11),
            text_color=self.CORES["texto_sutil"],
            anchor="w",
            wraplength=self.largura_conteudo(60),
        ).pack(fill="x", padx=15, pady=(0, 10))

    # --- ABA 2: CHAT ASSISTENTE IA ---
    def carregar_assistente_ia(self):
        self.criar_cabecalho_pagina(
            "Assistente IA",
            "Respostas automáticas com conteúdo informativo predefinido; "
            "este recurso não se conecta a um serviço externo de IA.",
        )

        aviso = ctk.CTkLabel(
            self.painel_conteudo,
            text=(
                "Guia automatizado com informações gerais; não substitui "
                "avaliação médica. Em caso de urgência, procure atendimento "
                "imediatamente ou ligue 192 (SAMU)."
            ),
            fg_color="#fff8ed",
            text_color="#805b13",
            corner_radius=12,
            font=("Segoe UI", 11),
            justify="left",
            anchor="w",
            wraplength=self.largura_conteudo(60),
        )
        aviso.pack(fill="x", padx=30, pady=(0, 14), ipady=10, ipadx=14)

        cartao_chat = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color=self.CORES["superficie"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=17,
        )
        cartao_chat.pack(fill="both", expand=True, padx=30, pady=(0, 14))
        ctk.CTkLabel(
            cartao_chat,
            text="Conversa",
            font=("Segoe UI", 13, "bold"),
            text_color=self.CORES["texto"],
            anchor="w",
        ).pack(fill="x", padx=16, pady=(13, 5))
        self.caixa_chat = ctk.CTkTextbox(
            cartao_chat,
            fg_color="#fbf9fb",
            border_color="#f0e5ea",
            border_width=1,
            corner_radius=12,
            font=("Segoe UI", 12),
            text_color=self.CORES["texto"],
        )
        self.caixa_chat.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.caixa_chat.tag_config(
            "assistente_titulo",
            foreground=self.CORES["rosa_escuro"],
            lmargin1=14,
            lmargin2=14,
            rmargin=90,
            spacing1=10,
        )
        self.caixa_chat.tag_config(
            "assistente_mensagem",
            foreground=self.CORES["texto"],
            background="#f4edf1",
            lmargin1=14,
            lmargin2=14,
            rmargin=90,
            spacing3=10,
        )
        self.caixa_chat.tag_config(
            "gestante_titulo",
            foreground=self.CORES["rosa_escuro"],
            justify="right",
            lmargin1=90,
            lmargin2=90,
            rmargin=14,
            spacing1=10,
        )
        self.caixa_chat.tag_config(
            "gestante_mensagem",
            foreground=self.CORES["texto"],
            background="#fbe8ef",
            justify="right",
            lmargin1=90,
            lmargin2=90,
            rmargin=14,
            spacing3=10,
        )
        self.adicionar_mensagem_chat(
            "Assistente Farmar Baby",
            "Olá! Posso compartilhar informações gerais sobre a gestação. "
            "Como posso ajudar?",
            "assistente",
        )
        self.caixa_chat.configure(state="disabled")

        area_sugestoes = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color="transparent",
        )
        area_sugestoes.pack(fill="x", padx=30)
        ctk.CTkLabel(
            area_sugestoes,
            text="Perguntas rápidas",
            font=("Segoe UI", 10, "bold"),
            text_color=self.CORES["texto_sutil"],
        ).pack(anchor="w", pady=(0, 5))
        botoes_sugestoes = ctk.CTkFrame(
            area_sugestoes,
            fg_color="transparent",
        )
        botoes_sugestoes.pack(fill="x")
        for indice, pergunta in enumerate(self.PERGUNTAS_RAPIDAS):
            ctk.CTkButton(
                botoes_sugestoes,
                text=pergunta,
                fg_color=self.CORES["rosa_claro"],
                text_color=self.CORES["rosa_escuro"],
                hover_color="#f8e1e9",
                border_width=1,
                border_color=self.CORES["rosa_borda"],
                corner_radius=10,
                height=34,
                font=("Segoe UI", 10),
                command=lambda p=pergunta: self.enviar_mensagem(p),
            ).grid(
                row=indice // 2,
                column=indice % 2,
                sticky="ew",
                padx=3,
                pady=3,
            )
        botoes_sugestoes.columnconfigure(0, weight=1)
        botoes_sugestoes.columnconfigure(1, weight=1)

        barra_envio = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color=self.CORES["superficie"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=14,
        )
        barra_envio.pack(fill="x", padx=30, pady=(10, 22))

        self.campo_texto = ctk.CTkEntry(
            barra_envio,
            placeholder_text="Digite sua dúvida sobre a gestação...",
            fg_color="#fbf9fb",
            border_color="#f0e5ea",
            corner_radius=10,
            height=38,
            font=("Segoe UI", 11),
        )
        self.campo_texto.pack(
            side="left",
            fill="x",
            expand=True,
            padx=(12, 8),
            pady=10,
        )
        self.campo_texto.bind("<Return>", lambda event: self.enviar_mensagem())

        btn_enviar = ctk.CTkButton(
            barra_envio,
            text="Enviar",
            width=88,
            height=38,
            corner_radius=10,
            fg_color=self.CORES["rosa"],
            hover_color=self.CORES["rosa_escuro"],
            font=("Segoe UI", 11, "bold"),
            command=self.enviar_mensagem,
        )
        btn_enviar.pack(side="right", padx=(0, 12), pady=10)

    def gerar_resposta(self, mensagem):
        """Procura uma palavra-chave na mensagem e devolve a resposta pronta"""
        texto = mensagem.lower()
        for palavra_chave, resposta in self.RESPOSTAS.items():
            if palavra_chave in texto:
                return resposta
        return self.RESPOSTA_PADRAO

    def enviar_mensagem(self, texto=None):
        # Se veio de um botão de sugestão usa o texto dele, senão lê o campo
        if texto is None:
            mensagem_usuario = self.campo_texto.get().strip()
        else:
            mensagem_usuario = texto
        if not mensagem_usuario:
            return

        self.adicionar_mensagem_chat("Você", mensagem_usuario, "gestante")
        self.adicionar_mensagem_chat(
            "Assistente Farmar Baby",
            self.gerar_resposta(mensagem_usuario),
            "assistente",
        )
        self.campo_texto.delete(0, "end")

    def adicionar_mensagem_chat(self, remetente, mensagem, tipo):
        """Insere uma mensagem com estilo próprio para cada participante."""
        self.caixa_chat.configure(state="normal")
        self.caixa_chat.insert(
            "end",
            f"{remetente}\n",
            f"{tipo}_titulo",
        )
        self.caixa_chat.insert(
            "end",
            f"{mensagem}\n\n",
            f"{tipo}_mensagem",
        )
        self.caixa_chat.configure(state="disabled")
        self.caixa_chat.see("end")

    # --- ABA 3: MONITORAMENTO DE SINAIS VITAIS ---
    def criar_bloco_vital(self, pai, linha, coluna, titulo, valor, estado):
        """Cria um cartão de medição com título, valor e contexto."""
        colunas = 4 if self.master.winfo_width() >= 1500 else 2
        largura_texto = max(
            min(self.largura_conteudo(44) // colunas - 30, 250),
            120,
        )
        bloco = ctk.CTkFrame(
            pai,
            fg_color=self.CORES["superficie"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=15,
        )
        bloco.grid(row=linha, column=coluna, padx=8, pady=5, sticky="nsew")
        ctk.CTkLabel(
            bloco,
            text=titulo,
            font=("Segoe UI", 10, "bold"),
            text_color=self.CORES["texto_sutil"],
            wraplength=largura_texto,
        ).pack(fill="x", padx=14, pady=(12, 3))
        ctk.CTkLabel(
            bloco,
            text=valor,
            font=("Segoe UI", 21, "bold"),
            text_color=self.CORES["rosa_escuro"],
            wraplength=largura_texto,
        ).pack(anchor="w", padx=14)
        ctk.CTkLabel(
            bloco,
            text=estado,
            font=("Segoe UI", 9),
            text_color=self.CORES["texto_sutil"],
            wraplength=largura_texto,
        ).pack(anchor="w", padx=14, pady=(2, 12))

    def carregar_monitoramento(self):
        registro = self.registros_clinicos[-1] if self.registros_clinicos else None
        self.criar_cabecalho_pagina(
            "Monitoramento",
            (
                "Sinais vitais registrados manualmente e armazenados no MySQL."
                if registro
                else "Os cartões e o histórico serão preenchidos após o primeiro "
                "registro real."
            ),
        )
        self.mostrar_aviso_demonstracao()

        painel_grid = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color="transparent",
        )
        painel_grid.pack(fill="x", padx=22)
        colunas = 4 if self.master.winfo_width() >= 1500 else 2
        for coluna in range(colunas):
            painel_grid.columnconfigure(coluna, weight=1)

        vitais = (
            (
                "💓 Frequência cardíaca",
                f'{registro["bpm"]} BPM' if registro else "—",
                "Valor registrado manualmente" if registro else "Sem registro real",
            ),
            (
                "🩺 Pressão arterial",
                (
                    f'{registro["pa_sistolica"]}/'
                    f'{registro["pa_diastolica"]} mmHg'
                    if registro
                    else "—"
                ),
                "Valor registrado manualmente" if registro else "Sem registro real",
            ),
            (
                "🫁 Saturação de oxigênio",
                f'{registro["spo2"]}%'
                if registro
                else "—",
                "Valor registrado manualmente" if registro else "Sem registro real",
            ),
            (
                "🌡️ Temperatura",
                f'{str(registro["temperatura"]).replace(".", ",")} °C'
                if registro
                else "—",
                "Valor registrado manualmente" if registro else "Sem registro real",
            ),
        )
        for indice, (titulo, valor, estado) in enumerate(vitais):
            self.criar_bloco_vital(
                painel_grid,
                indice // colunas,
                indice % colunas,
                titulo,
                valor,
                estado,
            )

        card_grafico = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color=self.CORES["superficie"],
            border_color=self.CORES["rosa_borda"],
            border_width=1,
            corner_radius=16,
        )
        card_grafico.pack(fill="both", expand=True, padx=30, pady=(8, 20))
        ctk.CTkLabel(
            card_grafico,
            text="Histórico de pressão arterial",
            font=("Segoe UI", 13, "bold"),
            text_color=self.CORES["texto"],
            anchor="w",
        ).pack(fill="x", padx=17, pady=(13, 0))
        ctk.CTkLabel(
            card_grafico,
            text=(
                "Pressões sistólica e diastólica dos últimos registros reais."
            ),
            font=("Segoe UI", 10),
            text_color=self.CORES["texto_sutil"],
            anchor="w",
        ).pack(fill="x", padx=17, pady=(2, 0))

        canvas = tk.Canvas(
            card_grafico,
            bg=self.CORES["superficie"],
            highlightthickness=0,
            height=150,
        )
        canvas.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        historico = self.registros_clinicos[-7:]
        canvas.bind(
            "<Configure>",
            lambda event: self.desenhar_grafico(canvas, historico),
        )

    def desenhar_grafico(self, canvas, historico):
        """Desenha as curvas reais de pressão sistólica e diastólica."""
        canvas.delete("all")
        largura = canvas.winfo_width()
        altura = canvas.winfo_height()
        if largura < 120 or altura < 80:
            return

        if not historico:
            canvas.create_text(
                largura / 2,
                altura / 2,
                text="Registre sinais vitais para visualizar o histórico.",
                fill=self.CORES["texto_sutil"],
                font=("Segoe UI", 10),
                width=max(largura - 40, 100),
            )
            return

        margem_esq, margem_dir, margem_topo, margem_base = 48, 22, 25, 30
        area_larg = largura - margem_esq - margem_dir
        area_alt = altura - margem_topo - margem_base
        valores = [
            valor
            for item in historico
            for valor in (item["pa_sistolica"], item["pa_diastolica"])
        ]
        minimo = min(valores) - 10
        maximo = max(valores) + 10

        for i in range(4):
            y = margem_topo + area_alt * i / 3
            valor = maximo - (maximo - minimo) * i / 3
            canvas.create_line(
                margem_esq,
                y,
                largura - margem_dir,
                y,
                fill=self.CORES["grade"],
                dash=(2, 4),
            )
            canvas.create_text(
                margem_esq - 8,
                y,
                text=f"{valor:.0f}",
                anchor="e",
                fill=self.CORES["texto_sutil"],
                font=("Segoe UI", 8),
            )

        pontos_sistolica = []
        pontos_diastolica = []
        total = len(historico)
        dias = []
        for indice, item in enumerate(historico):
            data_hora = item.get("data_hora")
            if isinstance(data_hora, datetime):
                dia = data_hora.strftime("%d/%m")
            elif isinstance(data_hora, date):
                dia = data_hora.strftime("%d/%m")
            else:
                try:
                    dia = datetime.fromisoformat(
                        str(data_hora)
                    ).strftime("%d/%m")
                except ValueError:
                    dia = "—"
            dias.append(dia)
            x = margem_esq + area_larg * indice / max(total - 1, 1)
            y_sistolica = margem_topo + area_alt * (
                maximo - item["pa_sistolica"]
            ) / (maximo - minimo)
            y_diastolica = margem_topo + area_alt * (
                maximo - item["pa_diastolica"]
            ) / (maximo - minimo)
            pontos_sistolica.append((x, y_sistolica))
            pontos_diastolica.append((x, y_diastolica))

        for cor, pontos, legenda, posicao in (
            (self.CORES["rosa"], pontos_sistolica, "Sistólica", 100),
            ("#6b8eb0", pontos_diastolica, "Diastólica", 205),
        ):
            canvas.create_line(
                posicao,
                12,
                posicao + 18,
                12,
                fill=cor,
                width=3,
            )
            canvas.create_text(
                posicao + 23,
                12,
                text=legenda,
                anchor="w",
                fill=self.CORES["texto_sutil"],
                font=("Segoe UI", 8),
            )
            coordenadas = [
                coordenada
                for ponto in pontos
                for coordenada in ponto
            ]
            if len(pontos) > 1:
                canvas.create_line(
                    *coordenadas,
                    fill=cor,
                    width=2,
                    smooth=True,
                    capstyle=tk.ROUND,
                    joinstyle=tk.ROUND,
                )
            for x, y in pontos:
                canvas.create_oval(
                    x - 3,
                    y - 3,
                    x + 3,
                    y + 3,
                    fill=cor,
                    outline=cor,
                )

        for indice, dia in enumerate(dias):
            x = margem_esq + area_larg * indice / max(total - 1, 1)
            canvas.create_text(
                x,
                altura - margem_base / 2,
                text=dia,
                fill=self.CORES["texto_sutil"],
                font=("Segoe UI", 8),
            )
 