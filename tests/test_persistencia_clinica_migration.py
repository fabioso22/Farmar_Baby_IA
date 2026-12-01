import migrations.persistencia_clinica as migration
import pytest


class ConexaoSimulada:
    def __init__(self):
        self.executadas = []
        self.commits = 0
        self.fechada = False

    def close(self):
        self.fechada = True

    def commit(self):
        self.commits += 1


def _mockar_estado_rollback(
    monkeypatch,
    connection,
    tabelas,
    estruturas,
    manifesto=(),
):
    monkeypatch.setattr(
        migration.DatabaseConnection,
        "get_connection",
        lambda: connection,
    )
    monkeypatch.setattr(
        migration,
        "_tabelas_existentes",
        lambda _connection: set(tabelas),
    )
    monkeypatch.setattr(
        migration,
        "_info_indice",
        lambda _connection, tabela, indice: (
            (["id_dados_gestacao", "usuarios_id_usuario"], True)
            if tabela == "dados_gestacao"
            and indice == migration._INDICE_GESTACAO_USUARIO
            and (
                f"index:dados_gestacao:{migration._INDICE_GESTACAO_USUARIO}"
                in estruturas
            )
            else None
        ),
    )
    monkeypatch.setattr(
        migration,
        "_validar_tabela_registro",
        lambda _connection: None,
    )
    monkeypatch.setattr(
        migration,
        "_estruturas_registradas",
        lambda _connection: set(estruturas),
    )
    monkeypatch.setattr(
        migration,
        "_manifesto_clinico",
        lambda _connection: list(manifesto),
    )
    monkeypatch.setattr(
        migration,
        "_comentario_tabela",
        lambda _connection, _tabela: migration._COMENTARIO_MIGRATION,
    )
    monkeypatch.setattr(
        migration,
        "_validar_tabela",
        lambda _connection, _tabela: None,
    )
    monkeypatch.setattr(
        migration,
        "_fetchall",
        lambda _connection, query, parametros=(): (
            [(0,)] if query.lstrip().startswith("SELECT COUNT(*)") else []
        ),
    )
    monkeypatch.setattr(
        migration,
        "_referencias_entrantes",
        lambda _connection, _tabela: [],
    )
    monkeypatch.setattr(
        migration,
        "_referencias_composite_gestacao",
        lambda _connection: set(),
    )

    def executar(_connection, query, parametros=()):
        connection.executadas.append((" ".join(query.split()), parametros))

    monkeypatch.setattr(migration, "_execute", executar)


def test_ddl_define_integridade_composta_e_ownership_explicito():
    assert "ADD UNIQUE KEY uq_dados_gestacao_usuario" in (
        migration._DDL_INDICE_GESTACAO_USUARIO
    )
    for tabela, fk in (
        ("medicoes_prenatais", "fk_medicoes_gestacao_usuario"),
        ("exames_laboratoriais", "fk_exames_gestacao_usuario"),
    ):
        ddl = migration._DDL[tabela]
        assert f"CONSTRAINT {fk}" in ddl
        assert "FOREIGN KEY (" in ddl
        assert "dados_gestacao_id_dados_gestacao" in ddl
        assert "usuarios_id_usuario" in ddl
        assert "REFERENCES dados_gestacao" in ddl
        assert migration._COMENTARIO_MIGRATION in ddl

    assert "REFERENCES dados_gestacao (id_dados_gestacao)" in (
        migration._DDL["acompanhamentos_fetais"]
    )
    assert "demo_lote_registros" not in migration._DDL["acompanhamentos_fetais"]


def _linhas_fk_composta(
    nome_constraint="fk_medicoes_gestacao_usuario",
    schema_referenciado="farmar_test",
    tabela_referenciada="dados_gestacao",
    colunas_origem=(
        "dados_gestacao_id_dados_gestacao",
        "usuarios_id_usuario",
    ),
    colunas_referenciadas=(
        "id_dados_gestacao",
        "usuarios_id_usuario",
    ),
):
    return [
        (
            nome_constraint,
            posicao,
            coluna_origem,
            schema_referenciado,
            tabela_referenciada,
            coluna_referenciada,
        )
        for posicao, (coluna_origem, coluna_referenciada) in enumerate(
            zip(colunas_origem, colunas_referenciadas),
            start=1,
        )
    ]


