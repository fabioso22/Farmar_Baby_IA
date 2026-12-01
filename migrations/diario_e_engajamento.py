"""Migration aditiva para diário, engajamento e conteúdo gestacional.

Cria somente tabelas ausentes, registra a propriedade no ledger compartilhado
 e nunca altera tabelas ou dados preexistentes. Rollback remove somente tabelas
criadas por esta migration, vazias (exceto o catálogo inicial conhecido).
"""

import argparse
import sys

from config_database import DatabaseConnection


_MIGRATION_ID = "diario_e_engajamento_v1"
_LEDGER = "farmar_migration_structures"
_SEEDS_SINTOMAS = (
    ("Náuseas", "Comum"),
    ("Cansaço", "Comum"),
    ("Dor nas costas", "Comum"),
    ("Insônia", "Comum"),
    ("Azia", "Comum"),
    ("Inchaço", "Comum"),
    ("Ansiedade", "Emocional"),
)

_DDL = {
    "diario_gestacional": """
        CREATE TABLE diario_gestacional (
            id_diario BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            id_usuario INT NOT NULL,
            data_registro DATETIME NOT NULL,
            semana_gestacional TINYINT UNSIGNED NULL,
            horas_sono DECIMAL(4,2) NULL,
            humor VARCHAR(32) NULL,
            disposicao VARCHAR(32) NULL,
            observacoes TEXT NULL,
            alerta_critico_acionado BOOLEAN NOT NULL DEFAULT FALSE,
            criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id_diario),
            KEY idx_diario_usuario_data (id_usuario, data_registro),
            KEY idx_diario_semana (semana_gestacional),
            CONSTRAINT fk_diario_usuario FOREIGN KEY (id_usuario)
                REFERENCES usuarios (id_usuario)
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:diario_e_engajamento:v1'
    """,
    "sintomas": """
        CREATE TABLE sintomas (
            id_sintoma INT UNSIGNED NOT NULL AUTO_INCREMENT,
            nome VARCHAR(100) NOT NULL,
            categoria VARCHAR(40) NOT NULL DEFAULT 'Comum',
            PRIMARY KEY (id_sintoma),
            UNIQUE KEY uq_sintomas_nome (nome)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:diario_e_engajamento:v1'
    """,
    "registro_sintomas": """
        CREATE TABLE registro_sintomas (
            id_diario BIGINT UNSIGNED NOT NULL,
            id_sintoma INT UNSIGNED NOT NULL,
            PRIMARY KEY (id_diario, id_sintoma),
            KEY idx_registro_sintomas_sintoma (id_sintoma, id_diario),
            CONSTRAINT fk_registro_sintomas_diario FOREIGN KEY (id_diario)
                REFERENCES diario_gestacional (id_diario)
                ON UPDATE CASCADE ON DELETE RESTRICT,
            CONSTRAINT fk_registro_sintomas_sintoma FOREIGN KEY (id_sintoma)
                REFERENCES sintomas (id_sintoma)
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:diario_e_engajamento:v1'
    """,
    "tarefas_gestante": """
        CREATE TABLE tarefas_gestante (
            id_tarefa BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            id_usuario INT NOT NULL,
            descricao VARCHAR(500) NOT NULL,
            prazo DATE NULL,
            concluida BOOLEAN NOT NULL DEFAULT FALSE,
            criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id_tarefa),
            KEY idx_tarefas_usuario_status_prazo (id_usuario, concluida, prazo),
            CONSTRAINT fk_tarefas_usuario FOREIGN KEY (id_usuario)
                REFERENCES usuarios (id_usuario)
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:diario_e_engajamento:v1'
    """,
    "orientacoes_profissionais": """
        CREATE TABLE orientacoes_profissionais (
            id_orientacao BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            id_gestante INT NOT NULL,
            id_profissional INT NOT NULL,
            texto TEXT NOT NULL,
            criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id_orientacao),
            KEY idx_orientacoes_gestante_data (id_gestante, criado_em),
            KEY idx_orientacoes_profissional (id_profissional, id_gestante),
            CONSTRAINT fk_orientacoes_gestante FOREIGN KEY (id_gestante)
                REFERENCES usuarios (id_usuario)
                ON UPDATE CASCADE ON DELETE RESTRICT,
            CONSTRAINT fk_orientacoes_profissional FOREIGN KEY (id_profissional)
                REFERENCES usuarios (id_usuario)
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:diario_e_engajamento:v1'
    """,
    "conteudos_educativos": """
        CREATE TABLE conteudos_educativos (
            id_conteudo BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            titulo VARCHAR(200) NOT NULL,
            resumo TEXT NOT NULL,
            trimestre_alvo TINYINT UNSIGNED NULL,
            fonte VARCHAR(500) NULL,
            criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id_conteudo),
            KEY idx_conteudos_trimestre (trimestre_alvo)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:diario_e_engajamento:v1'
    """,
    "feedback_conteudos": """
        CREATE TABLE feedback_conteudos (
            id_feedback BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            id_usuario INT NOT NULL,
            id_conteudo BIGINT UNSIGNED NOT NULL,
            util BOOLEAN NOT NULL,
            criado_em TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (id_feedback),
            UNIQUE KEY uq_feedback_usuario_conteudo (id_usuario, id_conteudo),
            KEY idx_feedback_conteudo (id_conteudo),
            CONSTRAINT fk_feedback_usuario FOREIGN KEY (id_usuario)
                REFERENCES usuarios (id_usuario)
                ON UPDATE CASCADE ON DELETE RESTRICT,
            CONSTRAINT fk_feedback_conteudo FOREIGN KEY (id_conteudo)
                REFERENCES conteudos_educativos (id_conteudo)
                ON UPDATE CASCADE ON DELETE RESTRICT
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
          COMMENT='farmar:diario_e_engajamento:v1'
    """,
}

