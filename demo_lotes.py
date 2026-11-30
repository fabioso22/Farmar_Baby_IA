"""Gerencia lotes de demonstração e limpeza restrita ao manifesto."""

import json
import re
import uuid
from contextlib import contextmanager
from dataclasses import dataclass

from config_database import DatabaseConnection


class ErroLoteDemo(Exception):
    """Erro nas operações de gerenciamento de lotes de demonstração."""


class LoteDemoNaoEncontrado(ErroLoteDemo):
    """O UUID informado não corresponde a um lote existente."""


class EstadoLoteDemoInvalido(ErroLoteDemo):
    """O lote não está em um estado permitido para a operação."""


class EntidadeDemoNaoPermitida(ErroLoteDemo):
    """A entidade não está na whitelist de rastreamento e limpeza."""


class RegistroDemoNaoPertenceAoLote(ErroLoteDemo):
    """A chave não identifica um registro pertencente ao lote informado."""


class ManifestoDemoInconsistente(ErroLoteDemo):
    """O manifesto não corresponde exatamente aos registros do lote."""


class LoteDemoVazio(ErroLoteDemo):
    """O lote não possui registros rastreados para limpeza."""


@dataclass(frozen=True)
class _Entidade:
    tabela: str
    chave_primaria: tuple
    origem_sql: str
    ordem_limpeza: int
    max_pk: int = 2**31 - 1