def _validar_fk_com_linhas(monkeypatch, linhas, tabela, nome_constraint):
    def fetchall(_connection, query, parametros=()):
        if query == "SELECT DATABASE()":
            return [("farmar_test",)]
        assert all(
            coluna in query
            for coluna in (
                "constraint_name",
                "ordinal_position",
                "column_name",
                "referenced_table_schema",
                "referenced_table_name",
                "referenced_column_name",
            )
        )
        assert parametros == (tabela,)
        return linhas

    monkeypatch.setattr(migration, "_fetchall", fetchall)
    migration._validar_fk_composta(
        object(),
        tabela,
        nome_constraint,
        (
            "dados_gestacao_id_dados_gestacao",
            "usuarios_id_usuario",
        ),
        "dados_gestacao",
        ("id_dados_gestacao", "usuarios_id_usuario"),
    )


@pytest.mark.parametrize(
    ("tabela", "nome_constraint"),
    [
        ("medicoes_prenatais", "fk_medicoes_gestacao_usuario"),
        ("exames_laboratoriais", "fk_exames_gestacao_usuario"),
    ],
)
def test_fk_composta_correta_e_aceita(monkeypatch, tabela, nome_constraint):
    _validar_fk_com_linhas(
        monkeypatch,
        _linhas_fk_composta(nome_constraint=nome_constraint),
        tabela,
        nome_constraint,
    )


def test_duas_fk_separadas_nao_sao_aceitas_como_fk_composta(monkeypatch):
    linhas = _linhas_fk_composta(
        nome_constraint="fk_medicoes_gestacao_separada"
    )[:1] + _linhas_fk_composta(
        nome_constraint="fk_medicoes_usuario_separada",
        colunas_origem=("usuarios_id_usuario",),
        colunas_referenciadas=("usuarios_id_usuario",),
    )

    with pytest.raises(migration.MigrationError, match="composta"):
        _validar_fk_com_linhas(
            monkeypatch,
            linhas,
            "medicoes_prenatais",
            "fk_medicoes_gestacao_usuario",
        )


def test_fk_composta_com_ordem_incorreta_e_rejeitada(monkeypatch):
    linhas = _linhas_fk_composta(
        colunas_origem=(
            "usuarios_id_usuario",
            "dados_gestacao_id_dados_gestacao",
        ),
        colunas_referenciadas=(
            "usuarios_id_usuario",
            "id_dados_gestacao",
        ),
    )

    with pytest.raises(migration.MigrationError, match="incompatível"):
        _validar_fk_com_linhas(
            monkeypatch,
            linhas,
            "medicoes_prenatais",
            "fk_medicoes_gestacao_usuario",
        )


@pytest.mark.parametrize(
    ("schema_referenciado", "tabela_referenciada"),
    [
        ("outro_schema", "dados_gestacao"),
        ("farmar_test", "outra_tabela"),
    ],
)
def test_fk_composta_para_tabela_ou_schema_diferente_e_rejeitada(
    monkeypatch,
    schema_referenciado,
    tabela_referenciada,
):
    linhas = _linhas_fk_composta(
        schema_referenciado=schema_referenciado,
        tabela_referenciada=tabela_referenciada,
    )

    with pytest.raises(migration.MigrationError, match="incompatível"):
        _validar_fk_com_linhas(
            monkeypatch,
            linhas,
            "medicoes_prenatais",
            "fk_medicoes_gestacao_usuario",
        )