_COLUNAS = {
    "diario_gestacional": {"id_diario", "id_usuario", "data_registro", "semana_gestacional", "horas_sono", "humor", "disposicao", "observacoes", "alerta_critico_acionado", "criado_em"},
    "sintomas": {"id_sintoma", "nome", "categoria"},
    "registro_sintomas": {"id_diario", "id_sintoma"},
    "tarefas_gestante": {"id_tarefa", "id_usuario", "descricao", "prazo", "concluida", "criado_em"},
    "orientacoes_profissionais": {"id_orientacao", "id_gestante", "id_profissional", "texto", "criado_em"},
    "conteudos_educativos": {"id_conteudo", "titulo", "resumo", "trimestre_alvo", "fonte", "criado_em"},
    "feedback_conteudos": {"id_feedback", "id_usuario", "id_conteudo", "util", "criado_em"},
}
_TABELAS = tuple(_DDL)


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


def _tabelas(connection):
    return {linha[0] for linha in _fetchall(
        connection,
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE'",
    )}


def _colunas(connection, tabela):
    return {linha[0] for linha in _fetchall(
        connection,
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = DATABASE() AND table_name = ?",
        (tabela,),
    )}


def _estruturas(connection):
    if _LEDGER not in _tabelas(connection):
        return set()
    return {linha[0] for linha in _fetchall(
        connection,
        f"SELECT structure_name FROM `{_LEDGER}` WHERE migration_id = ?",
        (_MIGRATION_ID,),
    )}


def _registrar(connection, estrutura):
    _execute(
        connection,
        f"INSERT INTO `{_LEDGER}` (migration_id, structure_name) VALUES (?, ?)",
        (_MIGRATION_ID, estrutura),
    )
    connection.commit()