_ENTIDADES = {
    "usuarios": _Entidade(
        "usuarios",
        ("id_usuario",),
        """
        FROM usuarios t
        WHERE t.origem_registro = 'demo'
          AND t.lote_demo_id = ?
        """,
        10,
    ),
    "dados_gestacao": _Entidade(
        "dados_gestacao",
        ("id_dados_gestacao",),
        """
        FROM dados_gestacao t
        JOIN usuarios u ON u.id_usuario = t.usuarios_id_usuario
        WHERE u.origem_registro = 'demo'
          AND u.lote_demo_id = ?
        """,
        9,
    ),
    "consultas": _Entidade(
        "consultas",
        ("id_consultas",),
        """
        FROM consultas t
        JOIN usuarios g ON g.id_usuario = t.usuarios_id_gestante
        JOIN usuarios p ON p.id_usuario = t.usuarios_id_profissional
        JOIN dados_gestacao dg
          ON dg.id_dados_gestacao = t.dados_gestacao_id_dados_gestacao
         AND dg.usuarios_id_usuario = t.usuarios_id_gestante
        WHERE g.origem_registro = 'demo'
          AND g.lote_demo_id = ?
          AND p.origem_registro = 'demo'
          AND p.lote_demo_id = ?
        """,
        8,
    ),
    "dados_gestacao_consulta": _Entidade(
        "dados_gestacao_consulta",
        ("id_dados_gestacao_consulta",),
        """
        FROM dados_gestacao_consulta t
        JOIN consultas c
          ON c.id_consultas = t.consultas_id_consultas
         AND c.usuarios_id_gestante = t.consultas_usuarios_id_gestante
         AND c.usuarios_id_profissional = t.consultas_usuarios_id_profissional
        JOIN usuarios g ON g.id_usuario = c.usuarios_id_gestante
        JOIN usuarios p ON p.id_usuario = c.usuarios_id_profissional
        WHERE g.origem_registro = 'demo'
          AND g.lote_demo_id = ?
          AND p.origem_registro = 'demo'
          AND p.lote_demo_id = ?
        """,
        6,
    ),
    "sinais_vitais": _Entidade(
        "sinais_vitais",
        ("id_sinais_vitais",),
        """
        FROM sinais_vitais t
        JOIN usuarios u ON u.id_usuario = t.usuarios_id_usuario
        WHERE u.origem_registro = 'demo'
          AND u.lote_demo_id = ?
        """,
        5,
    ),
    "alertas_clinicos": _Entidade(
        "alertas_clinicos",
        ("id_alertas_clinicos",),
        """
        FROM alertas_clinicos t
        JOIN usuarios u ON u.id_usuario = t.id_gestante
        WHERE u.origem_registro = 'demo'
          AND u.lote_demo_id = ?
        """,
        3,
    ),
    "chat_mensagens": _Entidade(
        "chat_mensagens",
        ("id_chat_mensagens",),
        """
        FROM chat_mensagens t
        JOIN usuarios u ON u.id_usuario = t.remetente
        WHERE u.origem_registro = 'demo'
          AND u.lote_demo_id = ?
        """,
        4,
    ),
    "dados_gestacao_has_vacinas": _Entidade(
        "dados_gestacao_has_vacinas",
        (
            "dados_gestacao_id_dados_gestacao",
            "dados_gestacao_usuarios_id_usuario",
            "vacinas_id_vacina",
        ),
        """
        FROM dados_gestacao_has_vacinas t
        JOIN dados_gestacao dg
          ON dg.id_dados_gestacao = t.dados_gestacao_id_dados_gestacao
         AND dg.usuarios_id_usuario = t.dados_gestacao_usuarios_id_usuario
        JOIN usuarios u ON u.id_usuario = dg.usuarios_id_usuario
        WHERE u.origem_registro = 'demo'
          AND u.lote_demo_id = ?
        """,
        2,
    ),
    "medicoes_prenatais": _Entidade(
        "medicoes_prenatais",
        ("id_medicao_prenatal",),
        """
        FROM medicoes_prenatais t
        JOIN usuarios u ON u.id_usuario = t.usuarios_id_usuario
        WHERE u.origem_registro = 'demo'
          AND u.lote_demo_id = ?
          AND (
              t.dados_gestacao_id_dados_gestacao IS NULL
              OR EXISTS (
                  SELECT 1
                  FROM dados_gestacao dg
                  JOIN usuarios gu ON gu.id_usuario = dg.usuarios_id_usuario
                  WHERE dg.id_dados_gestacao =
                        t.dados_gestacao_id_dados_gestacao
                    AND dg.usuarios_id_usuario = t.usuarios_id_usuario
                    AND gu.origem_registro = 'demo'
                    AND gu.lote_demo_id = ?
              )
          )
        """,
        1,
        2**64 - 1,
    ),
    "exames_laboratoriais": _Entidade(
        "exames_laboratoriais",
        ("id_exame_laboratorial",),
        """
        FROM exames_laboratoriais t
        JOIN usuarios u ON u.id_usuario = t.usuarios_id_usuario
        WHERE u.origem_registro = 'demo'
          AND u.lote_demo_id = ?
          AND (
              t.dados_gestacao_id_dados_gestacao IS NULL
              OR EXISTS (
                  SELECT 1
                  FROM dados_gestacao dg
                  JOIN usuarios gu ON gu.id_usuario = dg.usuarios_id_usuario
                  WHERE dg.id_dados_gestacao =
                        t.dados_gestacao_id_dados_gestacao
                    AND dg.usuarios_id_usuario = t.usuarios_id_usuario
                    AND gu.origem_registro = 'demo'
                    AND gu.lote_demo_id = ?
              )
          )
        """,
        1,
        2**64 - 1,
    ),
    "acompanhamentos_fetais": _Entidade(
        "acompanhamentos_fetais",
        ("id_acompanhamento_fetal",),
        """
        FROM acompanhamentos_fetais t
        JOIN dados_gestacao dg
          ON dg.id_dados_gestacao = t.dados_gestacao_id_dados_gestacao
        JOIN usuarios u ON u.id_usuario = dg.usuarios_id_usuario
        WHERE u.origem_registro = 'demo'
          AND u.lote_demo_id = ?
        """,
        0,
        2**64 - 1,
    ),
}