def test_validar_estrutura_exige_fk_composta_nomeada_e_ordenada(monkeypatch):
    chamadas = []
    chaves_simples = {
        "medicoes_prenatais": {
            ("usuarios_id_usuario", "usuarios", "id_usuario"),
        },
        "exames_laboratoriais": {
            ("usuarios_id_usuario", "usuarios", "id_usuario"),
        },
        "acompanhamentos_fetais": {
            (
                "dados_gestacao_id_dados_gestacao",
                "dados_gestacao",
                "id_dados_gestacao",
            ),
        },
    }
    monkeypatch.setattr(
        migration,
        "_colunas",
        lambda _connection, tabela: migration._COLUNAS_ESPERADAS[tabela],
    )
    monkeypatch.setattr(migration, "_validar_tabela", lambda *_args: None)
    monkeypatch.setattr(
        migration,
        "_possui_indice_unico_composto",
        lambda *_args: True,
    )
    monkeypatch.setattr(
        migration,
        "_chaves_estrangeiras",
        lambda _connection, tabela: chaves_simples[tabela],
    )
    monkeypatch.setattr(
        migration,
        "_regras_chaves_estrangeiras",
        lambda _connection, _tabela: {
            (nome, "RESTRICT", "CASCADE")
            for nome in (
                "fk_medicoes_usuario",
                "fk_medicoes_gestacao_usuario",
                "fk_exames_usuario",
                "fk_exames_gestacao_usuario",
                "fk_fetal_gestacao",
            )
        },
    )

    def validar_composta(
        _connection,
        tabela,
        nome_constraint,
        colunas_origem,
        tabela_referenciada,
        colunas_referenciadas,
    ):
        chamadas.append(
            (
                tabela,
                nome_constraint,
                colunas_origem,
                tabela_referenciada,
                colunas_referenciadas,
            )
        )

    monkeypatch.setattr(migration, "_validar_fk_composta", validar_composta)

    migration._validar_estrutura(object())

    assert chamadas == [
        (
            "medicoes_prenatais",
            "fk_medicoes_gestacao_usuario",
            ("dados_gestacao_id_dados_gestacao", "usuarios_id_usuario"),
            "dados_gestacao",
            ("id_dados_gestacao", "usuarios_id_usuario"),
        ),
        (
            "exames_laboratoriais",
            "fk_exames_gestacao_usuario",
            ("dados_gestacao_id_dados_gestacao", "usuarios_id_usuario"),
            "dados_gestacao",
            ("id_dados_gestacao", "usuarios_id_usuario"),
        ),
    ]


def test_rollback_recusa_tabela_preexistente_sem_registro_de_propriedade(
    monkeypatch,
):
    connection = ConexaoSimulada()
    _mockar_estado_rollback(
        monkeypatch,
        connection,
        tabelas={"farmar_migration_structures", "medicoes_prenatais"},
        estruturas=set(),
    )

    try:
        migration.rollback()
    except migration.MigrationError as erro:
        assert "não estão registradas" in str(erro)
    else:
        raise AssertionError("Rollback deveria recusar estrutura sem ownership.")

    assert connection.executadas == []
    assert connection.fechada


def test_rollback_recusa_tabela_sem_ledger_de_ownership(monkeypatch):
    connection = ConexaoSimulada()
    _mockar_estado_rollback(
        monkeypatch,
        connection,
        tabelas={"medicoes_prenatais"},
        estruturas=set(),
    )
    monkeypatch.setattr(
        migration,
        "_tabelas_existentes",
        lambda _connection: {"medicoes_prenatais"},
    )
    monkeypatch.setattr(
        migration,
        "_info_indice",
        lambda *_args: None,
    )

    try:
        migration.rollback()
    except migration.MigrationError as erro:
        assert "não há registro" in str(erro)
    else:
        raise AssertionError("Rollback deveria exigir prova de propriedade.")

    assert connection.executadas == []


def test_rollback_recusa_tabela_sem_ownership_mesmo_com_ledger_proprio(
    monkeypatch,
):
    connection = ConexaoSimulada()
    _mockar_estado_rollback(
        monkeypatch,
        connection,
        tabelas={"farmar_migration_structures", "medicoes_prenatais"},
        estruturas={"table:farmar_migration_structures"},
    )

    try:
        migration.rollback()
    except migration.MigrationError as erro:
        assert "tabelas existentes sem registro" in str(erro)
    else:
        raise AssertionError("Rollback deveria recusar tabela sem ownership.")

    assert connection.executadas == []


def test_rollback_recusa_indice_sem_ownership_mesmo_com_ledger_proprio(
    monkeypatch,
):
    connection = ConexaoSimulada()
    _mockar_estado_rollback(
        monkeypatch,
        connection,
        tabelas={"farmar_migration_structures", "dados_gestacao"},
        estruturas={"table:farmar_migration_structures"},
    )
    monkeypatch.setattr(
        migration,
        "_info_indice",
        lambda *_args: (
            ["id_dados_gestacao", "usuarios_id_usuario"],
            True,
        ),
    )

    try:
        migration.rollback()
    except migration.MigrationError as erro:
        assert "índice de gestação existe sem" in str(erro)
    else:
        raise AssertionError("Rollback deveria recusar índice sem ownership.")

    assert connection.executadas == []