def apply():
    """Cria tabelas ausentes e valida estruturas preexistentes sem alterá-las."""
    connection = DatabaseConnection.get_connection()
    try:
        existentes = _tabelas(connection)
        if "usuarios" not in existentes:
            raise MigrationError("A tabela usuarios precisa existir antes da migration.")

        if _LEDGER not in existentes:
            _execute(connection, f"""
                CREATE TABLE `{_LEDGER}` (
                    migration_id VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
                    structure_name VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
                    registered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (migration_id, structure_name)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            connection.commit()
            existentes.add(_LEDGER)

        for tabela, ddl in _DDL.items():
            if tabela not in existentes:
                _execute(connection, ddl)
                connection.commit()
                _registrar(connection, f"table:{tabela}")
            ausentes = _COLUNAS[tabela] - _colunas(connection, tabela)
            if ausentes:
                raise MigrationError(
                    f"A tabela preexistente {tabela} é incompatível; "
                    "faltam colunas: " + ", ".join(sorted(ausentes))
                )

        # Insere catálogo inicial apenas quando a tabela foi criada por esta
        # execução; tabelas/catálogos preexistentes permanecem intocados.
        estruturas = _estruturas(connection)
        if "table:sintomas" in estruturas:
            for nome, categoria in _SEEDS_SINTOMAS:
                _execute(
                    connection,
                    "INSERT INTO sintomas (nome, categoria) VALUES (?, ?)",
                    (nome, categoria),
                )
            connection.commit()
        return _TABELAS
    finally:
        connection.close()


def rollback():
    """Remove apenas tabelas próprias e sem dados de usuário."""
    connection = DatabaseConnection.get_connection()
    try:
        existentes = _tabelas(connection)
        if _LEDGER not in existentes:
            if set(_TABELAS) & existentes:
                raise MigrationError("Rollback recusado: não há ledger para provar propriedade.")
            return
        registradas = _estruturas(connection)
        desconhecidas = registradas - {f"table:{tabela}" for tabela in _TABELAS}
        if desconhecidas:
            raise MigrationError("Rollback recusado: ledger contém estruturas desconhecidas.")
        proprias = {
            estrutura.removeprefix("table:")
            for estrutura in registradas
            if estrutura.startswith("table:")
        }
        sem_propriedade = (set(_TABELAS) & existentes) - proprias
        if sem_propriedade:
            raise MigrationError(
                "Rollback recusado: tabelas preexistentes sem ownership: "
                + ", ".join(sorted(sem_propriedade))
            )

        for tabela in proprias:
            if tabela not in existentes:
                continue
            linhas = _fetchall(connection, f"SELECT COUNT(*) FROM `{tabela}`")
            total = linhas[0][0]
            if tabela == "sintomas" and total:
                catalogo = _fetchall(connection, "SELECT nome, categoria FROM sintomas")
                if set(catalogo) != set(_SEEDS_SINTOMAS):
                    raise MigrationError("Rollback recusado: sintomas contém dados além do catálogo inicial.")
            elif total:
                raise MigrationError(f"Rollback recusado: {tabela} contém registros.")

        # As FKs tornam esta ordem segura e preservam qualquer estrutura externa.
        for tabela in (
            "feedback_conteudos", "conteudos_educativos",
            "orientacoes_profissionais", "tarefas_gestante",
            "registro_sintomas", "sintomas", "diario_gestacional",
        ):
            if tabela in proprias and tabela in existentes:
                _execute(connection, f"DROP TABLE `{tabela}`")
        if proprias:
            marcadores = ", ".join("?" for _ in proprias)
            _execute(
                connection,
                f"DELETE FROM `{_LEDGER}` WHERE migration_id = ? "
                f"AND structure_name IN ({marcadores})",
                (_MIGRATION_ID, *(f"table:{t}" for t in proprias)),
            )
            connection.commit()
    finally:
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("up", "down"))
    args = parser.parse_args()
    if args.action == "up":
        apply()
        print("Tabelas de diário e engajamento preparadas.")
    else:
        rollback()
        print("Tabelas próprias e vazias removidas.")


if __name__ == "__main__":
    try:
        main()
    except MigrationError as error:
        print(f"Migration recusada: {error}", file=sys.stderr)
        raise SystemExit(2) from error
