"""Add reversible provenance metadata for future demonstration batches."""

import argparse
import re
import sys

from config_database import DatabaseConnection


_CREATE_BATCH_TABLE = """
    CREATE TABLE IF NOT EXISTS demo_lotes (
        id_lote_demo CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        status ENUM(
            'planned', 'generating', 'active', 'cleaning', 'cleaned', 'failed'
        ) NOT NULL DEFAULT 'planned',
        generator_version VARCHAR(32) CHARACTER SET ascii NOT NULL,
        seed BIGINT UNSIGNED NULL,
        created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        completed_at DATETIME NULL,
        PRIMARY KEY (id_lote_demo)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

_CREATE_BATCH_RECORD_TABLE = """
    CREATE TABLE IF NOT EXISTS demo_lote_registros (
        id_lote_demo CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        tipo_registro VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        chave_primaria VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
        registrado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (id_lote_demo, tipo_registro, chave_primaria),
        UNIQUE KEY uq_demo_registro_entidade_chave
            (tipo_registro, chave_primaria),
        CONSTRAINT fk_demo_registros_lote
            FOREIGN KEY (id_lote_demo)
            REFERENCES demo_lotes (id_lote_demo)
            ON UPDATE CASCADE
            ON DELETE RESTRICT
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""

_CREATE_ORIGIN_COLUMN = """
    ALTER TABLE usuarios
    ADD COLUMN origem_registro
        ENUM('legado', 'real', 'demo')
        NOT NULL DEFAULT 'legado'
"""

_CREATE_BATCH_ID_COLUMN = """
    ALTER TABLE usuarios
    ADD COLUMN lote_demo_id
        CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NULL
"""

_CREATE_ORIGIN_INDEX = """
    ALTER TABLE usuarios
    ADD INDEX idx_usuarios_origem_tipo (origem_registro, tipo)
"""

_CREATE_BATCH_INDEX = """
    ALTER TABLE usuarios
    ADD INDEX idx_usuarios_lote_demo (lote_demo_id)
"""

_CREATE_USER_BATCH_FOREIGN_KEY = """
    ALTER TABLE usuarios
    ADD CONSTRAINT fk_usuarios_demo_lote
        FOREIGN KEY (lote_demo_id)
        REFERENCES demo_lotes (id_lote_demo)
        ON UPDATE CASCADE
        ON DELETE RESTRICT
"""


class MigrationError(Exception):
    """Indica que a migration não pode prosseguir com segurança."""


def _rows(connection, query, parametros=()):
    cursor = connection.execute(query, parametros)
    try:
        return cursor.fetchall() if cursor.with_rows else []
    finally:
        cursor.close()


def _execute(connection, query):
    cursor = connection.execute(query)
    cursor.close()


def _table_exists(connection, table_name):
    return bool(
        _rows(
            connection,
            """
            SELECT 1
            FROM information_schema.tables
            WHERE table_schema = DATABASE() AND table_name = ?
            """,
            (table_name,),
        )
    )


def _table_names(connection):
    return [
        row[0]
        for row in _rows(
            connection,
            """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE'
            ORDER BY table_name
            """,
        )
    ]


def _table_counts(connection, tables):
    counts = {}
    for table in tables:
        if re.fullmatch(r"[A-Za-z0-9_]+", table) is None:
            raise MigrationError("Nome de tabela inesperado no esquema atual.")
        rows = _rows(connection, f"SELECT COUNT(*) FROM `{table}`")
        counts[table] = rows[0][0]
    return counts


def _column_info(connection, table_name, column_name):
    rows = _rows(
        connection,
        """
        SELECT column_type, is_nullable, column_default,
               character_set_name, collation_name
        FROM information_schema.columns
        WHERE table_schema = DATABASE()
          AND table_name = ?
          AND column_name = ?
        """,
        (table_name, column_name),
    )
    return rows[0] if rows else None


def _ensure_column(connection, column_name, ddl, expected_type, nullable, default):
    info = _column_info(connection, "usuarios", column_name)
    if info is None:
        _execute(connection, ddl)
        info = _column_info(connection, "usuarios", column_name)
    if info is None:
        raise MigrationError(
            f"A coluna {column_name} não foi criada corretamente."
        )

    column_type, is_nullable, column_default, _, _ = info
    if (
        column_type.lower() != expected_type
        or is_nullable != nullable
        or column_default != default
    ):
        raise MigrationError(
            f"A coluna usuarios.{column_name} já existe com definição incompatível."
        )


def _index_columns(connection, index_name):
    return [
        row[0]
        for row in _rows(
            connection,
            """
            SELECT column_name
            FROM information_schema.statistics
            WHERE table_schema = DATABASE()
              AND table_name = 'usuarios'
              AND index_name = ?
            ORDER BY seq_in_index
            """,
            (index_name,),
        )
    ]


def _table_index_columns(connection, table_name, index_name):
    return [
        row[0]
        for row in _rows(
            connection,
            """
            SELECT column_name
            FROM information_schema.statistics
            WHERE table_schema = DATABASE()
              AND table_name = ?
              AND index_name = ?
            ORDER BY seq_in_index
            """,
            (table_name, index_name),
        )
    ]


def _ensure_index(connection, index_name, expected_columns, ddl):
    columns = _index_columns(connection, index_name)
    if not columns:
        _execute(connection, ddl)
        columns = _index_columns(connection, index_name)
    if columns != expected_columns:
        raise MigrationError(
            f"O índice {index_name} possui definição incompatível."
        )


def _foreign_key_columns(connection, constraint_name):
    return _rows(
        connection,
        """
        SELECT column_name, referenced_table_name, referenced_column_name
        FROM information_schema.key_column_usage
        WHERE constraint_schema = DATABASE()
          AND table_name = 'usuarios'
          AND constraint_name = ?
        ORDER BY ordinal_position
        """,
        (constraint_name,),
    )


def _ensure_user_batch_foreign_key(connection):
    expected = [("lote_demo_id", "demo_lotes", "id_lote_demo")]
    actual = _foreign_key_columns(connection, "fk_usuarios_demo_lote")
    if not actual:
        _execute(connection, _CREATE_USER_BATCH_FOREIGN_KEY)
        actual = _foreign_key_columns(connection, "fk_usuarios_demo_lote")
    if actual != expected:
        raise MigrationError(
            "A chave estrangeira fk_usuarios_demo_lote é incompatível."
        )

    rules = _rows(
        connection,
        """
        SELECT delete_rule, update_rule
        FROM information_schema.referential_constraints
        WHERE constraint_schema = DATABASE()
          AND table_name = 'usuarios'
          AND constraint_name = 'fk_usuarios_demo_lote'
        """,
    )
    if not rules or rules[0] != ("RESTRICT", "CASCADE"):
        raise MigrationError(
            "As regras da chave estrangeira do lote são incompatíveis."
        )


def _ensure_registry_tables(connection):
    _execute(connection, _CREATE_BATCH_TABLE)
    _execute(connection, _CREATE_BATCH_RECORD_TABLE)

    expected = {
        "demo_lotes": {
            "id_lote_demo",
            "status",
            "generator_version",
            "seed",
            "created_at",
            "completed_at",
        },
        "demo_lote_registros": {
            "id_lote_demo",
            "tipo_registro",
            "chave_primaria",
            "registrado_em",
        },
    }
    for table, expected_columns in expected.items():
        actual_columns = {
            row[0]
            for row in _rows(
                connection,
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = DATABASE() AND table_name = ?
                """,
                (table,),
            )
        }
        if not expected_columns.issubset(actual_columns):
            raise MigrationError(
                f"A tabela {table} já existe com estrutura incompatível."
            )

    expected_indexes = {
        ("demo_lotes", "PRIMARY"): ["id_lote_demo"],
        ("demo_lote_registros", "PRIMARY"): [
            "id_lote_demo",
            "tipo_registro",
            "chave_primaria",
        ],
        ("demo_lote_registros", "uq_demo_registro_entidade_chave"): [
            "tipo_registro",
            "chave_primaria",
        ],
    }
    for (table, index), columns in expected_indexes.items():
        if _table_index_columns(connection, table, index) != columns:
            raise MigrationError(
                f"O índice {table}.{index} possui definição incompatível."
            )

    record_fk = _rows(
        connection,
        """
        SELECT column_name, referenced_table_name, referenced_column_name
        FROM information_schema.key_column_usage
        WHERE constraint_schema = DATABASE()
          AND table_name = 'demo_lote_registros'
          AND constraint_name = 'fk_demo_registros_lote'
        ORDER BY ordinal_position
        """,
    )
    if record_fk != [("id_lote_demo", "demo_lotes", "id_lote_demo")]:
        raise MigrationError(
            "A chave estrangeira fk_demo_registros_lote é incompatível."
        )


def apply():
    """Aplica a migration aditiva e verifica que as contagens não mudaram."""
    connection = DatabaseConnection.get_connection()
    try:
        if not _table_exists(connection, "usuarios"):
            raise MigrationError(
                "A tabela usuarios precisa existir antes desta migration."
            )

        existing_tables = _table_names(connection)
        counts_before = _table_counts(connection, existing_tables)

        _ensure_registry_tables(connection)
        _ensure_column(
            connection,
            "origem_registro",
            _CREATE_ORIGIN_COLUMN,
            "enum('legado','real','demo')",
            "NO",
            "legado",
        )
        _ensure_column(
            connection,
            "lote_demo_id",
            _CREATE_BATCH_ID_COLUMN,
            "char(36)",
            "YES",
            None,
        )
        _ensure_index(
            connection,
            "idx_usuarios_origem_tipo",
            ["origem_registro", "tipo"],
            _CREATE_ORIGIN_INDEX,
        )
        _ensure_index(
            connection,
            "idx_usuarios_lote_demo",
            ["lote_demo_id"],
            _CREATE_BATCH_INDEX,
        )
        _ensure_user_batch_foreign_key(connection)

        counts_after = _table_counts(connection, existing_tables)
        if counts_before != counts_after:
            raise MigrationError(
                "As contagens de registros existentes mudaram durante a migration."
            )
        return counts_after
    finally:
        connection.close()


def _count(connection, query):
    rows = _rows(connection, query)
    return rows[0][0]


def rollback():
    """Remove somente a estrutura vazia criada por esta migration."""
    connection = DatabaseConnection.get_connection()
    try:
        if not _table_exists(connection, "usuarios"):
            raise MigrationError("A tabela usuarios não foi encontrada.")

        if _table_exists(connection, "demo_lotes"):
            if _count(connection, "SELECT COUNT(*) FROM demo_lotes"):
                raise MigrationError(
                    "Rollback recusado: existem lotes registrados."
                )
        if _table_exists(connection, "demo_lote_registros"):
            if _count(connection, "SELECT COUNT(*) FROM demo_lote_registros"):
                raise MigrationError(
                    "Rollback recusado: existem registros associados a lotes."
                )

        if _column_info(connection, "usuarios", "origem_registro"):
            has_batch_column = bool(
                _column_info(connection, "usuarios", "lote_demo_id")
            )
            batch_filter = (
                " OR lote_demo_id IS NOT NULL" if has_batch_column else ""
            )
            non_legacy = _count(
                connection,
                f"""
                SELECT COUNT(*)
                FROM usuarios
                WHERE origem_registro <> 'legado'
                  {batch_filter}
                """,
            )
        elif _column_info(connection, "usuarios", "lote_demo_id"):
            non_legacy = _count(
                connection,
                "SELECT COUNT(*) FROM usuarios WHERE lote_demo_id IS NOT NULL",
            )
        else:
            non_legacy = 0
        if non_legacy:
            raise MigrationError(
                "Rollback recusado: há usuários reais ou de demonstração "
                "classificados."
            )

        if _foreign_key_columns(connection, "fk_usuarios_demo_lote"):
            _execute(
                connection,
                "ALTER TABLE usuarios DROP FOREIGN KEY fk_usuarios_demo_lote",
            )
        if _index_columns(connection, "idx_usuarios_lote_demo"):
            _execute(
                connection,
                "ALTER TABLE usuarios DROP INDEX idx_usuarios_lote_demo",
            )
        if _index_columns(connection, "idx_usuarios_origem_tipo"):
            _execute(
                connection,
                "ALTER TABLE usuarios DROP INDEX idx_usuarios_origem_tipo",
            )

        columns_to_drop = [
            column
            for column in ("lote_demo_id", "origem_registro")
            if _column_info(connection, "usuarios", column)
        ]
        if columns_to_drop:
            _execute(
                connection,
                "ALTER TABLE usuarios "
                + ", ".join(f"DROP COLUMN {column}" for column in columns_to_drop),
            )

        if _table_exists(connection, "demo_lote_registros"):
            _execute(connection, "DROP TABLE demo_lote_registros")
        if _table_exists(connection, "demo_lotes"):
            _execute(connection, "DROP TABLE demo_lotes")
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("up", "down"))
    args = parser.parse_args()

    if args.action == "up":
        counts = apply()
        print(
            "Migration aplicada. Contagens das tabelas existentes "
            f"preservadas ({len(counts)} tabelas)."
        )
    else:
        rollback()
        print("Estrutura vazia da migration removida.")


if __name__ == "__main__":
    try:
        main()
    except MigrationError as error:
        print(f"Migration recusada: {error}", file=sys.stderr)
        raise SystemExit(2) from error