def test_rollback_recusa_manifesto_com_registro_clinico(monkeypatch):
    connection = ConexaoSimulada()
    _mockar_estado_rollback(
        monkeypatch,
        connection,
        tabelas={
            "farmar_migration_structures",
            "medicoes_prenatais",
            "dados_gestacao",
        },
        estruturas={"table:medicoes_prenatais"},
        manifesto=[("medicoes_prenatais", 1)],
    )

    try:
        migration.rollback()
    except migration.MigrationError as erro:
        assert "manifesto demo" in str(erro)
    else:
        raise AssertionError("Rollback deveria preservar o manifesto.")

    assert connection.executadas == []
    assert connection.fechada


def test_rollback_remove_somente_estruturas_proprias_e_vazias(monkeypatch):
    connection = ConexaoSimulada()
    tabelas = {
        "farmar_migration_structures",
        "dados_gestacao",
        *migration._TABELAS_CLINICAS,
    }
    estruturas = {
        *(f"table:{tabela}" for tabela in migration._TABELAS_CLINICAS),
        f"index:dados_gestacao:{migration._INDICE_GESTACAO_USUARIO}",
    }
    _mockar_estado_rollback(
        monkeypatch,
        connection,
        tabelas=tabelas,
        estruturas=estruturas,
    )

    migration.rollback()

    sql = [query for query, _ in connection.executadas]
    exclusoes = [query for query in sql if query.startswith("DROP TABLE")]
    assert exclusoes == [
        "DROP TABLE `acompanhamentos_fetais`",
        "DROP TABLE `exames_laboratoriais`",
        "DROP TABLE `medicoes_prenatais`",
    ]
    assert sql[3] == (
        "ALTER TABLE dados_gestacao "
        "DROP INDEX `uq_dados_gestacao_usuario`"
    )
    assert sql[4].startswith("DELETE FROM `farmar_migration_structures`")
    assert connection.commits == 1
    assert connection.fechada


def test_rollback_remove_ledger_proprio_somente_quando_nao_compartilhado(
    monkeypatch,
):
    connection = ConexaoSimulada()
    _mockar_estado_rollback(
        monkeypatch,
        connection,
        tabelas={"farmar_migration_structures", "dados_gestacao"},
        estruturas={"table:farmar_migration_structures"},
    )
    monkeypatch.setattr(
        migration,
        "_fetchall",
        lambda _connection, query, parametros=(): (
            [(1,)]
            if query.lstrip().startswith("SELECT COUNT(*)")
            else []
        ),
    )

    migration.rollback()

    assert connection.executadas == [
        ("DROP TABLE `farmar_migration_structures`", ())
    ]
    assert connection.fechada


def test_rollback_preserva_ledger_proprio_que_ja_foi_compartilhado(
    monkeypatch,
):
    connection = ConexaoSimulada()
    _mockar_estado_rollback(
        monkeypatch,
        connection,
        tabelas={"farmar_migration_structures", "dados_gestacao"},
        estruturas={"table:farmar_migration_structures"},
    )
    monkeypatch.setattr(
        migration,
        "_fetchall",
        lambda _connection, query, parametros=(): (
            [(2,)]
            if query.lstrip().startswith("SELECT COUNT(*)")
            else []
        ),
    )

    migration.rollback()

    assert connection.executadas == [
        (
            "DELETE FROM `farmar_migration_structures` "
            "WHERE migration_id = ? AND structure_name IN (?)",
            (
                migration._ID_MIGRATION,
                "table:farmar_migration_structures",
            ),
        )
    ]
    assert connection.fechada


def test_rollback_recusa_fk_entrante_antes_de_remover_estruturas(monkeypatch):
    connection = ConexaoSimulada()
    _mockar_estado_rollback(
        monkeypatch,
        connection,
        tabelas={
            "farmar_migration_structures",
            "medicoes_prenatais",
            "dados_gestacao",
        },
        estruturas={"table:medicoes_prenatais"},
    )
    monkeypatch.setattr(
        migration,
        "_referencias_entrantes",
        lambda _connection, _tabela: [("tabela_externa", "fk_externa")],
    )

    try:
        migration.rollback()
    except migration.MigrationError as erro:
        assert "FKs entrantes" in str(erro)
    else:
        raise AssertionError("Rollback deveria recusar FK externa.")

    assert connection.executadas == []
