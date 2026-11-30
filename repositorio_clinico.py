"""Persistência MySQL para registros clínicos pré-natais."""

import re
import uuid
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import demo_lotes
from base_model import BaseModel


_STATUS_EXAME = frozenset(
    ("solicitado", "coletado", "resultado_disponivel", "cancelado")
)
_ESCOPO_OPERACIONAL = "u.origem_registro IN ('legado', 'real') AND u.lote_demo_id IS NULL"


class ErroPersistenciaClinica(ValueError):
    """Entrada clínica inválida ou vínculo de proprietário inconsistente."""


class InconsistenciaImportacaoClinica(ErroPersistenciaClinica):
    """A chave de origem já existe com dados clínicos diferentes."""


def _inteiro_positivo(valor, nome, maximo):
    if (
        isinstance(valor, bool)
        or not isinstance(valor, int)
        or not 1 <= valor <= maximo
    ):
        raise ErroPersistenciaClinica(
            f"{nome} deve ser um inteiro positivo válido."
        )
    return valor


def _decimal_opcional(
    valor,
    nome,
    maximo,
    casas=None,
    permitir_negativo=False,
    minimo=Decimal("0"),
):
    if valor is None:
        return None
    if isinstance(valor, bool):
        raise ErroPersistenciaClinica(f"{nome} deve ser numérico.")
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        raise ErroPersistenciaClinica(f"{nome} deve ser numérico.") from None
    if (
        not numero.is_finite()
        or (numero < minimo and not permitir_negativo)
        or abs(numero) > maximo
    ):
        raise ErroPersistenciaClinica(f"{nome} está fora do intervalo permitido.")
    if casas is not None and numero.quantize(Decimal(1).scaleb(-casas)) != numero:
        raise ErroPersistenciaClinica(
            f"{nome} aceita no máximo {casas} casas decimais."
        )
    return numero


def _data_hora(valor, nome):
    if not isinstance(valor, datetime):
        raise ErroPersistenciaClinica(f"{nome} deve ser datetime.")
    if valor.tzinfo is not None and valor.utcoffset() is not None:
        raise ErroPersistenciaClinica(
            f"{nome} deve ser sem fuso horário; não remova o fuso "
            "sem uma regra explícita de conversão."
        )
    return valor


def _data(valor, nome, opcional=False):
    if valor is None and opcional:
        return None
    if not isinstance(valor, date) or isinstance(valor, datetime):
        raise ErroPersistenciaClinica(f"{nome} deve ser date.")
    return valor


def _uuid_lote(valor):
    if not isinstance(valor, str):
        raise ErroPersistenciaClinica("O UUID do lote deve ser uma string.")
    try:
        if str(uuid.UUID(valor)) != valor:
            raise ValueError
    except (ValueError, AttributeError):
        raise ErroPersistenciaClinica(
            "O UUID do lote deve estar no formato canônico."
        ) from None
    return valor


def _decimal_para_sql(valor):
    return str(valor) if valor is not None else None


