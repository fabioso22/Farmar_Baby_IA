"""Migration aditiva para armazenar medições e acompanhamento clínico."""

import argparse
import sys

from config_database import DatabaseConnection


_TABELAS_CLINICAS = (
    "medicoes_prenatais",
    "exames_laboratoriais",
    "acompanhamentos_fetais",
)

_ID_MIGRATION = "persistencia_clinica_v1"
_TABELA_REGISTRO = "farmar_migration_structures"
_COMENTARIO_MIGRATION = "farmar:persistencia_clinica:v1"
_INDICE_GESTACAO_USUARIO = "uq_dados_gestacao_usuario"
_ESTRUTURAS_MIGRATION = tuple(
    f"table:{tabela}" for tabela in _TABELAS_CLINICAS
) + (
    f"index:dados_gestacao:{_INDICE_GESTACAO_USUARIO}",
    f"table:{_TABELA_REGISTRO}",
)

_PREREQUISITOS = (
    "usuarios",
    "dados_gestacao",
    "demo_lotes",
    "demo_lote_registros",
)

_DDL_REGISTRO = """
    CREATE TABLE IF NOT EXISTS farmar_migration_structures (
        migration_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        structure_name VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        registered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (migration_id, structure_name)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

_DDL_INDICE_GESTACAO_USUARIO = """
    ALTER TABLE dados_gestacao
    ADD UNIQUE KEY uq_dados_gestacao_usuario
        (id_dados_gestacao, usuarios_id_usuario)
