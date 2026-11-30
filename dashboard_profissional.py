import logging
from datetime import date, datetime

import customtkinter as ctk
from tkinter import messagebox
import mysql.connector

from config_database import DatabaseConnectionError
from repositorio_clinico import ErroPersistenciaClinica, RepositorioClinico
from ui_components import IconEntry, Sidebar, aplicar_mascara_digitos


class TelaDashboardProfissional:
    logger = logging.getLogger(__name__)

    COR_MENU = "#f8eaf0"
    COR_MENU_HOVER = "#fbe7ef"
    COR_ATIVO = "#d7658a"
    COR_TEXTO_MENU = "#624b57"
    COR_FUNDO = "#f7fafc"
    COR_CARD = "white"
    COR_BORDA = "#e2e8f0"
    COR_TITULO = "#284b67"
    COR_TEXTO = "#4a5568"
    COR_ALERTA = "#c53030"
    COR_ALERTA_FUNDO = "#fff5f5"
    COR_OK = "#2f855a"
    COR_OK_FUNDO = "#f0fff4"
    COR_SEM_DADOS = "#718096"
    COR_SEM_DADOS_FUNDO = "#edf2f7"
    def __init__(self, master, usuario=None):
        self.master = master
        self.usuario = usuario
        self.prioridade_selecionada = "Todas"
        self.repositorio = RepositorioClinico()
        self.PACIENTES = []
        self.consultas = []
        self.alertas = []
        self.locais = []
        self.erro_dados = None
        self.carregar_dados_mysql()
        self.preparar_pacientes()

        # Container principal
        self.container_geral = ctk.CTkFrame(
            self.master,
            fg_color=self.COR_FUNDO,
            corner_radius=0,
        )
        self.container_geral.pack(fill="both", expand=True)

        nome_usuario = (
            self.usuario.get("nome", "Profissional")
            if isinstance(self.usuario, dict)
            else "Profissional"
        )
        itens_menu = (
            (
                "pacientes",
                "Pacientes",
                "users",
                lambda: self.mudar_aba("pacientes"),
            ),
            (
                "alertas",
                "Alertas",
                "exclamation-triangle",
                lambda: self.mudar_aba("alertas"),
            ),
            (
                "agenda",
                "Agenda do Dia",
                "calendar-check",
                lambda: self.mudar_aba("agenda"),
            ),
        )
        self.sidebar = Sidebar(
            self.container_geral,
            nome_usuario=nome_usuario,
            perfil="Profissional",
            itens=itens_menu,
            comando_sair=self.master.abrir_login,
            accent_color=self.COR_ATIVO,
            hover_color=self.COR_MENU_HOVER,
        )
        self.sidebar.pack(side="left", fill="y")
        self.menu_lateral = self.sidebar
        self.btn_pacientes = self.sidebar.buttons["pacientes"]
        self.btn_alertas = self.sidebar.buttons["alertas"]
        self.btn_agenda = self.sidebar.buttons["agenda"]
        self.btn_sair = self.sidebar.btn_sair

        # 2. PAINEL DE CONTEÚDO
        self.painel_conteudo = ctk.CTkFrame(
            self.container_geral,
            fg_color=self.COR_FUNDO,
            corner_radius=0,
        )
        self.painel_conteudo.pack(
            side="right",
            fill="both",
            expand=True,
        )

        self.mudar_aba("pacientes")

    def id_profissional(self):
        if not isinstance(self.usuario, dict):
            return None
        profissional_id = self.usuario.get("id")
        return (
            profissional_id
            if isinstance(profissional_id, int) and profissional_id > 0
            else None
        )

    def carregar_dados_mysql(self):
        profissional_id = self.id_profissional()
        if profissional_id is None:
            return
        try:
            self.PACIENTES = self.repositorio.listar_pacientes_profissional(
                profissional_id
            )
            self.consultas = self.repositorio.listar_consultas_profissional(
                profissional_id
            )
            self.alertas = self.repositorio.listar_alertas_profissional(
                profissional_id
            )
            self.locais = self.repositorio.listar_locais()
            self.erro_dados = None
        except (DatabaseConnectionError, mysql.connector.Error) as erro:
            self.logger.error(
                "Falha ao carregar painel profissional: tipo=%s mysql_errno=%s "
                "sqlstate=%s",
                type(erro).__name__,
                getattr(erro, "errno", None),
                getattr(erro, "sqlstate", None),
            )
            self.erro_dados = (
                "Não foi possível carregar os dados do MySQL. "
                "Verifique a conexão e tente novamente."
            )
            self.PACIENTES = []
            self.consultas = []
            self.alertas = []
            self.locais = []

    @staticmethod
    def formatar_data(data_iso):
        if isinstance(data_iso, datetime):
            return data_iso.strftime("%d/%m/%Y")
        if isinstance(data_iso, date):
            return data_iso.strftime("%d/%m/%Y")
        if data_iso is None:
            return "Não agendada"
        try:
            return datetime.strptime(
                str(data_iso)[:10],
                "%Y-%m-%d",
            ).strftime("%d/%m/%Y")
        except ValueError:
            return str(data_iso)

    @staticmethod
    def formatar_data_hora(valor):
        if isinstance(valor, datetime):
            return valor.strftime("%d/%m/%Y às %H:%M")
        if isinstance(valor, date):
            return valor.strftime("%d/%m/%Y")
        if valor is None:
            return "Data não informada"
        try:
            return datetime.fromisoformat(str(valor)).strftime(
                "%d/%m/%Y às %H:%M"
            )
        except ValueError:
            return str(valor)

    def preparar_pacientes(self):
        """Relaciona pacientes a alertas persistidos, sem inferência clínica."""
        alertas_por_paciente = {}
        for alerta in self.alertas:
            alertas_por_paciente.setdefault(
                alerta["paciente_id"],
                [],
            ).append(alerta.get("descricao", "Alerta sem descrição"))
        for paciente in self.PACIENTES:
            motivos = alertas_por_paciente.get(paciente["id"], [])
            tem_sinais = paciente.get("sinais_registrados_em") is not None
            paciente["status"] = (
                "Alerta ativo"
                if motivos
                else "Sem alerta registrado"
                if tem_sinais
                else "Sem dados clínicos"
            )
            paciente["motivo"] = "; ".join(motivos)

    @staticmethod
    def texto_semanas(paciente):
        return (
            "Gestação cadastrada"
            if paciente.get("gestacao_id") is not None
            else "Sem dados de gestação"
        )

    @staticmethod
    def texto_consulta(paciente):
        return TelaDashboardProfissional.formatar_data(
            paciente.get("proxima_consulta")
        )

    # --- NAVEGAÇÃO ---
    def criar_botao_menu(self, texto, nome_aba):
        """Mantém compatibilidade com chamadas antigas de criação de navegação."""
        return self.sidebar.buttons[nome_aba]

    def limpar_painel(self):
        for componente in self.painel_conteudo.winfo_children():
            componente.destroy()

    def mudar_aba(self, nome_aba):
        self.limpar_painel()

        self.sidebar.set_active(nome_aba)

        if nome_aba == "pacientes":
            self.carregar_pacientes()
        elif nome_aba == "alertas":
            self.carregar_alertas()
        elif nome_aba == "agenda":
            self.carregar_agenda()

    # --- COMPONENTES REUTILIZÁVEIS ---
    def titulo_aba(self, titulo, subtitulo):
        ctk.CTkLabel(
            self.painel_conteudo,
            text=titulo,
            font=("Arial", 22, "bold"),
            text_color=self.COR_TITULO,
            anchor="w",
        ).pack(
            fill="x",
            padx=25,
            pady=(25, 0),
        )

        ctk.CTkLabel(
            self.painel_conteudo,
            text=subtitulo,
            font=("Arial", 12),
            text_color=self.COR_TEXTO,
            anchor="w",
        ).pack(
            fill="x",
            padx=25,
            pady=(0, 15),
        )

    def mostrar_aviso_demo(self):
        """Informa falhas e o limite de acesso definido pelos vínculos existentes."""
        if self.erro_dados is None and self.id_profissional() is not None:
            return

        texto = self.erro_dados or (
            "Entre em uma conta profissional para consultar registros autorizados."
        )
        ctk.CTkLabel(
            self.painel_conteudo,
            text=texto,
            fg_color="#fff8ed" if self.erro_dados else self.COR_SEM_DADOS_FUNDO,
            text_color=self.COR_ALERTA if self.erro_dados else self.COR_SEM_DADOS,
            corner_radius=8,
            font=("Arial", 11, "bold"),
            wraplength=850,
            padx=12,
            pady=9,
        ).pack(
            fill="x",
            padx=25,
            pady=(0, 12),
        )

    def criar_card(self, pai):
        return ctk.CTkFrame(
            pai,
            fg_color=self.COR_CARD,
            border_color=self.COR_BORDA,
            border_width=1,
            corner_radius=10,
        )

    def criar_selo_status(self, pai, status):
        """Selo para estado registrado, sem inferir normalidade clínica."""
        if status == "Alerta ativo":
            fundo, texto = (
                self.COR_ALERTA_FUNDO,
                self.COR_ALERTA,
            )
        else:
            fundo, texto = (
                self.COR_SEM_DADOS_FUNDO,
                self.COR_SEM_DADOS,
            )

        return ctk.CTkLabel(
            pai,
            text=status,
            width=90,
            height=24,
            corner_radius=12,
            fg_color=fundo,
            text_color=texto,
            font=("Arial", 11, "bold"),
        )

    # --- ABA 1: PACIENTES ---
    def carregar_pacientes(self):
        self.titulo_aba(
            "Pacientes",
            "Acompanhamento das gestantes sob seu cuidado",
        )
        self.mostrar_aviso_demo()

        total = len(self.PACIENTES)

        em_alerta = sum(
            1
            for paciente in self.PACIENTES
            if paciente["status"] == "Alerta ativo"
        )
        consultas_hoje = sum(
            1
            for consulta in self.consultas
            if consulta.get("situacao") == "agendado"
            and consulta.get("data_consulta") == date.today()
        )

        linha_resumo = ctk.CTkFrame(
            self.painel_conteudo,
            fg_color="transparent",
        )
        linha_resumo.pack(
            fill="x",
            padx=20,
            pady=(0, 10),
        )

        for coluna in range(3):
            linha_resumo.columnconfigure(coluna, weight=1)

        resumos = [
            ("Total de pacientes", total, self.COR_TITULO),
            ("Em alerta", em_alerta, self.COR_ALERTA),
            ("Consultas hoje", consultas_hoje, self.COR_ATIVO),
        ]

        for coluna, (rotulo, valor, cor) in enumerate(resumos):
            card = self.criar_card(linha_resumo)
            card.grid(
                row=0,
                column=coluna,
                padx=5,
                sticky="nsew",
            )

            ctk.CTkLabel(
                card,
                text=str(valor),
                font=("Arial", 26, "bold"),
                text_color=cor,
            ).pack(pady=(10, 0))

            ctk.CTkLabel(
                card,
                text=rotulo,
                font=("Arial", 11),
                text_color=self.COR_TEXTO,
            ).pack(pady=(0, 10))

        self.entrada_busca = IconEntry(
            self.painel_conteudo,
            icon="search",
            placeholder_text="Buscar paciente pelo nome...",
            height=46,
        )
        self.entrada_busca.pack(
            fill="x",
            padx=25,
            pady=(5, 10),
        )
        self.entrada_busca.bind(
            "<KeyRelease>",
            lambda event: self.desenhar_lista_pacientes(),
        )

        self.lista_pacientes = ctk.CTkScrollableFrame(
            self.painel_conteudo,
            fg_color="transparent",
        )
        self.lista_pacientes.pack(
            fill="both",
            expand=True,
            padx=20,
            pady=(0, 15),
        )

        self.desenhar_lista_pacientes()

    def desenhar_lista_pacientes(self):
        for componente in self.lista_pacientes.winfo_children():
            componente.destroy()

        filtro = self.entrada_busca.get().strip().casefold()

        encontrados = [
            paciente for paciente in self.PACIENTES
            if filtro in paciente["nome"].casefold()
        ]

        if not encontrados:
            ctk.CTkLabel(
                self.lista_pacientes,
                text=(
                    "Nenhuma paciente vinculada a este profissional."
                    if not self.PACIENTES and self.erro_dados is None
                    else "Nenhuma paciente encontrada."
                ),
                text_color=self.COR_TEXTO,
            ).pack(pady=20)
            return

        for paciente in encontrados:
            linha = self.criar_card(self.lista_pacientes)
            linha.pack(fill="x", pady=4)
            linha.columnconfigure(0, weight=1)

            ctk.CTkLabel(
                linha,
                text=paciente["nome"],
                font=("Arial", 13, "bold"),
                text_color=self.COR_TITULO,
                anchor="w",
            ).grid(
                row=0,
                column=0,
                sticky="w",
                padx=15,
                pady=(10, 0),
            )

            resumo = (
                f"{self.texto_semanas(paciente)} • "
                f"Consulta: {self.texto_consulta(paciente)}"
            )

            ctk.CTkLabel(
                linha,
                text=resumo,
                font=("Arial", 11),
                text_color=self.COR_TEXTO,
                anchor="w",
            ).grid(
                row=1,
                column=0,
                sticky="w",
                padx=15,
                pady=(0, 10),
            )

            self.criar_selo_status(
                linha,
                paciente["status"],
            ).grid(
                row=0,
                column=1,
                rowspan=2,
                padx=15,
            )
            ctk.CTkButton(
                linha,
                text="Detalhes",
                width=80,
                height=30,
                fg_color=self.COR_ATIVO,
                command=lambda p=paciente: self.abrir_detalhes_paciente(p),
            ).grid(
                row=0,
                column=2,
                rowspan=2,
                padx=(0, 12),
            )

    def abrir_detalhes_paciente(self, paciente):
        """Exibe dados MySQL somente da paciente vinculada ao profissional."""
        if not any(item.get("id") == paciente.get("id") for item in self.PACIENTES):
            messagebox.showerror(
                "Acesso não autorizado",
                "Os dados desta paciente não estão vinculados à sua conta.",
            )
            return

        janela = ctk.CTkToplevel(self.master)
        janela.title(f"Detalhes — {paciente.get('nome', 'Paciente')}")
        largura = max(360, min(620, janela.winfo_screenwidth() - 40))
        altura = max(420, min(600, janela.winfo_screenheight() - 70))
        janela.geometry(f"{largura}x{altura}")
        janela.minsize(min(largura, 380), min(altura, 420))
        janela.transient(self.master)
        janela.grab_set()

        detalhes = ctk.CTkScrollableFrame(
            janela,
            fg_color=self.COR_FUNDO,
            scrollbar_button_color="#e6c4d1",
            scrollbar_button_hover_color=self.COR_ATIVO,
        )
        detalhes.pack(fill="both", expand=True, padx=14, pady=14)
        ctk.CTkLabel(
            detalhes,
            text=paciente.get("nome", "Paciente"),
            font=("Segoe UI", 21, "bold"),
            text_color=self.COR_TITULO,
            anchor="w",
        ).pack(anchor="w", fill="x", padx=12, pady=(12, 14))

        for rotulo, chave in (
            ("E-mail", "email"),
            ("Telefone", "telefone"),
            ("Data de nascimento", "data_nasc"),
            ("Data provável do parto", "data_provavel_parto"),
        ):
            valor = paciente.get(chave)
            if chave in ("data_nasc", "data_provavel_parto"):
                valor = self.formatar_data(valor)
            ctk.CTkLabel(
                detalhes,
                text=f"{rotulo}: {valor or 'Não informado'}",
                font=("Segoe UI", 12),
                text_color=self.COR_TEXTO,
                anchor="w",
            ).pack(fill="x", padx=12, pady=4)

        registro = paciente.get("sinais_registrados_em")
        resumo = (
            "Últimos sinais vitais registrados no MySQL:\n"
            f'Frequência cardíaca: {paciente.get("bpm")} BPM\n'
            f'Pressão arterial: {paciente.get("pa_sis")}/'
            f'{paciente.get("pa_dia")} mmHg\n'
            f'Saturação: {paciente.get("spo2")}% • '
            f'Temperatura: {paciente.get("temp")} °C'
            if registro
            else "Nenhum sinal vital pessoal registrado no MySQL."
        )
        ctk.CTkLabel(
            detalhes,
            text=resumo,
            font=("Segoe UI", 12),
            text_color=self.COR_TEXTO,
            anchor="w",
            justify="left",
            wraplength=max(largura - 64, 280),
        ).pack(fill="x", padx=12, pady=(12, 8))

        observacoes = [
            consulta.get("observacoes", "").strip()
            for consulta in self.consultas
            if consulta.get("paciente_id") == paciente.get("id")
            and consulta.get("observacoes")
        ]
        ctk.CTkLabel(
            detalhes,
            text="Observações de consultas",
            font=("Segoe UI", 13, "bold"),
            text_color=self.COR_TITULO,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(12, 4))
        ctk.CTkLabel(
            detalhes,
            text="\n\n".join(observacoes)
            if observacoes
            else "Nenhuma observação foi registrada em consulta.",
            font=("Segoe UI", 11),
            text_color=self.COR_TEXTO,
            anchor="w",
            justify="left",
            wraplength=max(largura - 64, 280),
        ).pack(fill="x", padx=12, pady=(0, 14))
        return janela

    # --- ABA 2: ALERTAS ---
    def carregar_alertas(self):
        self.titulo_aba(
            "Alertas",
            "Alertas registrados no MySQL para pacientes vinculadas a esta conta.",
        )
        self.mostrar_aviso_demo()

        opcoes_prioridade = ["Todas", "Alta", "Média", "Baixa"]
        self.filtro_prioridade = ctk.StringVar(
            value=self.prioridade_selecionada
        )
        self.seletor_filtro_prioridade = ctk.CTkOptionMenu(
            self.painel_conteudo,
            values=opcoes_prioridade,
            variable=self.filtro_prioridade,
            command=self.selecionar_prioridade,
            fg_color=self.COR_ATIVO,
            button_color=self.COR_ATIVO,
        )
        self.seletor_filtro_prioridade.pack(
            anchor="e", padx=25, pady=(0, 8)
        )

        nomes_prioridade = {
            "alta": "Alta",
            "media": "Média",
            "baixa": "Baixa",
        }
        alertas = [
            alerta for alerta in self.alertas
            if (
                self.filtro_prioridade.get() == "Todas"
                or nomes_prioridade.get(
                    str(alerta.get("gravidade", "")).strip().lower(),
                    "Não classificada",
                )
                == self.filtro_prioridade.get()
            )
        ]

        lista = ctk.CTkScrollableFrame(
            self.painel_conteudo,
            fg_color="transparent",
        )
        lista.pack(
            fill="both",
            expand=True,
            padx=20,
            pady=(0, 15),
        )

        if not alertas:
            ctk.CTkLabel(
                lista,
                text=(
                    "Nenhum alerta ativo corresponde ao filtro selecionado."
                ),
                text_color=self.COR_TEXTO,
                font=("Arial", 14),
                wraplength=800,
            ).pack(pady=30)
            return

        for alerta in alertas:
            card = ctk.CTkFrame(
                lista,
                fg_color=self.COR_ALERTA_FUNDO,
                border_color=self.COR_ALERTA,
                border_width=1,
                corner_radius=10,
            )
            card.pack(fill="x", pady=5)

            ctk.CTkLabel(
                card,
                text=(
                    f'⚠️ {alerta["paciente"]} • '
                    f'{nomes_prioridade.get(str(alerta.get("gravidade", "")).strip().lower(), "Não classificada")}'
                ),
                font=("Segoe UI", 14, "bold"),
                text_color=self.COR_ALERTA,
                anchor="w",
            ).pack(
                fill="x",
                padx=15,
                pady=(12, 2),
            )

            ctk.CTkLabel(
                card,
                text=(
                    f'{alerta.get("tipo_alerta", "Alerta")}: '
                    f'{alerta.get("descricao", "Sem descrição")}'
                ),
                font=("Segoe UI", 12),
                text_color=self.COR_TEXTO,
                anchor="w",
                wraplength=850,
            ).pack(fill="x", padx=15)

            ctk.CTkLabel(
                card,
                text=f'Registrado em {self.formatar_data_hora(alerta.get("data_hora"))}',
                font=("Segoe UI", 11),
                text_color=self.COR_TEXTO,
                anchor="w",
            ).pack(
                fill="x",
                padx=15,
                pady=(2, 12),
            )

            ctk.CTkButton(
                card,
                text="Marcar como resolvido",
                width=150,
                height=30,
                fg_color=self.COR_OK,
                hover_color="#276749",
                command=lambda alerta_id=alerta["id"]: self.resolver_alerta(
                    alerta_id
                ),
            ).pack(anchor="e", padx=15, pady=(0, 12))

    def resolver_alerta(self, alerta_id):
        profissional_id = self.id_profissional()
        if profissional_id is None:
            messagebox.showerror(
                "Conta profissional necessária",
                "Entre em uma conta profissional para atualizar alertas.",
            )
            return
        try:
            self.repositorio.resolver_alerta_profissional(
                alerta_id,
                profissional_id,
            )
        except ErroPersistenciaClinica as erro:
            messagebox.showerror(
                "Falha ao resolver alerta",
                str(erro),
            )
            return
        except (DatabaseConnectionError, mysql.connector.Error) as erro:
            self.logger.error(
                "Falha ao resolver alerta: tipo=%s mysql_errno=%s sqlstate=%s",
                type(erro).__name__,
                getattr(erro, "errno", None),
                getattr(erro, "sqlstate", None),
            )
            messagebox.showerror(
                "Falha ao resolver alerta",
                "Não foi possível atualizar o alerta no MySQL. Tente novamente.",
            )
            return
        self.carregar_dados_mysql()
        self.preparar_pacientes()
        self.mudar_aba("alertas")

    def selecionar_prioridade(self, prioridade):
        self.prioridade_selecionada = prioridade
        self.mudar_aba("alertas")

    # --- ABA 3: AGENDA DO DIA ---
    def carregar_agenda(self):
        self.titulo_aba(
            "Agenda",
            "Consultas armazenadas no MySQL e vinculadas ao seu perfil.",
        )
        self.mostrar_aviso_demo()

        pacientes_com_gestacao = [
            paciente for paciente in self.PACIENTES
            if paciente.get("gestacao_id") is not None
        ]
        opcoes = {
            (
                f'{paciente["nome"]} • {paciente.get("email", "")} '
                f'(# {paciente["id"]})'
            ): paciente
            for paciente in pacientes_com_gestacao
        }
        self.opcoes_paciente = opcoes
        locais = {
            (
                f'{local["cidade"]} — {local["municipio"]}, '
                f'{local["bairro"]} • {local["endereco"]} '
                f'(# {local["id"]})'
            ): local
            for local in self.locais
        }
        self.opcoes_local = locais

        formulario = self.criar_card(self.painel_conteudo)
        formulario.pack(fill="x", padx=25, pady=(0, 10))
        ctk.CTkLabel(
            formulario,
            text="Agendar retorno",
            font=("Segoe UI", 14, "bold"),
            text_color=self.COR_TITULO,
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(12, 4))
        ctk.CTkLabel(
            formulario,
            text=(
                "Disponível para pacientes com vínculo prévio e gestação "
                "cadastrada. O status é salvo como “agendado”."
            ),
            font=("Segoe UI", 10),
            text_color=self.COR_TEXTO,
            anchor="w",
            wraplength=800,
        ).grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 4))

        self.paciente_consulta = ctk.StringVar(
            value=next(iter(opcoes), "Nenhuma paciente vinculada")
        )
        self.seletor_paciente = ctk.CTkOptionMenu(
            formulario,
            values=list(opcoes) or ["Nenhuma paciente cadastrada"],
            variable=self.paciente_consulta,
            fg_color=self.COR_ATIVO,
            button_color=self.COR_ATIVO,
        )
        self.seletor_paciente.grid(
            row=2, column=0, columnspan=2, padx=10, pady=6, sticky="ew"
        )
        if not opcoes:
            self.seletor_paciente.configure(state="disabled")

        self.local_consulta = ctk.StringVar(
            value=next(iter(locais), "Nenhum local cadastrado")
        )
        self.seletor_local = ctk.CTkOptionMenu(
            formulario,
            values=list(locais) or ["Nenhum local cadastrado"],
            variable=self.local_consulta,
            fg_color=self.COR_ATIVO,
            button_color=self.COR_ATIVO,
        )
        self.seletor_local.grid(
            row=3, column=0, columnspan=2, padx=10, pady=6, sticky="ew"
        )
        if not locais:
            self.seletor_local.configure(state="disabled")

        self.campo_data_consulta = ctk.CTkEntry(
            formulario,
            placeholder_text="Data (DD/MM/AAAA)",
        )
        self.campo_data_consulta.bind(
            "<KeyRelease>",
            lambda event: aplicar_mascara_digitos(
                event, self.campo_data_consulta, (2, 2, 4)
            ),
        )
        self.campo_data_consulta.grid(
            row=4, column=0, padx=10, pady=6, sticky="ew"
        )
        self.campo_horario_consulta = ctk.CTkEntry(
            formulario,
            placeholder_text="Horário (HH:MM)",
        )
        self.campo_horario_consulta.bind(
            "<KeyRelease>",
            lambda event: aplicar_mascara_digitos(
                event,
                self.campo_horario_consulta,
                (2, 2),
                separador=":",
            ),
        )
        self.campo_horario_consulta.grid(
            row=4, column=1, padx=10, pady=6, sticky="ew"
        )
        self.botao_agendar = ctk.CTkButton(
            formulario,
            text="Agendar",
            fg_color=self.COR_ATIVO,
            command=lambda: self.agendar_consulta(opcoes, locais),
        )
        self.botao_agendar.grid(
            row=5, column=0, columnspan=2, padx=10, pady=(4, 12)
        )
        for coluna in range(2):
            formulario.columnconfigure(coluna, weight=1)

        lista = ctk.CTkScrollableFrame(
            self.painel_conteudo,
            fg_color="transparent",
        )
        lista.pack(fill="both", expand=True, padx=20, pady=(0, 15))

        if not self.consultas:
            ctk.CTkLabel(
                lista,
                text="Nenhuma consulta registrada para este profissional.",
                text_color=self.COR_TEXTO,
            ).pack(pady=24)
            return

        for consulta in self.consultas:
            card = self.criar_card(lista)
            card.pack(fill="x", pady=5)
            card.columnconfigure(0, weight=1)
            horario = consulta.get("horario")
            texto = (
                f'{self.formatar_data(consulta.get("data_consulta"))}'
                + (f" às {horario}" if horario else "")
                + f' • {consulta["paciente"]}'
                + (
                    " • Agendada"
                    if consulta.get("situacao") == "agendado"
                    else " • Não agendada"
                )
            )
            local = " • ".join(
                str(consulta.get(campo))
                for campo in ("endereco", "bairro", "municipio", "cidade")
                if consulta.get(campo)
            )
            if local:
                texto += f"\n{local}"
            if consulta.get("observacoes"):
                texto += f'\n{consulta["observacoes"]}'
            ctk.CTkLabel(
                card,
                text=texto,
                font=("Segoe UI", 12),
                text_color=self.COR_TEXTO,
                anchor="w",
                justify="left",
            ).grid(row=0, column=0, sticky="w", padx=14, pady=12)

    def agendar_consulta(self, opcoes, locais):
        selecao = self.paciente_consulta.get()
        paciente = opcoes.get(selecao)
        if not paciente:
            messagebox.showerror(
                "Paciente necessária",
                "Selecione uma paciente vinculada e com gestação cadastrada.",
            )
            return
        local = locais.get(self.local_consulta.get())
        if local is None:
            messagebox.showerror(
                "Local necessário",
                "Selecione um local de atendimento cadastrado no MySQL.",
            )
            return
        try:
            data = datetime.strptime(
                self.campo_data_consulta.get().strip(), "%d/%m/%Y"
            ).date()
            horario = self.campo_horario_consulta.get().strip()
            datetime.strptime(horario, "%H:%M")
            if data < date.today():
                raise ValueError("A data da consulta não pode estar no passado.")
        except ValueError:
            messagebox.showerror(
                "Dados inválidos",
                "Informe a data no formato DD/MM/AAAA e o horário em HH:MM.",
            )
            return

        profissional_id = self.id_profissional()
        if profissional_id is None:
            messagebox.showerror(
                "Conta profissional necessária",
                "Entre em uma conta profissional para agendar consultas.",
            )
            return
        try:
            self.repositorio.agendar_consulta(
                paciente_id=paciente["id"],
                profissional_id=profissional_id,
                gestacao_id=paciente["gestacao_id"],
                local_id=local["id"],
                data_consulta=data,
                horario=horario,
            )
        except ErroPersistenciaClinica as erro:
            messagebox.showerror("Falha ao agendar consulta", str(erro))
            return
        except (DatabaseConnectionError, mysql.connector.Error) as erro:
            self.logger.error(
                "Falha ao agendar consulta: tipo=%s mysql_errno=%s sqlstate=%s",
                type(erro).__name__,
                getattr(erro, "errno", None),
                getattr(erro, "sqlstate", None),
            )
            messagebox.showerror(
                "Falha ao agendar consulta",
                "Não foi possível salvar a consulta no MySQL. Tente novamente.",
            )
            return
        self.carregar_dados_mysql()
        self.preparar_pacientes()
        self.mudar_aba("agenda")