ENTIDADES_DEMO_PERMITIDAS = frozenset(_ENTIDADES)
_ORDEM_LIMPEZA = tuple(
    sorted(_ENTIDADES, key=lambda nome: _ENTIDADES[nome].ordem_limpeza)
)
_ESTADOS_LIMPEZA = frozenset(("active", "failed"))
_LIMITE_LOTES = 100
_MAX_INT_MYSQL = 2**31 - 1
_MAX_SEED_MYSQL = 2**64 - 1


def _validar_uuid_lote(id_lote):
    if not isinstance(id_lote, str):
        raise ValueError("O UUID do lote deve ser uma string canônica.")
    try:
        valido = str(uuid.UUID(id_lote)) == id_lote
    except (ValueError, AttributeError):
        valido = False
    if not valido:
        raise ValueError("O UUID do lote deve estar no formato canônico.")
    return id_lote


def _validar_versao_gerador(versao):
    if (
        not isinstance(versao, str)
        or not versao
        or len(versao) > 32
        or not versao.isascii()
    ):
        raise ValueError("A versão do gerador deve ter de 1 a 32 caracteres ASCII.")
    return versao


def _validar_seed(seed):
    if seed is not None and (
        isinstance(seed, bool)
        or not isinstance(seed, int)
        or not 0 <= seed <= _MAX_SEED_MYSQL
    ):
        raise ValueError("A seed deve ser um inteiro entre 0 e 2^64-1.")


def _obter_entidade(nome):
    try:
        return _ENTIDADES[nome]
    except (KeyError, TypeError) as erro:
        raise EntidadeDemoNaoPermitida(
            "A entidade não é permitida para rastreamento ou limpeza."
        ) from erro


def _validar_valor_chave(valor, maximo=_MAX_INT_MYSQL):
    if (
        isinstance(valor, bool)
        or not isinstance(valor, int)
        or not 1 <= valor <= maximo
    ):
        raise ValueError("As chaves primárias devem ser inteiros positivos.")
    return valor