"""

_DDL = {
    "medicoes_prenatais": """
        CREATE TABLE IF NOT EXISTS medicoes_prenatais (
            id_medicao_prenatal BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            usuarios_id_usuario INT NOT NULL,
            dados_gestacao_id_dados_gestacao INT NULL,
            registrado_em DATETIME NOT NULL,
            semana_gestacional TINYINT UNSIGNED NULL,
            peso_kg DOUBLE NULL,
            pressao_sistolica SMALLINT UNSIGNED NULL,
            pressao_diastolica SMALLINT UNSIGNED NULL,
            id_origem_local CHAR(32)
                CHARACTER SET ascii COLLATE ascii_bin NULL,
            criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            atualizado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (id_medicao_prenatal),
            UNIQUE KEY uq_medicoes_usuario_origem
                (usuarios_id_usuario, id_origem_local),
            KEY idx_medicoes_usuario_data
                (usuarios_id_usuario, registrado_em),
            KEY idx_medicoes_gestacao_usuario
                (dados_gestacao_id_dados_gestacao, usuarios_id_usuario),
            KEY idx_medicoes_gestacao_data
                (dados_gestacao_id_dados_gestacao, registrado_em),
            CONSTRAINT fk_medicoes_usuario
                FOREIGN KEY (usuarios_id_usuario)
                REFERENCES usuarios (id_usuario)
                ON UPDATE CASCADE ON DELETE RESTRICT,
            CONSTRAINT fk_medicoes_gestacao_usuario
                FOREIGN KEY (
                    dados_gestacao_id_dados_gestacao,
                    usuarios_id_usuario
                )
                REFERENCES dados_gestacao (
                    id_dados_gestacao,
                    usuarios_id_usuario
                )
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:persistencia_clinica:v1'
    """,
    "exames_laboratoriais": """
        CREATE TABLE IF NOT EXISTS exames_laboratoriais (
            id_exame_laboratorial BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            usuarios_id_usuario INT NOT NULL,
            dados_gestacao_id_dados_gestacao INT NULL,
            tipo_exame VARCHAR(100) NOT NULL,
            solicitado_em DATE NOT NULL,
            coletado_em DATE NULL,
            resultado_textual TEXT NULL,
            resultado_numerico DECIMAL(14,4) NULL,
            unidade VARCHAR(32) NULL,
            referencia VARCHAR(150) NULL,
            status ENUM(
                'solicitado', 'coletado', 'resultado_disponivel', 'cancelado'
            ) NOT NULL DEFAULT 'solicitado',
            criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            atualizado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (id_exame_laboratorial),
            KEY idx_exames_usuario_data
                (usuarios_id_usuario, solicitado_em),
            KEY idx_exames_gestacao_usuario
                (dados_gestacao_id_dados_gestacao, usuarios_id_usuario),
            KEY idx_exames_gestacao_data
                (dados_gestacao_id_dados_gestacao, solicitado_em),
            KEY idx_exames_status_data (status, solicitado_em),
            CONSTRAINT fk_exames_usuario
                FOREIGN KEY (usuarios_id_usuario)
                REFERENCES usuarios (id_usuario)
                ON UPDATE CASCADE ON DELETE RESTRICT,
            CONSTRAINT fk_exames_gestacao_usuario
                FOREIGN KEY (
                    dados_gestacao_id_dados_gestacao,
                    usuarios_id_usuario
                )
                REFERENCES dados_gestacao (
                    id_dados_gestacao,
                    usuarios_id_usuario
                )
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:persistencia_clinica:v1'
    """,
    "acompanhamentos_fetais": """
        CREATE TABLE IF NOT EXISTS acompanhamentos_fetais (
            id_acompanhamento_fetal BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            dados_gestacao_id_dados_gestacao INT NOT NULL,
            indice_feto TINYINT UNSIGNED NOT NULL DEFAULT 1,
            registrado_em DATETIME NOT NULL,
            bpm_fetal SMALLINT UNSIGNED NULL,
            peso_estimado_g DECIMAL(8,2) NULL,
            comprimento_estimado_cm DECIMAL(5,2) NULL,
            percentil_estimado DECIMAL(5,2) NULL,
            observacoes TEXT NULL,
            criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            atualizado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (id_acompanhamento_fetal),
            KEY idx_fetal_gestacao_data
                (dados_gestacao_id_dados_gestacao, registrado_em),
            KEY idx_fetal_gestacao_indice_data
                (dados_gestacao_id_dados_gestacao, indice_feto, registrado_em),
            CONSTRAINT fk_fetal_gestacao
                FOREIGN KEY (dados_gestacao_id_dados_gestacao)
                REFERENCES dados_gestacao (id_dados_gestacao)
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:persistencia_clinica:v1'
    """,
}

_COLUNAS_ESPERADAS = {
    "medicoes_prenatais": {
        "id_medicao_prenatal",
        "usuarios_id_usuario",
        "dados_gestacao_id_dados_gestacao",
        "registrado_em",
        "semana_gestacional",
        "peso_kg",
        "pressao_sistolica",
        "pressao_diastolica",
        "id_origem_local",
        "criado_em",
        "atualizado_em",
    },
    "exames_laboratoriais": {
        "id_exame_laboratorial",
        "usuarios_id_usuario",
        "dados_gestacao_id_dados_gestacao",
        "tipo_exame",
        "solicitado_em",
        "coletado_em",
        "resultado_textual",
        "resultado_numerico",
        "unidade",
        "referencia",
        "status",
        "criado_em",
        "atualizado_em",
    },
    "acompanhamentos_fetais": {
        "id_acompanhamento_fetal",
        "dados_gestacao_id_dados_gestacao",
        "indice_feto",
        "registrado_em",
        "bpm_fetal",
        "peso_estimado_g",
        "comprimento_estimado_cm",
        "percentil_estimado",
        "observacoes",
        "criado_em",
        "atualizado_em",
    },
}

_TIPOS_COLUNAS_ESPERADOS = {
    "medicoes_prenatais": {
        "id_medicao_prenatal": ("bigint unsigned", "NO", "auto_increment"),
        "usuarios_id_usuario": ("int", "NO", ""),
        "dados_gestacao_id_dados_gestacao": ("int", "YES", ""),
        "registrado_em": ("datetime", "NO", ""),
        "semana_gestacional": ("tinyint unsigned", "YES", ""),
        "peso_kg": ("double", "YES", ""),
        "pressao_sistolica": ("smallint unsigned", "YES", ""),
        "pressao_diastolica": ("smallint unsigned", "YES", ""),
        "id_origem_local": ("char(32)", "YES", ""),
        "criado_em": ("timestamp", "NO", ""),
        "atualizado_em": ("timestamp", "NO", ""),
    },
    "exames_laboratoriais": {
        "id_exame_laboratorial": ("bigint unsigned", "NO", "auto_increment"),
        "usuarios_id_usuario": ("int", "NO", ""),
        "dados_gestacao_id_dados_gestacao": ("int", "YES", ""),
        "tipo_exame": ("varchar(100)", "NO", ""),
        "solicitado_em": ("date", "NO", ""),
        "coletado_em": ("date", "YES", ""),
        "resultado_textual": ("text", "YES", ""),
        "resultado_numerico": ("decimal(14,4)", "YES", ""),
        "unidade": ("varchar(32)", "YES", ""),
        "referencia": ("varchar(150)", "YES", ""),
        "status": (
            "enum('solicitado','coletado','resultado_disponivel','cancelado')",
            "NO",
            "",
        ),
        "criado_em": ("timestamp", "NO", ""),
        "atualizado_em": ("timestamp", "NO", ""),
    },
    "acompanhamentos_fetais": {
        "id_acompanhamento_fetal": (
            "bigint unsigned",
            "NO",
            "auto_increment",
        ),
        "dados_gestacao_id_dados_gestacao": ("int", "NO", ""),
        "indice_feto": ("tinyint unsigned", "NO", ""),
        "registrado_em": ("datetime", "NO", ""),
        "bpm_fetal": ("smallint unsigned", "YES", ""),
        "peso_estimado_g": ("decimal(8,2)", "YES", ""),
        "comprimento_estimado_cm": ("decimal(5,2)", "YES", ""),
        "percentil_estimado": ("decimal(5,2)", "YES", ""),
        "observacoes": ("text", "YES", ""),
        "criado_em": ("timestamp", "NO", ""),
        "atualizado_em": ("timestamp", "NO", ""),
    },
}

_INDICES_ESPERADOS = {
    ("medicoes_prenatais", "PRIMARY"): [
        "id_medicao_prenatal",
    ],
    ("medicoes_prenatais", "uq_medicoes_usuario_origem"): [
        "usuarios_id_usuario",
        "id_origem_local",
    ],
    ("medicoes_prenatais", "idx_medicoes_usuario_data"): [
        "usuarios_id_usuario",
        "registrado_em",
    ],
    ("medicoes_prenatais", "idx_medicoes_gestacao_data"): [
        "dados_gestacao_id_dados_gestacao",
        "registrado_em",
    ],
    ("medicoes_prenatais", "idx_medicoes_gestacao_usuario"): [
        "dados_gestacao_id_dados_gestacao",
        "usuarios_id_usuario",
    ],
    ("exames_laboratoriais", "PRIMARY"): [
        "id_exame_laboratorial",
    ],
    ("exames_laboratoriais", "idx_exames_usuario_data"): [
        "usuarios_id_usuario",
        "solicitado_em",
    ],
    ("exames_laboratoriais", "idx_exames_gestacao_data"): [
        "dados_gestacao_id_dados_gestacao",
        "solicitado_em",
    ],
    ("exames_laboratoriais", "idx_exames_gestacao_usuario"): [
        "dados_gestacao_id_dados_gestacao",
        "usuarios_id_usuario",
    ],
    ("exames_laboratoriais", "idx_exames_status_data"): [
        "status",
        "solicitado_em",
    ],
    ("acompanhamentos_fetais", "PRIMARY"): [
        "id_acompanhamento_fetal",
    ],
    ("acompanhamentos_fetais", "idx_fetal_gestacao_data"): [
        "dados_gestacao_id_dados_gestacao",
        "registrado_em",
    ],
    ("acompanhamentos_fetais", "idx_fetal_gestacao_indice_data"): [
        "dados_gestacao_id_dados_gestacao",
        "indice_feto",
        "registrado_em",
    ],
}


class MigrationError(Exception):
    """A migration não pode prosseguir com segurança."""


def _fetchall(connection, query, parametros=()):
    cursor = connection.execute(query, parametros)
    try:
        return cursor.fetchall()
    finally:
        cursor.close()


def _execute(connection, query, parametros=()):
    cursor = connection.execute(query, parametros)
    cursor.close()


def _tabelas_existentes(connection):
    return {
        row[0]
        for row in _fetchall(
            connection,
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE'
            """,
        )
    }


def _colunas(connection, tabela):
    return {
        row[0]
        for row in _fetchall(
            connection,
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = DATABASE() AND table_name = ?
            """,
            (tabela,),
        )
    }


def _colunas_indice(connection, tabela, indice):
    return [
        row[0]
        for row in _fetchall(
            connection,
            """
            SELECT column_name
            FROM information_schema.statistics
            WHERE table_schema = DATABASE()
              AND table_name = ?
              AND index_name = ?
            ORDER BY seq_in_index
            """,
            (tabela, indice),
        )
    ]


def _info_indice(connection, tabela, indice):
    linhas = _fetchall(
        connection,
        """
        SELECT column_name, non_unique
        FROM information_schema.statistics
        WHERE table_schema = DATABASE()
          AND table_name = ?
          AND index_name = ?
        ORDER BY seq_in_index
        """,
        (tabela, indice),
    )
    if not linhas:
        return None
    return (
        [linha[0] for linha in linhas],
        all(linha[1] == 0 for linha in linhas),
    )


def _indices(connection, tabela):
    linhas = _fetchall(
        connection,
        """
        SELECT index_name, non_unique, seq_in_index, column_name
        FROM information_schema.statistics
        WHERE table_schema = DATABASE() AND table_name = ?
        ORDER BY index_name, seq_in_index
        """,
        (tabela,),
    )
    indices = {}
    for nome, nao_unico, _, coluna in linhas:
        colunas, unicos = indices.setdefault(nome, ([], set()))
        colunas.append(coluna)
        unicos.add(nao_unico == 0)
    return {
        nome: (colunas, len(unicos) == 1 and True in unicos)
        for nome, (colunas, unicos) in indices.items()
    }


def _chaves_estrangeiras(connection, tabela):
    return {
        row
        for row in _fetchall(
            connection,
            """
            SELECT column_name, referenced_table_name, referenced_column_name
            FROM information_schema.key_column_usage
            WHERE constraint_schema = DATABASE()
              AND table_name = ?
              AND referenced_table_name IS NOT NULL
            """,
            (tabela,),
        )
    }


def _validar_fk_composta(
    connection,
    tabela,
    nome_constraint,
    colunas_origem,
    tabela_referenciada,
    colunas_referenciadas,
):
    schemas = _fetchall(connection, "SELECT DATABASE()")
    schema_atual = schemas[0][0] if schemas and schemas[0][0] else None
    if schema_atual is None:
        raise MigrationError("Não foi possível identificar o schema atual.")

    linhas = _fetchall(
        connection,
        """
        SELECT constraint_name, ordinal_position, column_name,
               referenced_table_schema, referenced_table_name,
               referenced_column_name
        FROM information_schema.key_column_usage
        WHERE constraint_schema = DATABASE()
          AND table_schema = DATABASE()
          AND table_name = ?
          AND referenced_table_name IS NOT NULL
        ORDER BY constraint_name, ordinal_position
        """,
        (tabela,),
    )
    linhas_constraint = [
        linha for linha in linhas if linha[0] == nome_constraint
    ]
    esperado = [
        (
            nome_constraint,
            posicao,
            coluna_origem,
            schema_atual,
            tabela_referenciada,
            coluna_referenciada,
        )
        for posicao, (coluna_origem, coluna_referenciada) in enumerate(
            zip(colunas_origem, colunas_referenciadas),
            start=1,
        )
    ]
    if (
        len(colunas_origem) != len(colunas_referenciadas)
        or linhas_constraint != esperado
    ):
        raise MigrationError(
            f"A chave estrangeira composta {tabela}.{nome_constraint} "
            "está ausente ou incompatível."
        )


def _regras_chaves_estrangeiras(connection, tabela):
    return {
        row
        for row in _fetchall(
            connection,
            """
            SELECT constraint_name, delete_rule, update_rule
            FROM information_schema.referential_constraints
            WHERE constraint_schema = DATABASE() AND table_name = ?
            """,
            (tabela,),
        )
    }


def _engine_tabela(connection, tabela):
    linhas = _fetchall(
        connection,
        """
        SELECT engine
        FROM information_schema.tables
        WHERE table_schema = DATABASE() AND table_name = ?
        """,
        (tabela,),
    )
    return linhas[0][0].lower() if linhas and linhas[0][0] else None


def _possui_indice_unico_composto(connection, tabela, colunas):
    indices = _indices(connection, tabela)
    return any(
        colunas_indice == list(colunas) and unico
        for colunas_indice, unico in indices.values()
    )


def _validar_tabela_registro(connection):
    esperado = {
        "migration_id",
        "structure_name",
        "registered_at",
    }
    if not esperado.issubset(_colunas(connection, _TABELA_REGISTRO)):
        raise MigrationError(
            f"A tabela {_TABELA_REGISTRO} possui estrutura incompatível."
        )
    if _engine_tabela(connection, _TABELA_REGISTRO) != "innodb":
        raise MigrationError(
            f"A tabela {_TABELA_REGISTRO} precisa usar InnoDB."
        )
    indice = _info_indice(connection, _TABELA_REGISTRO, "PRIMARY")
    if indice != (["migration_id", "structure_name"], True):
        raise MigrationError(
            f"A chave primária de {_TABELA_REGISTRO} é incompatível."
        )


def _garantir_tabela_registro(connection, tabelas):
    criada = _TABELA_REGISTRO not in tabelas
    if criada:
        _execute(connection, _DDL_REGISTRO)
    _validar_tabela_registro(connection)
    if criada:
        _registrar_estrutura(
            connection,
            f"table:{_TABELA_REGISTRO}",
        )


def _estruturas_registradas(connection):
    return {
        linha[0]
        for linha in _fetchall(
            connection,
            f"""
            SELECT structure_name
            FROM `{_TABELA_REGISTRO}`
            WHERE migration_id = ?
            """,
            (_ID_MIGRATION,),
        )
    }


def _registrar_estrutura(connection, estrutura):
    if estrutura in _estruturas_registradas(connection):
        return
    _execute(
        connection,
        f"""
        INSERT INTO `{_TABELA_REGISTRO}` (migration_id, structure_name)
        VALUES (?, ?)
        """,
        (_ID_MIGRATION, estrutura),
    )
    connection.commit()


def _garantir_indice_gestacao_usuario(connection):
    indice_nomeado = _info_indice(
        connection,
        "dados_gestacao",
        _INDICE_GESTACAO_USUARIO,
    )
    colunas = ["id_dados_gestacao", "usuarios_id_usuario"]
    if indice_nomeado is not None:
        if indice_nomeado != (colunas, True):
            raise MigrationError(
                f"O índice {_INDICE_GESTACAO_USUARIO} é incompatível."
            )
        return
    if _possui_indice_unico_composto(connection, "dados_gestacao", colunas):
        return

    _execute(connection, _DDL_INDICE_GESTACAO_USUARIO)
    _registrar_estrutura(
        connection,
        f"index:dados_gestacao:{_INDICE_GESTACAO_USUARIO}",
    )


def _manifesto_clinico(connection):
    tipos = tuple(_TABELAS_CLINICAS)
    placeholders = ", ".join("?" for _ in tipos)
    return _fetchall(
        connection,
        f"""
        SELECT tipo_registro, COUNT(*)
        FROM demo_lote_registros
        WHERE tipo_registro IN ({placeholders})
        GROUP BY tipo_registro
        """,
        tipos,
    )


def _referencias_entrantes(connection, tabela):
    return _fetchall(
        connection,
        """
        SELECT table_name, constraint_name
        FROM information_schema.key_column_usage
        WHERE constraint_schema = DATABASE()
          AND referenced_table_schema = DATABASE()
          AND referenced_table_name = ?
          AND referenced_column_name IS NOT NULL
        """,
        (tabela,),
    )


def _referencias_composite_gestacao(connection):
    linhas = _fetchall(
        connection,
        """
        SELECT table_name, constraint_name, referenced_column_name
        FROM information_schema.key_column_usage
        WHERE constraint_schema = DATABASE()
          AND referenced_table_schema = DATABASE()
          AND referenced_table_name = 'dados_gestacao'
          AND referenced_column_name IN (
              'id_dados_gestacao', 'usuarios_id_usuario'
          )
        """,
    )
    por_fk = {}
    for tabela, constraint, coluna in linhas:
        por_fk.setdefault((tabela, constraint), set()).add(coluna)
    return {
        tabela
        for (tabela, _), colunas in por_fk.items()
        if colunas
        == {"id_dados_gestacao", "usuarios_id_usuario"}
    }


def _remover_registros_estrutura(connection, estruturas):
    if not estruturas:
        return
    placeholders = ", ".join("?" for _ in estruturas)
    _execute(
        connection,
        f"""
        DELETE FROM `{_TABELA_REGISTRO}`
        WHERE migration_id = ?
          AND structure_name IN ({placeholders})
        """,
        (_ID_MIGRATION, *estruturas),
    )
    connection.commit()


def _comentario_tabela(connection, tabela):
    linhas = _fetchall(
        connection,
        """
        SELECT table_comment
        FROM information_schema.tables
        WHERE table_schema = DATABASE() AND table_name = ?
        """,
        (tabela,),
    )
    return linhas[0][0] if linhas else None


def _validar_tabela(connection, tabela):
    for coluna, assinatura in _TIPOS_COLUNAS_ESPERADOS[tabela].items():
        linhas = _fetchall(
            connection,
            """
            SELECT column_type, is_nullable, extra
            FROM information_schema.columns
            WHERE table_schema = DATABASE()
              AND table_name = ?
              AND column_name = ?
            """,
            (tabela, coluna),
        )
        if not linhas:
            raise MigrationError(
                f"A coluna {tabela}.{coluna} está ausente."
            )
        tipo, nullable, extra = linhas[0]
        tipo, extra = tipo.lower(), extra.lower()
        tipo_esperado, nullable_esperado, extra_esperado = assinatura
        if (
            tipo != tipo_esperado
            or nullable != nullable_esperado
            or extra_esperado not in extra
        ):
            raise MigrationError(
                f"A coluna {tabela}.{coluna} possui definição incompatível."
            )

    indices = _indices(connection, tabela)
    for (nome_tabela, nome_indice), colunas_esperadas in _INDICES_ESPERADOS.items():
        if nome_tabela != tabela:
            continue
        unique_esperado = nome_indice == "PRIMARY" or nome_indice.startswith("uq_")
        if indices.get(nome_indice) != (colunas_esperadas, unique_esperado):
            raise MigrationError(
                f"O índice {tabela}.{nome_indice} está ausente ou incompatível."
            )

    if _engine_tabela(connection, tabela) != "innodb":
        raise MigrationError(f"A tabela {tabela} precisa usar InnoDB.")


def _validar_estrutura(connection):
    for tabela in _TABELAS_CLINICAS:
        if not _COLUNAS_ESPERADAS[tabela].issubset(_colunas(connection, tabela)):
            raise MigrationError(
                f"A tabela {tabela} está ausente ou tem colunas incompatíveis."
            )
        _validar_tabela(connection, tabela)

    if not _possui_indice_unico_composto(
        connection,
        "dados_gestacao",
        ("id_dados_gestacao", "usuarios_id_usuario"),
    ):
        raise MigrationError(
            "dados_gestacao precisa de índice único para o par gestação/usuário."
        )

    chaves_esperadas = {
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
    for tabela, esperadas in chaves_esperadas.items():
        existentes = _chaves_estrangeiras(connection, tabela)
        if not esperadas.issubset(existentes):
            raise MigrationError(
                f"As chaves estrangeiras de {tabela} estão incompletas."
            )
        nomes_fk = {
            "medicoes_prenatais": {
                "fk_medicoes_usuario",
                "fk_medicoes_gestacao_usuario",
            },
            "exames_laboratoriais": {
                "fk_exames_usuario",
                "fk_exames_gestacao_usuario",
            },
            "acompanhamentos_fetais": {"fk_fetal_gestacao"},
        }[tabela]
        regras_esperadas = {
            (nome, "RESTRICT", "CASCADE") for nome in nomes_fk
        }
        if not regras_esperadas.issubset(
            _regras_chaves_estrangeiras(connection, tabela)
        ):
            raise MigrationError(
                f"As regras das chaves estrangeiras de {tabela} são incompatíveis."
            )

    for tabela, nome_constraint in (
        ("medicoes_prenatais", "fk_medicoes_gestacao_usuario"),
        ("exames_laboratoriais", "fk_exames_gestacao_usuario"),
    ):
        _validar_fk_composta(
            connection,
            tabela,
            nome_constraint,
            (
                "dados_gestacao_id_dados_gestacao",
                "usuarios_id_usuario",
            ),
            "dados_gestacao",
            ("id_dados_gestacao", "usuarios_id_usuario"),
        )


def apply():
    """Cria tabelas clínicas e registra exclusivamente estruturas novas."""
    connection = DatabaseConnection.get_connection()
    try:
        tabelas = _tabelas_existentes(connection)
        ausentes = sorted(set(_PREREQUISITOS) - tabelas)
        if ausentes:
            raise MigrationError(
                "Pré-requisitos ausentes: " + ", ".join(ausentes)
            )

        _garantir_tabela_registro(connection, tabelas)
        _garantir_indice_gestacao_usuario(connection)
        for tabela in _TABELAS_CLINICAS:
            if tabela not in tabelas:
                _execute(connection, _DDL[tabela])
                _registrar_estrutura(connection, f"table:{tabela}")

        _validar_estrutura(connection)
        return _TABELAS_CLINICAS
    finally:
        connection.close()


def rollback():
    """Remove apenas estruturas próprias, vazias e sem manifesto associado."""
    connection = DatabaseConnection.get_connection()
    try:
        existentes = _tabelas_existentes(connection)
        tabelas_presentes = set(_TABELAS_CLINICAS) & existentes
        indice_presente = _info_indice(
            connection,
            "dados_gestacao",
            _INDICE_GESTACAO_USUARIO,
        )
        if _TABELA_REGISTRO not in existentes:
            if tabelas_presentes or indice_presente is not None:
                raise MigrationError(
                    "Rollback recusado: não há registro para comprovar "
                    "a propriedade das estruturas clínicas."
                )
            return

        _validar_tabela_registro(connection)
        registradas = _estruturas_registradas(connection)
        desconhecidas = registradas - set(_ESTRUTURAS_MIGRATION)
        if desconhecidas:
            raise MigrationError(
                "Rollback recusado: o registro contém estruturas "
                "desconhecidas para esta versão."
            )

        tabelas_proprias = {
            estrutura.removeprefix("table:")
            for estrutura in registradas
            if estrutura.startswith("table:")
            and estrutura.removeprefix("table:") in _TABELAS_CLINICAS
        }
        registro_proprio = (
            f"table:{_TABELA_REGISTRO}" in registradas
        )
        indice_proprio = (
            f"index:dados_gestacao:{_INDICE_GESTACAO_USUARIO}"
            in registradas
        )
        if not registradas and (tabelas_presentes or indice_presente is not None):
            raise MigrationError(
                "Rollback recusado: estruturas existentes não estão "
                "registradas como criadas por esta migration."
            )
        tabelas_sem_propriedade = tabelas_presentes - tabelas_proprias
        if tabelas_sem_propriedade:
            raise MigrationError(
                "Rollback recusado: tabelas existentes sem registro de "
                "propriedade: " + ", ".join(sorted(tabelas_sem_propriedade))
            )
        if indice_presente is not None and not indice_proprio:
            raise MigrationError(
                "Rollback recusado: o índice de gestação existe sem "
                "registro de propriedade."
            )

        if tabelas_proprias:
            manifesto = _manifesto_clinico(connection)
            if manifesto:
                raise MigrationError(
                    "Rollback recusado: há chaves clínicas no manifesto demo."
                )

        for tabela in tabelas_proprias:
            if tabela not in existentes:
                continue
            if _comentario_tabela(connection, tabela) != _COMENTARIO_MIGRATION:
                raise MigrationError(
                    f"Rollback recusado: não foi possível comprovar "
                    f"a propriedade de {tabela}."
                )
            _validar_tabela(connection, tabela)
            linhas = _fetchall(
                connection,
                f"SELECT COUNT(*) FROM `{tabela}`",
            )
            if linhas[0][0]:
                raise MigrationError(
                    f"Rollback recusado: {tabela} contém registros."
                )

            referencias = _referencias_entrantes(connection, tabela)
            if referencias:
                raise MigrationError(
                    f"Rollback recusado: {tabela} possui FKs entrantes."
                )

        if indice_proprio:
            indice = _info_indice(
                connection,
                "dados_gestacao",
                _INDICE_GESTACAO_USUARIO,
            )
            if indice != (
                ["id_dados_gestacao", "usuarios_id_usuario"],
                True,
            ):
                raise MigrationError(
                    "Rollback recusado: não foi possível comprovar "
                    "a propriedade do índice de gestação."
                )
            referencias = _referencias_composite_gestacao(connection)
            externas = referencias - tabelas_proprias
            if externas:
                raise MigrationError(
                    "Rollback recusado: há FKs externas usando o índice "
                    "composto de gestação."
                )

        for tabela in reversed(_TABELAS_CLINICAS):
            if tabela in tabelas_proprias and tabela in existentes:
                _execute(connection, f"DROP TABLE `{tabela}`")

        indice_estrutura = (
            f"index:dados_gestacao:{_INDICE_GESTACAO_USUARIO}"
        )
        if indice_proprio:
            _execute(
                connection,
                "ALTER TABLE dados_gestacao "
                f"DROP INDEX `{_INDICE_GESTACAO_USUARIO}`",
            )
        estruturas_clinicas = {
            f"table:{tabela}" for tabela in tabelas_proprias
        }
        estruturas_clinicas.add(indice_estrutura)
        estruturas_removidas = [
            estrutura
            for estrutura in registradas
            if estrutura in estruturas_clinicas
        ]
        _remover_registros_estrutura(connection, estruturas_removidas)
        if registro_proprio:
            linhas = _fetchall(
                connection,
                f"SELECT COUNT(*) FROM `{_TABELA_REGISTRO}`",
            )
            if linhas[0][0] == 1:
                _execute(
                    connection,
                    f"DROP TABLE `{_TABELA_REGISTRO}`",
                )
            else:
                _remover_registros_estrutura(
                    connection,
                    [f"table:{_TABELA_REGISTRO}"],
                )
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("up", "down"))
    args = parser.parse_args()

    if args.action == "up":
        tabelas = apply()
        print("Estrutura clínica preparada: " + ", ".join(tabelas))
    else:
        rollback()
        print("Tabelas clínicas vazias removidas.")


if __name__ == "__main__":
    try:
        main()
    except MigrationError as error:
        print(f"Migration recusada: {error}", file=sys.stderr)
        raise SystemExit(2) from error