class RepositorioClinico(BaseModel):
    """Cria e consulta registros clínicos com isolamento por origem."""

    def _fetchone_na_transacao(self, connection, query, parametros):
        cursor = connection.execute(query, parametros)
        try:
            return cursor.fetchone()
        finally:
            cursor.close()

    def _validar_usuario(self, connection, usuario_id, id_lote):
        linha = self._fetchone_na_transacao(
            connection,
            """
            SELECT tipo, origem_registro, lote_demo_id
            FROM usuarios
            WHERE id_usuario = ?
            FOR UPDATE
            """,
            (usuario_id,),
        )
        if linha is None:
            raise ErroPersistenciaClinica("O usuário informado não existe.")

        tipo, origem, lote_usuario = linha
        if tipo != "gestante":
            raise ErroPersistenciaClinica(
                "Os dados clínicos só podem ser associados a uma gestante."
            )
        if id_lote is None:
            if origem not in ("legado", "real") or lote_usuario is not None:
                raise ErroPersistenciaClinica(
                    "Operações normais aceitam somente usuários reais ou legados."
                )
            return

        if origem != "demo" or lote_usuario != id_lote:
            raise ErroPersistenciaClinica(
                "O usuário não pertence ao lote de demonstração informado."
            )
        manifesto = self._fetchone_na_transacao(
            connection,
            """
            SELECT 1
            FROM demo_lote_registros
            WHERE id_lote_demo = ?
              AND tipo_registro = 'usuarios'
              AND chave_primaria = ?
            FOR UPDATE
            """,
            (id_lote, str(usuario_id)),
        )
        if manifesto is None:
            raise ErroPersistenciaClinica(
                "O usuário de demonstração não está registrado no manifesto."
            )

    def _validar_gestacao(self, connection, usuario_id, gestacao_id, id_lote):
        if gestacao_id is None:
            return
        linha = self._fetchone_na_transacao(
            connection,
            """
            SELECT dg.usuarios_id_usuario, u.origem_registro, u.lote_demo_id
            FROM dados_gestacao dg
            JOIN usuarios u ON u.id_usuario = dg.usuarios_id_usuario
            WHERE dg.id_dados_gestacao = ?
            FOR UPDATE
            """,
            (gestacao_id,),
        )
        if linha is None:
            raise ErroPersistenciaClinica(
                "A gestação não pertence ao usuário informado."
            )
        usuario_gestacao, origem, lote_gestacao = linha
        if usuario_gestacao != usuario_id:
            raise ErroPersistenciaClinica(
                "A gestação não pertence ao usuário informado."
            )
        if id_lote is None:
            if origem not in ("legado", "real") or lote_gestacao is not None:
                raise ErroPersistenciaClinica(
                    "A gestação não pertence ao escopo operacional."
                )
            return
        if origem != "demo" or lote_gestacao != id_lote:
            raise ErroPersistenciaClinica(
                "A gestação não pertence ao lote informado."
            )
        manifesto = self._fetchone_na_transacao(
            connection,
            """
            SELECT 1
            FROM demo_lote_registros
            WHERE id_lote_demo = ?
              AND tipo_registro = 'dados_gestacao'
              AND chave_primaria = ?
            FOR UPDATE
            """,
            (id_lote, str(gestacao_id)),
        )
        if manifesto is None:
            raise ErroPersistenciaClinica(
                "A gestação de demonstração não está registrada no manifesto."
            )

    def _registrar_demo(self, connection, id_lote, entidade, chave):
        if id_lote is not None:
            demo_lotes.registrar_registro_demo(
                id_lote,
                entidade,
                chave,
                connection=connection,
            )

    def _medicao_por_origem(self, connection, usuario_id, id_origem_local):
        return self._fetchone_na_transacao(
            connection,
            """
            SELECT id_medicao_prenatal,
                   dados_gestacao_id_dados_gestacao,
                   registrado_em,
                   semana_gestacional,
                   peso_kg,
                   pressao_sistolica,
                   pressao_diastolica,
                   id_origem_local
            FROM medicoes_prenatais
            WHERE usuarios_id_usuario = ?
              AND id_origem_local = ?
            FOR UPDATE
            """,
            (usuario_id, id_origem_local),
        )

    def _validar_medicao_existente(
        self,
        connection,
        existente,
        id_lote,
        gestacao_id,
        registrado_em,
        semana_gestacional,
        peso_kg,
        pressao_sistolica,
        pressao_diastolica,
        id_origem_local,
    ):
        esperado = (
            gestacao_id,
            registrado_em,
            semana_gestacional,
            peso_kg,
            pressao_sistolica,
            pressao_diastolica,
            id_origem_local,
        )
        armazenado = (
            existente[1],
            existente[2],
            existente[3],
            (
                Decimal(str(existente[4]))
                if existente[4] is not None
                else None
            ),
            existente[5],
            existente[6],
            existente[7],
        )
        if esperado != armazenado:
            raise InconsistenciaImportacaoClinica(
                "O ID de origem já existe para este usuário com dados "
                "diferentes; nenhum valor foi sobrescrito."
            )
        if id_lote is not None:
            manifesto = self._fetchone_na_transacao(
                connection,
                """
                SELECT 1
                FROM demo_lote_registros
                WHERE id_lote_demo = ?
                  AND tipo_registro = 'medicoes_prenatais'
                  AND chave_primaria = ?
                FOR UPDATE
                """,
                (id_lote, str(existente[0])),
            )
            if manifesto is None:
                raise InconsistenciaImportacaoClinica(
                    "A medição existente não está rastreada no manifesto "
                    "do lote informado."
                )
        return existente[0]

    def criar_medicao_prenatal(
        self,
        usuario_id,
        registrado_em,
        semana_gestacional=None,
        peso_kg=None,
        pressao_sistolica=None,
        pressao_diastolica=None,
        gestacao_id=None,
        id_origem_local=None,
        lote_demo_id=None,
    ):
        """Insere uma medição e, se demo, registra-a no manifesto atomicamente."""
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", 2**31 - 1)
        if gestacao_id is not None:
            gestacao_id = _inteiro_positivo(
                gestacao_id,
                "gestacao_id",
                2**31 - 1,
            )
        registrado_em = _data_hora(registrado_em, "registrado_em")
        if semana_gestacional is not None:
            semana_gestacional = _inteiro_positivo(
                semana_gestacional,
                "semana_gestacional",
                42,
            )
        peso_kg = _decimal_opcional(
            peso_kg,
            "peso_kg",
            Decimal("300"),
            None,
            minimo=Decimal("20"),
        )

        if (pressao_sistolica is None) != (pressao_diastolica is None):
            raise ErroPersistenciaClinica(
                "Pressão sistólica e diastólica devem ser informadas juntas."
            )
        if pressao_sistolica is not None:
            pressao_sistolica = _inteiro_positivo(
                pressao_sistolica,
                "pressao_sistolica",
                300,
            )
            pressao_diastolica = _inteiro_positivo(
                pressao_diastolica,
                "pressao_diastolica",
                200,
            )
            if pressao_sistolica < 20 or pressao_diastolica < 20:
                raise ErroPersistenciaClinica(
                    "A pressão arterial está fora dos limites aceitos."
                )
        if all(
            valor is None
            for valor in (
                semana_gestacional,
                peso_kg,
                pressao_sistolica,
            )
        ):
            raise ErroPersistenciaClinica(
                "Informe ao menos um dado clínico da medição."
            )
        if id_origem_local is not None and (
            not isinstance(id_origem_local, str)
            or re.fullmatch(r"[0-9a-f]{32}", id_origem_local) is None
        ):
            raise ErroPersistenciaClinica(
                "id_origem_local deve ser um UUID hexadecimal minúsculo de 32 caracteres."
            )
        if lote_demo_id is not None:
            lote_demo_id = _uuid_lote(lote_demo_id)

        with self.transaction() as connection:
            if lote_demo_id is not None:
                demo_lotes.bloquear_lote_para_registro(connection, lote_demo_id)
            self._validar_usuario(connection, usuario_id, lote_demo_id)
            self._validar_gestacao(
                connection,
                usuario_id,
                gestacao_id,
                lote_demo_id,
            )
            if id_origem_local is not None:
                existente = self._medicao_por_origem(
                    connection,
                    usuario_id,
                    id_origem_local,
                )
                if existente is not None:
                    id_registro = self._validar_medicao_existente(
                        connection,
                        existente,
                        lote_demo_id,
                        gestacao_id,
                        registrado_em,
                        semana_gestacional,
                        peso_kg,
                        pressao_sistolica,
                        pressao_diastolica,
                        id_origem_local,
                    )
                    return id_registro
            cursor = connection.execute(
                """
                INSERT INTO medicoes_prenatais (
                    usuarios_id_usuario,
                    dados_gestacao_id_dados_gestacao,
                    registrado_em,
                    semana_gestacional,
                    peso_kg,
                    pressao_sistolica,
                    pressao_diastolica,
                    id_origem_local
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    usuario_id,
                    gestacao_id,
                    registrado_em,
                    semana_gestacional,
                    _decimal_para_sql(peso_kg),
                    pressao_sistolica,
                    pressao_diastolica,
                    id_origem_local,
                ),
            )
            try:
                id_registro = cursor.lastrowid
            finally:
                cursor.close()
            if not id_registro:
                raise ErroPersistenciaClinica(
                    "O MySQL não retornou a chave da medição inserida."
                )
            self._registrar_demo(
                connection,
                lote_demo_id,
                "medicoes_prenatais",
                id_registro,
            )
        return id_registro

    def criar_exame_laboratorial(
        self,
        usuario_id,
        tipo_exame,
        solicitado_em,
        gestacao_id=None,
        coletado_em=None,
        resultado_textual=None,
        resultado_numerico=None,
        unidade=None,
        referencia=None,
        status="solicitado",
        lote_demo_id=None,
    ):
        """Insere um exame laboratorial preservando campos opcionais."""
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", 2**31 - 1)
        if gestacao_id is not None:
            gestacao_id = _inteiro_positivo(
                gestacao_id,
                "gestacao_id",
                2**31 - 1,
            )
        if (
            not isinstance(tipo_exame, str)
            or not tipo_exame.strip()
            or len(tipo_exame) > 100
        ):
            raise ErroPersistenciaClinica(
                "tipo_exame deve ter de 1 a 100 caracteres."
            )
        solicitado_em = _data(solicitado_em, "solicitado_em")
        coletado_em = _data(coletado_em, "coletado_em", opcional=True)
        if coletado_em is not None and coletado_em < solicitado_em:
            raise ErroPersistenciaClinica(
                "coletado_em não pode anteceder solicitado_em."
            )
        if not isinstance(status, str) or status not in _STATUS_EXAME:
            raise ErroPersistenciaClinica("status de exame inválido.")
        if status in ("coletado", "resultado_disponivel") and coletado_em is None:
            raise ErroPersistenciaClinica(
                "Exames coletados precisam de coletado_em."
            )
        if status == "resultado_disponivel" and (
            resultado_textual is None and resultado_numerico is None
        ):
            raise ErroPersistenciaClinica(
                "Exames com resultado disponível precisam de um resultado."
            )
        if resultado_textual is not None and not isinstance(resultado_textual, str):
            raise ErroPersistenciaClinica(
                "resultado_textual deve ser texto ou None."
            )
        resultado_numerico = _decimal_opcional(
            resultado_numerico,
            "resultado_numerico",
            Decimal("9999999999.9999"),
            4,
            permitir_negativo=True,
        )
        for nome, valor, limite in (
            ("unidade", unidade, 32),
            ("referencia", referencia, 150),
        ):
            if valor is not None and (
                not isinstance(valor, str) or len(valor) > limite
            ):
                raise ErroPersistenciaClinica(
                    f"{nome} deve ser texto com até {limite} caracteres."
                )
        if lote_demo_id is not None:
            lote_demo_id = _uuid_lote(lote_demo_id)

        with self.transaction() as connection:
            if lote_demo_id is not None:
                demo_lotes.bloquear_lote_para_registro(connection, lote_demo_id)
            self._validar_usuario(connection, usuario_id, lote_demo_id)
            self._validar_gestacao(
                connection,
                usuario_id,
                gestacao_id,
                lote_demo_id,
            )
            cursor = connection.execute(
                """
                INSERT INTO exames_laboratoriais (
                    usuarios_id_usuario,
                    dados_gestacao_id_dados_gestacao,
                    tipo_exame,
                    solicitado_em,
                    coletado_em,
                    resultado_textual,
                    resultado_numerico,
                    unidade,
                    referencia,
                    status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    usuario_id,
                    gestacao_id,
                    tipo_exame.strip(),
                    solicitado_em,
                    coletado_em,
                    resultado_textual,
                    _decimal_para_sql(resultado_numerico),
                    unidade,
                    referencia,
                    status,
                ),
            )
            try:
                id_registro = cursor.lastrowid
            finally:
                cursor.close()
            if not id_registro:
                raise ErroPersistenciaClinica(
                    "O MySQL não retornou a chave do exame inserido."
                )
            self._registrar_demo(
                connection,
                lote_demo_id,
                "exames_laboratoriais",
                id_registro,
            )
        return id_registro

    def criar_acompanhamento_fetal(
        self,
        gestacao_id,
        registrado_em,
        bpm_fetal=None,
        peso_estimado_g=None,
        comprimento_estimado_cm=None,
        percentil_estimado=None,
        observacoes=None,
        indice_feto=1,
        lote_demo_id=None,
    ):
        """Insere um acompanhamento fetal associado à gestação indicada."""
        gestacao_id = _inteiro_positivo(
            gestacao_id,
            "gestacao_id",
            2**31 - 1,
        )
        registrado_em = _data_hora(registrado_em, "registrado_em")
        indice_feto = _inteiro_positivo(indice_feto, "indice_feto", 255)
        if bpm_fetal is not None:
            bpm_fetal = _inteiro_positivo(bpm_fetal, "bpm_fetal", 65535)
        peso_estimado_g = _decimal_opcional(
            peso_estimado_g,
            "peso_estimado_g",
            Decimal("999999.99"),
            2,
            minimo=Decimal("0.01"),
        )
        comprimento_estimado_cm = _decimal_opcional(
            comprimento_estimado_cm,
            "comprimento_estimado_cm",
            Decimal("999.99"),
            2,
            minimo=Decimal("0.01"),
        )
        percentil_estimado = _decimal_opcional(
            percentil_estimado,
            "percentil_estimado",
            Decimal("100.00"),
            2,
        )
        if all(
            valor is None
            for valor in (
                bpm_fetal,
                peso_estimado_g,
                comprimento_estimado_cm,
                percentil_estimado,
            )
        ):
            raise ErroPersistenciaClinica(
                "Informe ao menos uma medição de acompanhamento fetal."
            )
        if observacoes is not None and not isinstance(observacoes, str):
            raise ErroPersistenciaClinica("observacoes deve ser texto ou None.")
        if lote_demo_id is not None:
            lote_demo_id = _uuid_lote(lote_demo_id)

        with self.transaction() as connection:
            if lote_demo_id is not None:
                demo_lotes.bloquear_lote_para_registro(connection, lote_demo_id)
            linha = self._fetchone_na_transacao(
                connection,
                """
                SELECT usuarios_id_usuario
                FROM dados_gestacao
                WHERE id_dados_gestacao = ?
                FOR UPDATE
                """,
                (gestacao_id,),
            )
            if linha is None:
                raise ErroPersistenciaClinica("A gestação informada não existe.")
            usuario_id = _inteiro_positivo(
                linha[0],
                "usuarios_id_usuario",
                2**31 - 1,
            )
            self._validar_usuario(connection, usuario_id, lote_demo_id)
            self._validar_gestacao(
                connection,
                usuario_id,
                gestacao_id,
                lote_demo_id,
            )
            cursor = connection.execute(
                """
                INSERT INTO acompanhamentos_fetais (
                    dados_gestacao_id_dados_gestacao,
                    indice_feto,
                    registrado_em,
                    bpm_fetal,
                    peso_estimado_g,
                    comprimento_estimado_cm,
                    percentil_estimado,
                    observacoes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    gestacao_id,
                    indice_feto,
                    registrado_em,
                    bpm_fetal,
                    _decimal_para_sql(peso_estimado_g),
                    _decimal_para_sql(comprimento_estimado_cm),
                    _decimal_para_sql(percentil_estimado),
                    observacoes,
                ),
            )
            try:
                id_registro = cursor.lastrowid
            finally:
                cursor.close()
            if not id_registro:
                raise ErroPersistenciaClinica(
                    "O MySQL não retornou a chave do acompanhamento inserido."
                )
            self._registrar_demo(
                connection,
                lote_demo_id,
                "acompanhamentos_fetais",
                id_registro,
            )
        return id_registro

    def listar_medicoes_prenatais(self, usuario_id, lote_demo_id=None):
        """Lista medições do usuário apenas no escopo real/legado ou lote pedido."""
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", 2**31 - 1)
        if lote_demo_id is None:
            return self.fetch_all(
                """
                SELECT t.*
                FROM medicoes_prenatais t
                JOIN usuarios u ON u.id_usuario = t.usuarios_id_usuario
                LEFT JOIN dados_gestacao dg
                  ON dg.id_dados_gestacao = t.dados_gestacao_id_dados_gestacao
                 AND dg.usuarios_id_usuario = t.usuarios_id_usuario
                WHERE t.usuarios_id_usuario = ?
                  AND (t.dados_gestacao_id_dados_gestacao IS NULL
                       OR dg.id_dados_gestacao IS NOT NULL)
                  AND u.origem_registro IN ('legado', 'real')
                  AND u.lote_demo_id IS NULL
                ORDER BY t.registrado_em, t.id_medicao_prenatal
                """,
                (usuario_id,),
            )
        lote_demo_id = _uuid_lote(lote_demo_id)
        return self.fetch_all(
            """
            SELECT t.*
            FROM medicoes_prenatais t
            JOIN usuarios u ON u.id_usuario = t.usuarios_id_usuario
            LEFT JOIN dados_gestacao dg
              ON dg.id_dados_gestacao = t.dados_gestacao_id_dados_gestacao
             AND dg.usuarios_id_usuario = t.usuarios_id_usuario
            WHERE t.usuarios_id_usuario = ?
              AND (t.dados_gestacao_id_dados_gestacao IS NULL
                   OR (dg.id_dados_gestacao IS NOT NULL
                       AND dg.usuarios_id_usuario = u.id_usuario))
              AND u.origem_registro = 'demo'
              AND u.lote_demo_id = ?
              AND EXISTS (
                  SELECT 1 FROM demo_lote_registros m
                  WHERE m.id_lote_demo = u.lote_demo_id
                    AND m.tipo_registro = 'medicoes_prenatais'
                    AND m.chave_primaria =
                        CAST(t.id_medicao_prenatal AS CHAR)
              )
            ORDER BY t.registrado_em, t.id_medicao_prenatal
            """,
            (usuario_id, lote_demo_id),
        )

    def listar_exames_laboratoriais(self, usuario_id, lote_demo_id=None):
        """Lista exames sem misturar usuários reais, legados ou outros lotes."""
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", 2**31 - 1)
        filtro_demo = ""
        parametros = [usuario_id]
        if lote_demo_id is None:
            filtro_demo = (
                "u.origem_registro IN ('legado', 'real') "
                "AND u.lote_demo_id IS NULL"
            )
        else:
            lote_demo_id = _uuid_lote(lote_demo_id)
            filtro_demo = """
                u.origem_registro = 'demo'
                AND u.lote_demo_id = ?
                AND EXISTS (
                    SELECT 1 FROM demo_lote_registros m
                    WHERE m.id_lote_demo = u.lote_demo_id
                      AND m.tipo_registro = 'exames_laboratoriais'
                      AND m.chave_primaria =
                          CAST(t.id_exame_laboratorial AS CHAR)
                )
            """
            parametros.append(lote_demo_id)
        return self.fetch_all(
            f"""
            SELECT t.*
            FROM exames_laboratoriais t
            JOIN usuarios u ON u.id_usuario = t.usuarios_id_usuario
            LEFT JOIN dados_gestacao dg
              ON dg.id_dados_gestacao = t.dados_gestacao_id_dados_gestacao
             AND dg.usuarios_id_usuario = t.usuarios_id_usuario
            WHERE t.usuarios_id_usuario = ?
              AND (t.dados_gestacao_id_dados_gestacao IS NULL
                   OR dg.id_dados_gestacao IS NOT NULL)
              AND {filtro_demo}
            ORDER BY t.solicitado_em, t.id_exame_laboratorial
            """,
            tuple(parametros),
        )

    def listar_acompanhamentos_fetais(
        self,
        gestacao_id,
        lote_demo_id=None,
    ):
        """Lista acompanhamentos somente para a gestação e origem autorizadas."""
        gestacao_id = _inteiro_positivo(
            gestacao_id,
            "gestacao_id",
            2**31 - 1,
        )
        if lote_demo_id is None:
            filtro = _ESCOPO_OPERACIONAL
            parametros = (gestacao_id,)
        else:
            lote_demo_id = _uuid_lote(lote_demo_id)
            filtro = """
                u.origem_registro = 'demo'
                AND u.lote_demo_id = ?
                AND EXISTS (
                    SELECT 1 FROM demo_lote_registros m
                    WHERE m.id_lote_demo = u.lote_demo_id
                      AND m.tipo_registro = 'acompanhamentos_fetais'
                      AND m.chave_primaria =
                          CAST(t.id_acompanhamento_fetal AS CHAR)
                )
            """
            parametros = (gestacao_id, lote_demo_id)
        return self.fetch_all(
            f"""
            SELECT t.*
            FROM acompanhamentos_fetais t
            JOIN dados_gestacao dg
              ON dg.id_dados_gestacao = t.dados_gestacao_id_dados_gestacao
            JOIN usuarios u ON u.id_usuario = dg.usuarios_id_usuario
            WHERE t.dados_gestacao_id_dados_gestacao = ?
              AND {filtro}
            ORDER BY t.registrado_em, t.id_acompanhamento_fetal
            """,
            parametros,
        )

    def obter_gestacao_usuario(self, usuario_id):
        """Retorna a gestação mais recente cadastrada para uma conta operacional."""
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", 2**31 - 1)
        return self.fetch_one(
            """
            SELECT dg.id_dados_gestacao AS id,
                   dg.data_provavel_parto,
                   dg.data_provavel_concepcao,
                   dg.tipo_sanguineo
            FROM dados_gestacao dg
            JOIN usuarios u ON u.id_usuario = dg.usuarios_id_usuario
            WHERE dg.usuarios_id_usuario = ?
              AND u.tipo = 'gestante'
              AND u.origem_registro IN ('legado', 'real')
              AND u.lote_demo_id IS NULL
            ORDER BY dg.id_dados_gestacao DESC
            LIMIT 1
            """,
            (usuario_id,),
        )

    def listar_sinais_vitais_usuario(self, usuario_id):
        """Lista sinais vitais reais ou legados da gestante informada."""
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", 2**31 - 1)
        return self.fetch_all(
            """
            SELECT s.id_sinais_vitais AS id,
                   s.data_hora,
                   s.dia_semana,
                   s.bpm,
                   s.pa_sistolica,
                   s.pa_diastolica,
                   s.spo2,
                   s.temperatura,
                   s.origem
            FROM sinais_vitais s
            JOIN usuarios u ON u.id_usuario = s.usuarios_id_usuario
            WHERE s.usuarios_id_usuario = ?
              AND u.tipo = 'gestante'
              AND u.origem_registro IN ('legado', 'real')
              AND u.lote_demo_id IS NULL
            ORDER BY s.data_hora, s.id_sinais_vitais
            """,
            (usuario_id,),
        )

    def registrar_sinais_vitais(
        self,
        usuario_id,
        bpm,
        pa_sistolica,
        pa_diastolica,
        spo2,
        temperatura,
    ):
        """Persiste sinais vitais digitados pela gestante na tabela MySQL existente."""
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", 2**31 - 1)
        bpm = _inteiro_positivo(bpm, "BPM", 240)
        pa_sistolica = _inteiro_positivo(
            pa_sistolica,
            "Pressão sistólica",
            300,
        )
        pa_diastolica = _inteiro_positivo(
            pa_diastolica,
            "Pressão diastólica",
            200,
        )
        spo2 = _decimal_opcional(
            spo2,
            "SpO2",
            Decimal("100"),
            casas=1,
            minimo=Decimal("50"),
        )
        temperatura = _decimal_opcional(
            temperatura,
            "Temperatura",
            Decimal("45"),
            casas=1,
            minimo=Decimal("30"),
        )
        if spo2 is None or temperatura is None:
            raise ErroPersistenciaClinica(
                "SpO2 e temperatura são obrigatórios."
            )
        if bpm < 30:
            raise ErroPersistenciaClinica("BPM está fora do intervalo permitido.")
        if pa_sistolica < 40 or pa_diastolica < 20:
            raise ErroPersistenciaClinica(
                "A pressão arterial está fora do intervalo permitido."
            )

        dias_semana = (
            "segunda",
            "terça",
            "quarta",
            "quinta",
            "sexta",
            "sabado",
            "domingo",
        )
        with self.transaction() as connection:
            self._validar_usuario(connection, usuario_id, None)
            cursor = connection.execute(
                """
                INSERT INTO sinais_vitais
                    (dia_semana, bpm, pa_sistolica, pa_diastolica,
                     spo2, temperatura, origem, usuarios_id_usuario)
                VALUES (?, ?, ?, ?, ?, ?, 'Manual', ?)
                """,
                (
                    dias_semana[date.today().weekday()],
                    bpm,
                    pa_sistolica,
                    pa_diastolica,
                    spo2,
                    temperatura,
                    usuario_id,
                ),
            )
            try:
                registro_id = cursor.lastrowid
            finally:
                cursor.close()
            if not registro_id:
                raise ErroPersistenciaClinica(
                    "O MySQL não retornou a chave do sinal vital inserido."
                )
        return registro_id

    def listar_consultas_gestante(self, usuario_id):
        """Lista consultas vinculadas à gestante autenticada."""
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", 2**31 - 1)
        return self.fetch_all(
            """
            SELECT c.id_consultas AS id,
                   c.data_consulta,
                   c.horario,
                   c.situacao,
                   p.nome_completo AS profissional,
                   l.endereco,
                   l.bairro,
                   l.municipio,
                   l.cidade,
                   dgc.observacoes
            FROM consultas c
            JOIN usuarios g ON g.id_usuario = c.usuarios_id_gestante
            JOIN usuarios p ON p.id_usuario = c.usuarios_id_profissional
            JOIN locais l ON l.id_local = c.locais_id_local
            LEFT JOIN dados_gestacao_consulta dgc
              ON dgc.consultas_id_consultas = c.id_consultas
             AND dgc.consultas_usuarios_id_gestante = c.usuarios_id_gestante
             AND dgc.consultas_usuarios_id_profissional =
                 c.usuarios_id_profissional
            WHERE c.usuarios_id_gestante = ?
              AND g.tipo = 'gestante'
              AND g.origem_registro IN ('legado', 'real')
              AND g.lote_demo_id IS NULL
              AND p.tipo = 'profissional'
              AND p.origem_registro IN ('legado', 'real')
              AND p.lote_demo_id IS NULL
            ORDER BY c.data_consulta, c.horario, c.id_consultas
            """,
            (usuario_id,),
        )

    def listar_vacinas_gestante(self, usuario_id):
        """Lista vacinas ligadas à gestação cadastrada no MySQL."""
        usuario_id = _inteiro_positivo(usuario_id, "usuario_id", 2**31 - 1)
        return self.fetch_all(
            """
            SELECT v.id_vacina AS id,
                   v.nome,
                   v.descricao,
                   v.semana_inicial,
                   v.semana_final,
                   gv.data_vacina
            FROM dados_gestacao_has_vacinas gv
            JOIN dados_gestacao dg
              ON dg.id_dados_gestacao = gv.dados_gestacao_id_dados_gestacao
             AND dg.usuarios_id_usuario =
                 gv.dados_gestacao_usuarios_id_usuario
            JOIN usuarios u ON u.id_usuario = dg.usuarios_id_usuario
            JOIN vacinas v ON v.id_vacina = gv.vacinas_id_vacina
            WHERE dg.usuarios_id_usuario = ?
              AND u.tipo = 'gestante'
              AND u.origem_registro IN ('legado', 'real')
              AND u.lote_demo_id IS NULL
            ORDER BY gv.data_vacina, v.nome
            """,
            (usuario_id,),
        )

    def listar_pacientes_profissional(self, profissional_id):
        """Lista apenas pacientes com vínculo de consulta ao profissional autenticado."""
        profissional_id = _inteiro_positivo(
            profissional_id,
            "profissional_id",
            2**31 - 1,
        )
        return self.fetch_all(
            """
            SELECT u.id_usuario AS id,
                   u.nome_completo AS nome,
                   u.email,
                   u.telefone,
                   u.data_nascimento AS data_nasc,
                   dg.id_dados_gestacao AS gestacao_id,
                   dg.data_provavel_parto,
                   dg.data_provavel_concepcao,
                   s.data_hora AS sinais_registrados_em,
                   s.bpm,
                   s.pa_sistolica AS pa_sis,
                   s.pa_diastolica AS pa_dia,
                   s.spo2,
                   s.temperatura AS temp,
                   (
                       SELECT MIN(c.data_consulta)
                       FROM consultas c
                       WHERE c.usuarios_id_gestante = u.id_usuario
                         AND c.usuarios_id_profissional = ?
                         AND c.situacao = 'agendado'
                         AND c.data_consulta >= CURRENT_DATE
                   ) AS proxima_consulta
            FROM usuarios u
            LEFT JOIN dados_gestacao dg
              ON dg.id_dados_gestacao = (
                  SELECT MAX(dg2.id_dados_gestacao)
                  FROM dados_gestacao dg2
                  WHERE dg2.usuarios_id_usuario = u.id_usuario
              )
            LEFT JOIN sinais_vitais s
              ON s.id_sinais_vitais = (
                  SELECT MAX(s2.id_sinais_vitais)
                  FROM sinais_vitais s2
                  WHERE s2.usuarios_id_usuario = u.id_usuario
              )
            WHERE u.tipo = 'gestante'
              AND u.origem_registro IN ('legado', 'real')
              AND u.lote_demo_id IS NULL
              AND EXISTS (
                  SELECT 1
                  FROM consultas c
                  JOIN usuarios p ON p.id_usuario =
                      c.usuarios_id_profissional
                  WHERE c.usuarios_id_gestante = u.id_usuario
                    AND c.usuarios_id_profissional = ?
                    AND p.tipo = 'profissional'
                    AND p.origem_registro IN ('legado', 'real')
                    AND p.lote_demo_id IS NULL
              )
            ORDER BY LOWER(u.nome_completo)
            """,
            (profissional_id, profissional_id),
        )

    def listar_consultas_profissional(self, profissional_id):
        """Lista apenas consultas agendadas pelo profissional autenticado."""
        profissional_id = _inteiro_positivo(
            profissional_id,
            "profissional_id",
            2**31 - 1,
        )
        return self.fetch_all(
            """
            SELECT c.id_consultas AS id,
                   c.usuarios_id_gestante AS paciente_id,
                   g.nome_completo AS paciente,
                   c.data_consulta,
                   c.horario,
                   c.situacao,
                   l.endereco,
                   l.bairro,
                   l.municipio,
                   l.cidade,
                   dgc.observacoes
            FROM consultas c
            JOIN usuarios p ON p.id_usuario = c.usuarios_id_profissional
            JOIN usuarios g ON g.id_usuario = c.usuarios_id_gestante
            JOIN locais l ON l.id_local = c.locais_id_local
            LEFT JOIN dados_gestacao_consulta dgc
              ON dgc.consultas_id_consultas = c.id_consultas
             AND dgc.consultas_usuarios_id_gestante = c.usuarios_id_gestante
             AND dgc.consultas_usuarios_id_profissional =
                 c.usuarios_id_profissional
            WHERE c.usuarios_id_profissional = ?
              AND p.tipo = 'profissional'
              AND p.origem_registro IN ('legado', 'real')
              AND p.lote_demo_id IS NULL
              AND g.tipo = 'gestante'
              AND g.origem_registro IN ('legado', 'real')
              AND g.lote_demo_id IS NULL
            ORDER BY c.data_consulta, c.horario, c.id_consultas
            """,
            (profissional_id,),
        )

    def listar_locais(self):
        """Lista locais de atendimento cadastrados."""
        return self.fetch_all(
            """
            SELECT id_local AS id, endereco, bairro, municipio, cidade
            FROM locais
            ORDER BY cidade, municipio, bairro, endereco
            """
        )

    def agendar_consulta(
        self,
        paciente_id,
        profissional_id,
        gestacao_id,
        local_id,
        data_consulta,
        horario,
    ):
        """Agenda retorno para paciente já vinculada ao profissional."""
        paciente_id = _inteiro_positivo(
            paciente_id,
            "paciente_id",
            2**31 - 1,
        )
        profissional_id = _inteiro_positivo(
            profissional_id,
            "profissional_id",
            2**31 - 1,
        )
        gestacao_id = _inteiro_positivo(
            gestacao_id,
            "gestacao_id",
            2**31 - 1,
        )
        local_id = _inteiro_positivo(local_id, "local_id", 2**31 - 1)
        data_consulta = _data(data_consulta, "data_consulta")
        if not isinstance(horario, str):
            raise ErroPersistenciaClinica("horario deve ser texto HH:MM.")
        try:
            datetime.strptime(horario, "%H:%M")
        except ValueError:
            raise ErroPersistenciaClinica(
                "horario deve estar no formato HH:MM."
            ) from None

        with self.transaction() as connection:
            self._validar_usuario(connection, paciente_id, None)
            self._validar_gestacao(
                connection,
                paciente_id,
                gestacao_id,
                None,
            )
            profissional = self._fetchone_na_transacao(
                connection,
                """
                SELECT tipo, origem_registro, lote_demo_id
                FROM usuarios
                WHERE id_usuario = ?
                FOR UPDATE
                """,
                (profissional_id,),
            )
            if (
                profissional is None
                or profissional[0] != "profissional"
                or profissional[1] not in ("legado", "real")
                or profissional[2] is not None
            ):
                raise ErroPersistenciaClinica(
                    "O profissional informado não está disponível."
                )
            vinculo = self._fetchone_na_transacao(
                connection,
                """
                SELECT 1
                FROM consultas
                WHERE usuarios_id_gestante = ?
                  AND usuarios_id_profissional = ?
                LIMIT 1
                FOR UPDATE
                """,
                (paciente_id, profissional_id),
            )
            if vinculo is None:
                raise ErroPersistenciaClinica(
                    "A paciente não possui vínculo de atendimento com este "
                    "profissional."
                )
            local = self._fetchone_na_transacao(
                connection,
                "SELECT id_local FROM locais WHERE id_local = ? FOR UPDATE",
                (local_id,),
            )
            if local is None:
                raise ErroPersistenciaClinica("O local informado não existe.")

            cursor = connection.execute(
                """
                INSERT INTO consultas
                    (data_consulta, horario, situacao,
                     usuarios_id_gestante, usuarios_id_profissional,
                     locais_id_local, dados_gestacao_id_dados_gestacao)
                VALUES (?, ?, 'agendado', ?, ?, ?, ?)
                """,
                (
                    data_consulta,
                    horario,
                    paciente_id,
                    profissional_id,
                    local_id,
                    gestacao_id,
                ),
            )
            try:
                consulta_id = cursor.lastrowid
            finally:
                cursor.close()
            if not consulta_id:
                raise ErroPersistenciaClinica(
                    "O MySQL não retornou a chave da consulta agendada."
                )
        return consulta_id

    def listar_alertas_profissional(self, profissional_id):
        """Lista alertas ativos somente para pacientes vinculados ao profissional."""
        profissional_id = _inteiro_positivo(
            profissional_id,
            "profissional_id",
            2**31 - 1,
        )
        return self.fetch_all(
            """
            SELECT a.id_alertas_clinicos AS id,
                   a.id_gestante AS paciente_id,
                   g.nome_completo AS paciente,
                   a.tipo_alerta,
                   a.descricao,
                   TRIM(a.gravidade) AS gravidade,
                   a.data_hora
            FROM alertas_clinicos a
            JOIN usuarios g ON g.id_usuario = a.id_gestante
            WHERE a.resolvido <> 'sim'
              AND g.tipo = 'gestante'
              AND g.origem_registro IN ('legado', 'real')
              AND g.lote_demo_id IS NULL
              AND EXISTS (
                  SELECT 1
                  FROM consultas c
                  JOIN usuarios p ON p.id_usuario =
                      c.usuarios_id_profissional
                  WHERE c.usuarios_id_gestante = a.id_gestante
                    AND c.usuarios_id_profissional = ?
                    AND p.tipo = 'profissional'
                    AND p.origem_registro IN ('legado', 'real')
                    AND p.lote_demo_id IS NULL
              )
            ORDER BY FIELD(TRIM(a.gravidade), 'alta', 'media', 'baixa'),
                     a.data_hora DESC
            """,
            (profissional_id,),
        )

    def resolver_alerta_profissional(self, alerta_id, profissional_id):
        """Resolve alerta se a paciente estiver vinculada ao profissional."""
        alerta_id = _inteiro_positivo(alerta_id, "alerta_id", 2**31 - 1)
        profissional_id = _inteiro_positivo(
            profissional_id,
            "profissional_id",
            2**31 - 1,
        )
        with self.transaction() as connection:
            profissional = self._fetchone_na_transacao(
                connection,
                """
                SELECT id_usuario
                FROM usuarios
                WHERE id_usuario = ?
                  AND tipo = 'profissional'
                  AND origem_registro IN ('legado', 'real')
                  AND lote_demo_id IS NULL
                FOR UPDATE
                """,
                (profissional_id,),
            )
            if profissional is None:
                raise ErroPersistenciaClinica(
                    "O profissional informado não está disponível."
                )
            alerta = self._fetchone_na_transacao(
                """
                SELECT a.id_gestante
                FROM alertas_clinicos a
                JOIN usuarios g ON g.id_usuario = a.id_gestante
                WHERE a.id_alertas_clinicos = ?
                  AND a.resolvido <> 'sim'
                  AND g.tipo = 'gestante'
                  AND g.origem_registro IN ('legado', 'real')
                  AND g.lote_demo_id IS NULL
                FOR UPDATE
                """,
                (alerta_id,),
            )
            if alerta is None:
                raise ErroPersistenciaClinica(
                    "O alerta não existe ou já foi resolvido."
                )
            vinculo = self._fetchone_na_transacao(
                connection,
                """
                SELECT 1
                FROM consultas
                WHERE usuarios_id_gestante = ?
                  AND usuarios_id_profissional = ?
                LIMIT 1
                FOR UPDATE
                """,
                (alerta[0], profissional_id),
            )
            if vinculo is None:
                raise ErroPersistenciaClinica(
                    "O alerta não está vinculado a este profissional."
                )
            cursor = connection.execute(
                """
                UPDATE alertas_clinicos
                SET resolvido = 'sim'
                WHERE id_alertas_clinicos = ?
                  AND resolvido <> 'sim'
                """,
                (alerta_id,),
            )
            try:
                atualizado = cursor.rowcount
            finally:
                cursor.close()
            if atualizado != 1:
                raise ErroPersistenciaClinica(
                    "O alerta deixou de estar ativo antes da atualização."
                )