def _serializar_chave(entidade, chave):
    if len(entidade.chave_primaria) == 1:
        valor = _validar_valor_chave(chave, entidade.max_pk)
        return str(valor), (valor,)

    if not isinstance(chave, dict) or set(chave) != set(entidade.chave_primaria):
        raise ValueError(
            "A chave primária composta deve informar exatamente suas colunas."
        )
    valores = {
        coluna: _validar_valor_chave(chave[coluna], entidade.max_pk)
        for coluna in entidade.chave_primaria
    }
    codificada = json.dumps(
        valores,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    return codificada, tuple(valores[coluna] for coluna in entidade.chave_primaria)


def _desserializar_chave(entidade, valor):
    if len(entidade.chave_primaria) == 1:
        if not isinstance(valor, str) or re.fullmatch(r"[1-9][0-9]*", valor) is None:
            raise ManifestoDemoInconsistente(
                "O manifesto contém uma chave primária inválida."
            )
        try:
            chave = int(valor)
            _validar_valor_chave(chave, entidade.max_pk)
        except ValueError as erro:
            raise ManifestoDemoInconsistente(
                "O manifesto contém uma chave primária inválida."
            ) from erro
        if str(chave) != valor:
            raise ManifestoDemoInconsistente(
                "O manifesto contém uma chave primária não canônica."
            )
        return (chave,)

    try:
        dados = json.loads(valor)
        serializada, valores = _serializar_chave(entidade, dados)
    except (TypeError, ValueError, json.JSONDecodeError) as erro:
        raise ManifestoDemoInconsistente(
            "O manifesto contém uma chave composta inválida."
        ) from erro
    if serializada != valor:
        raise ManifestoDemoInconsistente(
            "O manifesto contém uma chave composta não canônica."
        )
    return valores


def _cursor(connection, query, parametros=()):
    return connection.execute(query, parametros)


def _fetchone(connection, query, parametros=()):
    cursor = _cursor(connection, query, parametros)
    try:
        return cursor.fetchone()
    finally:
        cursor.close()


def _fetchall(connection, query, parametros=()):
    cursor = _cursor(connection, query, parametros)
    try:
        return cursor.fetchall()
    finally:
        cursor.close()


def _execute(connection, query, parametros=()):
    cursor = _cursor(connection, query, parametros)
    try:
        return cursor.rowcount, cursor.lastrowid
    finally:
        cursor.close()


@contextmanager
def _conexao():
    connection = DatabaseConnection.get_connection()
    try:
        yield connection
    finally:
        connection.close()


@contextmanager
def _transacao():
    connection = DatabaseConnection.get_connection()
    try:
        _execute(connection, "START TRANSACTION")
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def _buscar_lote(connection, id_lote, bloquear=False):
    sufixo = " FOR UPDATE" if bloquear else ""
    return _fetchone(
        connection,
        """
        SELECT id_lote_demo, status, generator_version, seed, created_at,
               completed_at
        FROM demo_lotes
        WHERE id_lote_demo = ?
        """ + sufixo,
        (id_lote,),
    )


def _lote_para_dict(linha):
    return {
        "id_lote_demo": linha[0],
        "status": linha[1],
        "generator_version": linha[2],
        "seed": linha[3],
        "created_at": linha[4],
        "completed_at": linha[5],
    }


def _exigir_lote(connection, id_lote, bloquear=False):
    linha = _buscar_lote(connection, id_lote, bloquear)
    if linha is None:
        raise LoteDemoNaoEncontrado("O lote de demonstração não existe.")
    return linha


def criar_lote_demo(generator_version, seed=None):
    """Cria um lote vazio em estado planned e retorna seu UUID."""
    versao = _validar_versao_gerador(generator_version)
    _validar_seed(seed)
    id_lote = str(uuid.uuid4())
    with _transacao() as connection:
        _execute(
            connection,
            """
            INSERT INTO demo_lotes
                (id_lote_demo, status, generator_version, seed)
            VALUES (?, 'planned', ?, ?)
            """,
            (id_lote, versao, seed),
        )
    return id_lote


def obter_lote_demo(id_lote):
    """Consulta um lote pelo UUID completo; retorna None se não existir."""
    id_lote = _validar_uuid_lote(id_lote)
    with _conexao() as connection:
        linha = _buscar_lote(connection, id_lote)
    return _lote_para_dict(linha) if linha else None


def listar_lotes_demo(limite=50):
    """Lista lotes mais recentes, limitando a consulta a no máximo 100."""
    if (
        isinstance(limite, bool)
        or not isinstance(limite, int)
        or not 1 <= limite <= _LIMITE_LOTES
    ):
        raise ValueError("O limite deve estar entre 1 e 100.")
    with _conexao() as connection:
        linhas = _fetchall(
            connection,
            """
            SELECT id_lote_demo, status, generator_version, seed, created_at,
                   completed_at
            FROM demo_lotes
            ORDER BY created_at DESC, id_lote_demo DESC
            LIMIT ?
            """,
            (limite,),
        )
    return [_lote_para_dict(linha) for linha in linhas]


def _transicionar_lote(id_lote, estado_esperado, novo_estado):
    id_lote = _validar_uuid_lote(id_lote)
    with _transacao() as connection:
        linha = _exigir_lote(connection, id_lote, bloquear=True)
        estado_atual = linha[1]
        if estado_atual != estado_esperado:
            raise EstadoLoteDemoInvalido(
                f"Transição de lote não permitida: {estado_atual} -> {novo_estado}."
            )

        rowcount, _ = _execute(
            connection,
            """
            UPDATE demo_lotes
            SET status = ?
            WHERE id_lote_demo = ? AND status = ?
            """,
            (novo_estado, id_lote, estado_atual),
        )
        if rowcount != 1:
            raise EstadoLoteDemoInvalido(
                "O estado do lote mudou durante a operação."
            )


def iniciar_lote_demo(id_lote):
    """Transiciona um lote planejado para generating."""
    _transicionar_lote(id_lote, "planned", "generating")


def concluir_lote_demo(id_lote):
    """Marca como active um lote cuja geração terminou."""
    id_lote = _validar_uuid_lote(id_lote)
    with _transacao() as connection:
        linha = _exigir_lote(connection, id_lote, bloquear=True)
        if linha[1] != "generating":
            raise EstadoLoteDemoInvalido(
                "Só lotes generating podem ser concluídos."
            )
        _validar_manifesto_completo(connection, id_lote)
        rowcount, _ = _execute(
            connection,
            """
            UPDATE demo_lotes
            SET status = 'active', completed_at = CURRENT_TIMESTAMP
            WHERE id_lote_demo = ? AND status = 'generating'
            """,
            (id_lote,),
        )
        if rowcount != 1:
            raise EstadoLoteDemoInvalido(
                "O estado do lote mudou durante a conclusão."
            )


def falhar_lote_demo(id_lote):
    """Marca como failed um lote cuja geração não foi concluída."""
    _transicionar_lote(id_lote, "generating", "failed")


def _validar_estado_para_registro(connection, id_lote):
    linha = _exigir_lote(connection, id_lote, bloquear=True)
    if linha[1] != "generating":
        raise EstadoLoteDemoInvalido(
            "Só é permitido registrar entidades durante a geração do lote."
        )



def bloquear_lote_para_registro(connection, id_lote):
    """
    Bloqueia o lote e valida seu estado dentro da transacao do chamador.

    Nao abre conexao, nao inicia transacao e nao executa commit.
    """
    id_lote = _validar_uuid_lote(id_lote)
    _validar_estado_para_registro(connection, id_lote)


def _consulta_chaves(entidade, bloquear=False):
    colunas = ", ".join(f"t.{coluna}" for coluna in entidade.chave_primaria)
    ordenacao = ", ".join(f"t.{coluna}" for coluna in entidade.chave_primaria)
    sufixo = " FOR UPDATE" if bloquear else ""
    return (
        f"SELECT {colunas} {entidade.origem_sql} "
        f"ORDER BY {ordenacao}{sufixo}"
    )


def _consulta_existe_chave(entidade):
    condicoes = " AND ".join(
        f"t.{coluna} = ?" for coluna in entidade.chave_primaria
    )
    return f"SELECT 1 {entidade.origem_sql} AND {condicoes} FOR UPDATE"


def _tabelas_clinicas_existentes(connection):
    tabelas = (
        "medicoes_prenatais",
        "exames_laboratoriais",
        "acompanhamentos_fetais",
    )
    placeholders = ", ".join("?" for _ in tabelas)
    return {
        linha[0]
        for linha in _fetchall(
            connection,
            f"""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = DATABASE()
              AND table_type = 'BASE TABLE'
              AND table_name IN ({placeholders})
            """,
            tabelas,
        )
    }


def _registrar_registro_na_conexao(
    connection,
    id_lote,
    nome_entidade,
    entidade,
    chave_serializada,
    valores_chave,
):
    _validar_estado_para_registro(connection, id_lote)
    parametros = (id_lote,) * entidade.origem_sql.count("?") + valores_chave
    if _fetchone(
        connection,
        _consulta_existe_chave(entidade),
        parametros,
    ) is None:
        raise RegistroDemoNaoPertenceAoLote(
            "A chave não existe ou não pertence ao lote informado."
        )
    _execute(
        connection,
        """
        INSERT INTO demo_lote_registros
            (id_lote_demo, tipo_registro, chave_primaria)
        VALUES (?, ?, ?)
        """,
        (id_lote, nome_entidade, chave_serializada),
    )


def registrar_registro_demo(
    id_lote,
    nome_entidade,
    chave_primaria,
    connection=None,
):
    """
    Registra uma chave do lote; pode compartilhar a transação do chamador.

    Quando connection é fornecida, o chamador controla commit e rollback.
    """
    id_lote = _validar_uuid_lote(id_lote)
    entidade = _obter_entidade(nome_entidade)
    chave_serializada, valores_chave = _serializar_chave(
        entidade,
        chave_primaria,
    )
    if connection is None:
        with _transacao() as connection:
            _registrar_registro_na_conexao(
                connection,
                id_lote,
                nome_entidade,
                entidade,
                chave_serializada,
                valores_chave,
            )
    else:
        _registrar_registro_na_conexao(
            connection,
            id_lote,
            nome_entidade,
            entidade,
            chave_serializada,
            valores_chave,
        )


def listar_registros_lote_demo(id_lote):
    """Lista somente as chaves do manifesto associadas ao UUID informado."""
    id_lote = _validar_uuid_lote(id_lote)
    with _conexao() as connection:
        if _buscar_lote(connection, id_lote) is None:
            raise LoteDemoNaoEncontrado("O lote de demonstração não existe.")
        linhas = _fetchall(
            connection,
            """
            SELECT tipo_registro, chave_primaria, registrado_em
            FROM demo_lote_registros
            WHERE id_lote_demo = ?
            ORDER BY tipo_registro, chave_primaria
            """,
            (id_lote,),
        )
    return [
        {
            "tipo_registro": linha[0],
            "chave_primaria": linha[1],
            "registrado_em": linha[2],
        }
        for linha in linhas
    ]


def _chaves_pertencentes(connection, id_lote, entidade, bloquear=True):
    parametros = (id_lote,) * entidade.origem_sql.count("?")
    linhas = _fetchall(
        connection,
        _consulta_chaves(entidade, bloquear),
        parametros,
    )
    return {
        _serializar_chave(
            entidade,
            (
                {coluna: linha[indice] for indice, coluna in enumerate(entidade.chave_primaria)}
                if len(entidade.chave_primaria) > 1
                else linha[0]
            ),
        )[0]
        for linha in linhas
    }


def _ler_manifesto(connection, id_lote):
    linhas = _fetchall(
        connection,
        """
        SELECT tipo_registro, chave_primaria
        FROM demo_lote_registros
        WHERE id_lote_demo = ?
        ORDER BY tipo_registro, chave_primaria
        FOR UPDATE
        """,
        (id_lote,),
    )
    manifesto_por_entidade = {nome: set() for nome in _ORDEM_LIMPEZA}
    for nome, chave in linhas:
        entidade = _obter_entidade(nome)
        _desserializar_chave(entidade, chave)
        if chave in manifesto_por_entidade[nome]:
            raise ManifestoDemoInconsistente(
                "O manifesto contém chaves duplicadas."
            )
        manifesto_por_entidade[nome].add(chave)
    return manifesto_por_entidade


def _validar_manifesto_completo(connection, id_lote):
    tabelas_clinicas = _tabelas_clinicas_existentes(connection)
    _validar_relacoes_clinicas_demo(
        connection,
        id_lote,
        tabelas_clinicas,
    )
    manifesto_por_entidade = _ler_manifesto(connection, id_lote)
    for nome in _ORDEM_LIMPEZA:
        entidade = _ENTIDADES[nome]
        if (
            entidade.tabela
            in {
                "medicoes_prenatais",
                "exames_laboratoriais",
                "acompanhamentos_fetais",
            }
            and entidade.tabela not in tabelas_clinicas
        ):
            if manifesto_por_entidade[nome]:
                raise ManifestoDemoInconsistente(
                    f"O manifesto referencia {nome}, mas a tabela não existe."
                )
            continue
        chaves_atuais = _chaves_pertencentes(
            connection,
            id_lote,
            entidade,
        )
        if chaves_atuais != manifesto_por_entidade[nome]:
            raise ManifestoDemoInconsistente(
                f"O manifesto não corresponde aos registros de {nome}."
            )
    return manifesto_por_entidade


def _validar_relacoes_clinicas_demo(
    connection,
    id_lote,
    tabelas_clinicas,
):
    for tabela, fk_gestacao in (
        ("medicoes_prenatais", "dados_gestacao_id_dados_gestacao"),
        ("exames_laboratoriais", "dados_gestacao_id_dados_gestacao"),
    ):
        if tabela not in tabelas_clinicas:
            continue
        linha = _fetchone(
            connection,
            f"""
            SELECT 1
            FROM `{tabela}` t
            JOIN usuarios u ON u.id_usuario = t.usuarios_id_usuario
            WHERE u.origem_registro = 'demo'
              AND u.lote_demo_id = ?
              AND t.`{fk_gestacao}` IS NOT NULL
              AND NOT EXISTS (
                  SELECT 1
                  FROM dados_gestacao dg
                  JOIN usuarios gu ON gu.id_usuario = dg.usuarios_id_usuario
                  WHERE dg.id_dados_gestacao = t.`{fk_gestacao}`
                    AND dg.usuarios_id_usuario = t.usuarios_id_usuario
                    AND gu.origem_registro = 'demo'
                    AND gu.lote_demo_id = ?
              )
            LIMIT 1
            """,
            (id_lote, id_lote),
        )
        if linha is not None:
            raise ManifestoDemoInconsistente(
                f"Há registros de {tabela} vinculados a outra gestação "
                "ou lote."
            )


def limpar_lote_demo(id_lote):
    """
    Remove somente registros cujo manifesto e propriedade coincidam com o lote.

    Mantém o manifesto como histórico após a limpeza. Qualquer divergência ou
    falha de chave estrangeira reverte toda a transação.
    """
    id_lote = _validar_uuid_lote(id_lote)
    contagens = {nome: 0 for nome in _ORDEM_LIMPEZA}

    with _transacao() as connection:
        linha = _exigir_lote(connection, id_lote, bloquear=True)
        estado_atual = linha[1]
        if estado_atual not in _ESTADOS_LIMPEZA:
            raise EstadoLoteDemoInvalido(
                "Só lotes active ou failed podem ser limpos."
            )

        rowcount, _ = _execute(
            connection,
            """
            UPDATE demo_lotes
            SET status = 'cleaning'
            WHERE id_lote_demo = ? AND status = ?
            """,
            (id_lote, estado_atual),
        )
        if rowcount != 1:
            raise EstadoLoteDemoInvalido(
                "O estado do lote mudou durante a limpeza."
            )

        manifesto_por_entidade = _validar_manifesto_completo(
            connection,
            id_lote,
        )

        total_registros = sum(map(len, manifesto_por_entidade.values()))
        if total_registros == 0:
            raise LoteDemoVazio(
                "O lote não possui registros rastreados para limpar."
            )

        for nome in _ORDEM_LIMPEZA:
            entidade = _ENTIDADES[nome]
            for chave in sorted(manifesto_por_entidade[nome]):
                valores = _desserializar_chave(entidade, chave)
                condicoes = " AND ".join(
                    f"{coluna} = ?" for coluna in entidade.chave_primaria
                )
                rowcount, _ = _execute(
                    connection,
                    f"DELETE FROM {entidade.tabela} WHERE {condicoes}",
                    valores,
                )
                if rowcount != 1:
                    raise ManifestoDemoInconsistente(
                        f"O registro de {nome} mudou durante a limpeza."
                    )
                contagens[nome] += 1

        rowcount, _ = _execute(
            connection,
            """
            UPDATE demo_lotes
            SET status = 'cleaned'
            WHERE id_lote_demo = ? AND status = 'cleaning'
            """,
            (id_lote,),
        )
        if rowcount != 1:
            raise EstadoLoteDemoInvalido(
                "Não foi possível concluir o estado de limpeza do lote."
            )

    return contagens
