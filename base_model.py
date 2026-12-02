from __future__ import annotations

from contextlib import contextmanager
import logging

import mysql.connector

from config_database import DatabaseConnection, DatabaseConnectionError


logger = logging.getLogger(__name__)


def _registrar_falha_mysql(erro):
    """Registra metadados do erro sem incluir consultas ou dados pessoais."""
    logger.error(
        "Falha na persistência MySQL: tipo=%s mysql_errno=%s sqlstate=%s",
        type(erro).__name__,
        getattr(erro, "errno", None),
        getattr(erro, "sqlstate", None),
    )


def _obter_conexao():
    try:
        return DatabaseConnection.get_connection()
    except (DatabaseConnectionError, mysql.connector.Error) as erro:
        _registrar_falha_mysql(erro)
        raise


class BaseModel:
    """Classe base para operações CRUD com gerenciamento seguro de conexão e cursor."""

    @contextmanager
    def transaction(self):
        """Abre uma transação MySQL para operações relacionadas."""
        conn = _obter_conexao()
        try:
            cursor = conn.execute("START TRANSACTION")
            cursor.close()
            yield conn
            conn.commit()
        except BaseException as erro:
            if isinstance(erro, (DatabaseConnectionError, mysql.connector.Error)):
                _registrar_falha_mysql(erro)
            try:
                conn.rollback()
            except Exception as erro_rollback:
                _registrar_falha_mysql(erro_rollback)
            raise
        finally:
            conn.close()

    def fetch_all(self, query: str, params: tuple | None = None) -> list[dict]:
        conn = _obter_conexao()
        cursor = None
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(query, params or ())
            return cursor.fetchall()
        except (DatabaseConnectionError, mysql.connector.Error) as erro:
            _registrar_falha_mysql(erro)
            raise
        finally:
            if cursor is not None:
                cursor.close()
            conn.close()

    def fetch_one(self, query: str, params: tuple | None = None) -> dict | None:
        conn = _obter_conexao()
        cursor = None
        try:
            cursor = conn.cursor(dictionary=True)
            cursor.execute(query, params or ())
            return cursor.fetchone()
        except (DatabaseConnectionError, mysql.connector.Error) as erro:
            _registrar_falha_mysql(erro)
            raise
        finally:
            if cursor is not None:
                cursor.close()
            conn.close()

    def execute_query(self, query: str, params: tuple | None = None) -> int:
        conn = _obter_conexao()
        cursor = None
        try:
            cursor = conn.cursor()
            cursor.execute(query, params or ())
            conn.commit()
            return cursor.lastrowid
        except Exception as err:
            if isinstance(err, (DatabaseConnectionError, mysql.connector.Error)):
                _registrar_falha_mysql(err)
            try:
                conn.rollback()
            except Exception as erro_rollback:
                _registrar_falha_mysql(erro_rollback)
            raise
        finally:
            if cursor is not None:
                cursor.close()
            conn.close()