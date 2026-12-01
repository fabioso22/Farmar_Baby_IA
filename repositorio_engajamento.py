"""Operações de diário e engajamento, como extensão do repositório clínico.

A classe especializada reutiliza transações, conexão e validação de
``RepositorioClinico`` sem alterar as telas existentes.
"""

from datetime import date, datetime

from repositorio_clinico import (
    ErroPersistenciaClinica,
    RepositorioClinico,
    _data,
    _inteiro_positivo,
)


_MAX_ID = 2**31 - 1


def _texto(valor, nome, limite=None, obrigatorio=False):
    if valor is None and not obrigatorio:
        return None
    if not isinstance(valor, str):
        raise ErroPersistenciaClinica(f"{nome} deve ser texto.")
    valor = valor.strip()
    if (obrigatorio and not valor) or (limite is not None and len(valor) > limite):
        raise ErroPersistenciaClinica(f"{nome} está vazio ou excede o limite permitido.")
    return valor


def _bool(valor, nome):
    if not isinstance(valor, bool):
        raise ErroPersistenciaClinica(f"{nome} deve ser booleano.")
    return valor


class RepositorioEngajamento(RepositorioClinico):
    """Repositório clínico acrescido de diário, tarefas e conteúdos."""

    def salvar_registro_diario(
        self, usuario_id, data_registro, semana_gestacional=None,
        horas_sono=None, humor=None, disposicao=None, observacoes=None,
        alerta_critico_acionado=False, sintomas=(),
    ):
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", _MAX_ID)
        if isinstance(data_registro, date) and not isinstance(data_registro, datetime):
            data_registro = datetime.combine(data_registro, datetime.min.time())
        if not isinstance(data_registro, datetime) or data_registro.tzinfo is not None:
            raise ErroPersistenciaClinica("data_registro deve ser datetime sem fuso.")
        if semana_gestacional is not None:
            semana_gestacional = _inteiro_positivo(semana_gestacional, "semana_gestacional", 42)
        if horas_sono is not None:
            try:
                horas_sono = float(horas_sono)
            except (TypeError, ValueError):
                raise ErroPersistenciaClinica("horas_sono deve ser numérico.") from None
            if not 0 <= horas_sono <= 24:
                raise ErroPersistenciaClinica("horas_sono deve estar entre 0 e 24.")
        humor = _texto(humor, "humor", 32)
        disposicao = _texto(disposicao, "disposicao", 32)
        observacoes = _texto(observacoes, "observacoes")
        alerta_critico_acionado = _bool(alerta_critico_acionado, "alerta_critico_acionado")
        try:
            ids_sintomas = tuple(dict.fromkeys(
                _inteiro_positivo(item, "id_sintoma", 2**32 - 1) for item in sintomas
            ))
        except TypeError:
            raise ErroPersistenciaClinica("sintomas deve ser uma coleção de IDs.") from None

        with self.transaction() as connection:
            self._validar_usuario(connection, usuario_id, None)
            if ids_sintomas:
                placeholders = ", ".join("?" for _ in ids_sintomas)
                cursor = connection.execute(
                    f"SELECT id_sintoma FROM sintomas WHERE id_sintoma IN ({placeholders}) FOR UPDATE",
                    ids_sintomas,
                )
                try:
                    encontrados = {linha[0] for linha in cursor.fetchall()}
                finally:
                    cursor.close()
                if encontrados != set(ids_sintomas):
                    raise ErroPersistenciaClinica("Um ou mais sintomas informados não existem.")
            cursor = connection.execute(
                """INSERT INTO diario_gestacional
                   (id_usuario, data_registro, semana_gestacional, horas_sono,
                    humor, disposicao, observacoes, alerta_critico_acionado)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (usuario_id, data_registro, semana_gestacional, horas_sono,
                 humor, disposicao, observacoes, alerta_critico_acionado),
            )
            try:
                diario_id = cursor.lastrowid
            finally:
                cursor.close()
            if not diario_id:
                raise ErroPersistenciaClinica("O MySQL não retornou o ID do diário.")
            for sintoma_id in ids_sintomas:
                cursor = connection.execute(
                    "INSERT INTO registro_sintomas (id_diario, id_sintoma) VALUES (?, ?)",
                    (diario_id, sintoma_id),
                )
                cursor.close()
        return diario_id

    def listar_registros_diario(self, usuario_id, data_inicio=None, data_fim=None):
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", _MAX_ID)
        consulta = """
            SELECT d.id_diario, d.id_usuario, d.data_registro,
                   d.semana_gestacional, d.horas_sono, d.humor, d.disposicao,
                   d.observacoes, d.alerta_critico_acionado, d.criado_em,
                   s.id_sintoma, s.nome AS sintoma, s.categoria AS categoria_sintoma
            FROM diario_gestacional d
            LEFT JOIN registro_sintomas rs ON rs.id_diario = d.id_diario
            LEFT JOIN sintomas s ON s.id_sintoma = rs.id_sintoma
            JOIN usuarios u ON u.id_usuario = d.id_usuario
            WHERE d.id_usuario = ? AND u.tipo = 'gestante'
              AND u.origem_registro IN ('legado', 'real') AND u.lote_demo_id IS NULL
        """
        parametros = [usuario_id]
        if data_inicio is not None:
            consulta += " AND d.data_registro >= ?"
            parametros.append(_data(data_inicio, "data_inicio"))
        if data_fim is not None:
            consulta += " AND d.data_registro < DATE_ADD(?, INTERVAL 1 DAY)"
            parametros.append(_data(data_fim, "data_fim"))
        consulta += " ORDER BY d.data_registro, d.id_diario, s.nome"
        linhas = self.fetch_all(consulta, tuple(parametros))
        agrupados = {}
        for linha in linhas:
            chave = linha["id_diario"]
            if chave not in agrupados:
                agrupados[chave] = {k: v for k, v in linha.items()
                                    if k not in ("id_sintoma", "sintoma", "categoria_sintoma")}
                agrupados[chave]["sintomas"] = []
            if linha.get("id_sintoma") is not None:
                agrupados[chave]["sintomas"].append({
                    "id": linha["id_sintoma"], "nome": linha["sintoma"],
                    "categoria": linha["categoria_sintoma"],
                })
        return list(agrupados.values())

    def salvar_tarefa_gestante(self, usuario_id, descricao, prazo=None):
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", _MAX_ID)
        descricao = _texto(descricao, "descricao", 500, obrigatorio=True)
        if prazo is not None:
            prazo = _data(prazo, "prazo")
        with self.transaction() as connection:
            self._validar_usuario(connection, usuario_id, None)
            cursor = connection.execute(
                "INSERT INTO tarefas_gestante (id_usuario, descricao, prazo) VALUES (?, ?, ?)",
                (usuario_id, descricao, prazo),
            )
            try:
                tarefa_id = cursor.lastrowid
            finally:
                cursor.close()
        return tarefa_id

    def listar_tarefas_gestante(self, usuario_id, somente_pendentes=False):
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", _MAX_ID)
        if not isinstance(somente_pendentes, bool):
            raise ErroPersistenciaClinica("somente_pendentes deve ser booleano.")
        filtro = " AND concluida = FALSE" if somente_pendentes else ""
        return self.fetch_all(
            "SELECT id_tarefa, id_usuario, descricao, prazo, concluida, criado_em "
            "FROM tarefas_gestante WHERE id_usuario = ?" + filtro +
            " ORDER BY concluida, prazo, id_tarefa",
            (usuario_id,),
        )

    def alternar_tarefa_gestante(self, usuario_id, tarefa_id):
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", _MAX_ID)
        tarefa_id = _inteiro_positivo(tarefa_id, "tarefa_id", 2**64 - 1)
        with self.transaction() as connection:
            self._validar_usuario(connection, usuario_id, None)
            cursor = connection.execute(
                "UPDATE tarefas_gestante SET concluida = NOT concluida "
                "WHERE id_tarefa = ? AND id_usuario = ?",
                (tarefa_id, usuario_id),
            )
            try:
                if cursor.rowcount != 1:
                    raise ErroPersistenciaClinica("A tarefa não existe para esta gestante.")
            finally:
                cursor.close()
        return self.fetch_one(
            "SELECT id_tarefa, id_usuario, descricao, prazo, concluida, criado_em "
            "FROM tarefas_gestante WHERE id_tarefa = ? AND id_usuario = ?",
            (tarefa_id, usuario_id),
        )

    def salvar_orientacao_profissional(self, gestante_id, profissional_id, texto):
        gestante_id = _inteiro_positivo(gestante_id, "gestante_id", _MAX_ID)
        profissional_id = _inteiro_positivo(profissional_id, "profissional_id", _MAX_ID)
        texto = _texto(texto, "texto", obrigatorio=True)
        with self.transaction() as connection:
            self._validar_usuario(connection, gestante_id, None)
            profissional = self._fetchone_na_transacao(
                connection,
                "SELECT tipo, origem_registro, lote_demo_id FROM usuarios "
                "WHERE id_usuario = ? FOR UPDATE",
                (profissional_id,),
            )
            if profissional is None or profissional[0] != "profissional" or profissional[1] not in ("legado", "real") or profissional[2] is not None:
                raise ErroPersistenciaClinica("O profissional informado não está disponível.")
            vinculo = self._fetchone_na_transacao(
                connection,
                "SELECT 1 FROM consultas WHERE usuarios_id_gestante = ? "
                "AND usuarios_id_profissional = ? LIMIT 1 FOR UPDATE",
                (gestante_id, profissional_id),
            )
            if vinculo is None:
                raise ErroPersistenciaClinica("A gestante não está vinculada a este profissional.")
            cursor = connection.execute(
                "INSERT INTO orientacoes_profissionais "
                "(id_gestante, id_profissional, texto) VALUES (?, ?, ?)",
                (gestante_id, profissional_id, texto),
            )
            try:
                orientacao_id = cursor.lastrowid
            finally:
                cursor.close()
        return orientacao_id

    def listar_orientacoes_gestante(self, gestante_id):
        gestante_id = _inteiro_positivo(gestante_id, "gestante_id", _MAX_ID)
        return self.fetch_all(
            """SELECT o.id_orientacao, o.id_gestante, o.id_profissional,
                      o.texto, o.criado_em, p.nome_completo AS profissional
               FROM orientacoes_profissionais o
               JOIN usuarios g ON g.id_usuario = o.id_gestante
               JOIN usuarios p ON p.id_usuario = o.id_profissional
               WHERE o.id_gestante = ? AND g.tipo = 'gestante'
                 AND g.origem_registro IN ('legado', 'real') AND g.lote_demo_id IS NULL
                 AND p.tipo = 'profissional'
                 AND p.origem_registro IN ('legado', 'real') AND p.lote_demo_id IS NULL
               ORDER BY o.criado_em DESC, o.id_orientacao DESC""",
            (gestante_id,),
        )

    def listar_conteudos_educativos(self, trimestre=None):
        if trimestre is not None:
            trimestre = _inteiro_positivo(trimestre, "trimestre", 3)
            if trimestre < 1:
                raise ErroPersistenciaClinica("trimestre deve ser 1, 2 ou 3.")
            return self.fetch_all(
                "SELECT id_conteudo, titulo, resumo, trimestre_alvo, fonte "
                "FROM conteudos_educativos WHERE trimestre_alvo = ? "
                "OR trimestre_alvo IS NULL ORDER BY titulo, id_conteudo",
                (trimestre,),
            )
        return self.fetch_all(
            "SELECT id_conteudo, titulo, resumo, trimestre_alvo, fonte "
            "FROM conteudos_educativos ORDER BY titulo, id_conteudo"
        )

    def registrar_feedback_conteudo(self, usuario_id, conteudo_id, util):
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", _MAX_ID)
        conteudo_id = _inteiro_positivo(conteudo_id, "conteudo_id", 2**64 - 1)
        if not isinstance(util, bool):
            raise ErroPersistenciaClinica("util deve ser booleano (Sim/Não).")
        with self.transaction() as connection:
            self._validar_usuario(connection, usuario_id, None)
            conteudo = self._fetchone_na_transacao(
                connection,
                "SELECT id_conteudo FROM conteudos_educativos WHERE id_conteudo = ? FOR UPDATE",
                (conteudo_id,),
            )
            if conteudo is None:
                raise ErroPersistenciaClinica("O conteúdo educativo não existe.")
            cursor = connection.execute(
                "INSERT INTO feedback_conteudos (id_usuario, id_conteudo, util) "
                "VALUES (?, ?, ?) ON DUPLICATE KEY UPDATE util = VALUES(util), "
                "criado_em = CURRENT_TIMESTAMP",
                (usuario_id, conteudo_id, util),
            )
            try:
                feedback_id = cursor.lastrowid
            finally:
                cursor.close()
        return feedback_id

    def obter_resumo_gestantes_profissional(self, profissional_id):
        """Retorna trimestre derivado do DPP e frequência de sintomas por paciente."""
        profissional_id = _inteiro_positivo(profissional_id, "profissional_id", _MAX_ID)
        return self.fetch_all(
            """SELECT u.id_usuario, u.nome_completo AS nome,
                      dg.data_provavel_parto,
                      CASE
                        WHEN dg.data_provavel_parto IS NULL THEN NULL
                        WHEN FLOOR((280 - DATEDIFF(dg.data_provavel_parto, CURRENT_DATE)) / 7) <= 13 THEN 1
                        WHEN FLOOR((280 - DATEDIFF(dg.data_provavel_parto, CURRENT_DATE)) / 7) <= 27 THEN 2
                        ELSE 3
                      END AS trimestre,
                      s.nome AS sintoma, COUNT(rs.id_sintoma) AS frequencia
               FROM usuarios u
               JOIN consultas c ON c.usuarios_id_gestante = u.id_usuario
               JOIN usuarios p ON p.id_usuario = c.usuarios_id_profissional
               LEFT JOIN dados_gestacao dg ON dg.id_dados_gestacao = (
                   SELECT MAX(dg2.id_dados_gestacao) FROM dados_gestacao dg2
                   WHERE dg2.usuarios_id_usuario = u.id_usuario)
               LEFT JOIN diario_gestacional d ON d.id_diario = (
                   SELECT MAX(d2.id_diario) FROM diario_gestacional d2
                   WHERE d2.id_usuario = u.id_usuario)
               LEFT JOIN registro_sintomas rs ON rs.id_diario = d.id_diario
               LEFT JOIN sintomas s ON s.id_sintoma = rs.id_sintoma
               WHERE u.tipo = 'gestante' AND u.origem_registro IN ('legado', 'real')
                 AND u.lote_demo_id IS NULL AND p.id_usuario = ?
                 AND p.tipo = 'profissional' AND p.origem_registro IN ('legado', 'real')
                 AND p.lote_demo_id IS NULL
               GROUP BY u.id_usuario, u.nome_completo, dg.data_provavel_parto,
                        trimestre, s.id_sintoma, s.nome
               ORDER BY LOWER(u.nome_completo), s.nome""",
            (profissional_id,),
        )
