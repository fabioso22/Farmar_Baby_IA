import hashlib
import hmac
import logging
import os
from contextlib import contextmanager
from datetime import date, datetime

import mysql.connector

from config_database import (
    DatabaseConnection,
    DatabaseConnectionError,
)

DatabaseConnection.load_environment(
    os.path.dirname(os.path.abspath(__file__))
)

logger = logging.getLogger(__name__)

_DDL_MYSQL = """
    CREATE TABLE IF NOT EXISTS usuarios (
        id_usuario INT AUTO_INCREMENT PRIMARY KEY,
        nome_completo TEXT NOT NULL,
        email VARCHAR(255) NOT NULL UNIQUE,
        telefone TEXT NOT NULL,
        data_nascimento DATE NOT NULL,
        senha_hast VARCHAR(255) NOT NULL,
        tipo VARCHAR(32) NOT NULL DEFAULT 'gestante',
        origem_registro ENUM('legado', 'real', 'demo')
            NOT NULL DEFAULT 'legado',
        lote_demo_id CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NULL,
        KEY idx_usuarios_origem_tipo (origem_registro, tipo),
        KEY idx_usuarios_lote_demo (lote_demo_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


class ErroBanco(Exception):
    """Indica uma falha de acesso ou operação no banco de dados."""


def _registrar_falha_banco(erro):
    """Registra metadados técnicos sem dados sensíveis."""
    causa = erro
    while causa.__cause__ is not None:
        causa = causa.__cause__

    detalhe_configuracao = None
    if isinstance(erro, DatabaseConnectionError) and not isinstance(
        causa, mysql.connector.Error
    ):
        detalhe_configuracao = str(erro)

    logger.error(
        "Falha de banco: tipo=%s mysql_errno=%s sqlstate=%s "
        "detalhe_configuracao=%s",
        type(causa).__name__,
        getattr(causa, "errno", None),
        getattr(causa, "sqlstate", None),
        detalhe_configuracao,
    )


@contextmanager
def _conectar():
    """Fornece uma conexão transacional e garante rollback e fechamento."""
    conexao = None
    falha_principal = False
    try:
        conexao = DatabaseConnection.get_connection()
        yield conexao
        conexao.commit()
    except DatabaseConnectionError as erro:
        falha_principal = True
        if conexao is not None:
            try:
                conexao.rollback()
            except Exception as erro_rollback:
                _registrar_falha_banco(erro_rollback)
        _registrar_falha_banco(erro)
        raise ErroBanco(str(erro)) from erro
    except mysql.connector.Error as erro:
        falha_principal = True
        if conexao is not None:
            try:
                conexao.rollback()
            except Exception as erro_rollback:
                _registrar_falha_banco(erro_rollback)
        _registrar_falha_banco(erro)
        raise ErroBanco(
            "Não foi possível acessar os dados. Tente novamente."
        ) from erro
    except BaseException:
        falha_principal = True
        if conexao is not None:
            try:
                conexao.rollback()
            except Exception as erro_rollback:
                _registrar_falha_banco(erro_rollback)
        raise
    finally:
        if conexao is not None:
            try:
                conexao.close()
            except Exception as erro_fechamento:
                _registrar_falha_banco(erro_fechamento)
                if not falha_principal:
                    if isinstance(
                        erro_fechamento,
                        (
                            DatabaseConnectionError,
                            mysql.connector.Error,
                        ),
                    ):
                        raise ErroBanco(
                            "Não foi possível acessar os dados. Tente novamente."
                        ) from erro_fechamento
                    raise


def _gerar_hash(senha, salt=None):
    """Gera um hash seguro da senha, sem armazenar a senha pura."""
    if salt is None:
        salt = os.urandom(16)

    resultado = hashlib.pbkdf2_hmac(
        "sha256",
        senha.encode("utf-8"),
        salt,
        100_000,
    )
    return salt.hex() + ":" + resultado.hex()


def _conferir_hash(senha, hash_guardado):
    """Compara uma senha digitada com o hash armazenado."""
    try:
        salt_hex, _ = hash_guardado.split(":", 1)
        novo = _gerar_hash(senha, bytes.fromhex(salt_hex))
        return hmac.compare_digest(novo, hash_guardado)
    except (ValueError, TypeError):
        return False


def _verificar_senha(senha, credencial):
    """Valida hash PBKDF2 ou senha legada e sinaliza migração necessária."""
    try:
        salt_hex, digest_hex = credencial.split(":")
        salt = bytes.fromhex(salt_hex)
        digest = bytes.fromhex(digest_hex)
    except (AttributeError, ValueError):
        salt = digest = None

    if salt is not None and len(salt) == 16 and len(digest) == 32:
        return _conferir_hash(senha, credencial), False

    return hmac.compare_digest(senha.encode("utf-8"), credencial.encode("utf-8")), True


def _data_para_banco(data_nasc):
    """Converte a data da tela para o formato ISO usado no banco."""
    if isinstance(data_nasc, (date, datetime)):
        return data_nasc.strftime("%Y-%m-%d")

    data_nasc = data_nasc.strip()
    for formato in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(data_nasc, formato).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError("Data de nascimento inválida.")


def _data_para_tela(data_nasc):
    """Converte a data ISO do banco para o formato exibido pela tela."""
    if isinstance(data_nasc, (date, datetime)):
        return data_nasc.strftime("%d/%m/%Y")

    data_nasc = str(data_nasc)
    if "/" in data_nasc:
        return data_nasc
    return datetime.strptime(data_nasc, "%Y-%m-%d").strftime("%d/%m/%Y")


def criar_tabelas():
    """Cria a tabela de usuários, se necessário."""
    with _conectar() as conexao:
        conexao.execute(_DDL_MYSQL)


def cadastrar_usuario(nome, email, telefone, data_nasc, senha, tipo="gestante"):
    """Cadastra usuário. Retorna (True, mensagem) ou (False, motivo)."""
    if tipo not in ("gestante", "profissional"):
        return False, "Tipo de usuário inválido."
    try:
        data_nascimento = _data_para_banco(data_nasc)
    except (AttributeError, ValueError):
        return False, "Data de nascimento inválida."

    try:
        criar_tabelas()
        with _conectar() as conexao:
            usuario_existente = conexao.execute(
                """
                SELECT id_usuario
                FROM usuarios
                WHERE LOWER(email) = ?
                  AND origem_registro IN ('legado', 'real')
                LIMIT 1
                """,
                (email.strip().lower(),),
            ).fetchone()
            if usuario_existente is not None:
                return False, "Este e-mail já está cadastrado."

            try:
                conexao.execute(
                    """
                    INSERT INTO usuarios
                        (nome_completo, email, telefone, data_nascimento, senha_hast, tipo, origem_registro)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        nome.strip(),
                        email.strip().lower(),
                        telefone.strip(),
                        data_nascimento,
                        _gerar_hash(senha),
                        tipo,
                        "real",
                    ),
                )
            except mysql.connector.IntegrityError:
                return False, "Este e-mail já está cadastrado."

        return True, "Cadastro realizado com sucesso!"

    except ErroBanco as erro:
        return False, str(erro)


def validar_login(email, senha, tipo="gestante"):
    """Valida e-mail, senha e perfil. Retorna os dados do usuário ou None."""
    if tipo not in ("gestante", "profissional"):
        return None

    criar_tabelas()

    with _conectar() as conexao:
        linhas = conexao.execute(
            """
            SELECT id_usuario, nome_completo, email, tipo, senha_hast
            FROM usuarios
            WHERE email = ?
              AND tipo = ?
              AND origem_registro IN ('legado', 'real')
            ORDER BY id_usuario
            LIMIT 2
            """,
            (email.strip().lower(), tipo),
        ).fetchall()

        if not linhas:
            return None
        if len(linhas) > 1:
            logger.warning(
                "Autenticação recusada: mais de uma conta operacional "
                "corresponde ao e-mail e perfil informados."
            )
            return None

        usuario_id, nome, email_banco, tipo_banco, credencial = linhas[0]
        senha_valida, migrar_hash = _verificar_senha(senha, credencial)
        if tipo_banco != tipo or not senha_valida:
            return None
        if migrar_hash:
            conexao.execute(
                """
                UPDATE usuarios
                SET senha_hast = ?
                WHERE id_usuario = ? AND senha_hast = ?
                """,
                (_gerar_hash(senha), usuario_id, credencial),
            )

    return {
        "id": usuario_id,
        "nome": nome,
        "email": email_banco,
        "tipo": tipo_banco,
    }


def listar_usuarios(tipo="gestante"):
    """
    Lista usuários de um perfil para preencher as telas do sistema.

    Retorna somente id, nome, e-mail e tipo; não retorna telefone, data de
    nascimento nem hash da senha, pois essas informações não são necessárias
    para a lista de pacientes do painel profissional.
    """
    if tipo not in ("gestante", "profissional"):
        return []

    criar_tabelas()

    with _conectar() as conexao:
        linhas = conexao.execute(
            """
            SELECT id_usuario, nome_completo, email, tipo
            FROM usuarios
            WHERE tipo = ?
              AND origem_registro IN ('legado', 'real')
            ORDER BY LOWER(nome_completo)
            """,
            (tipo,),
        ).fetchall()

    return [
        {
            "id": linha[0],
            "nome": linha[1],
            "email": linha[2],
            "tipo": linha[3],
        }
        for linha in linhas
    ]


def obter_usuario(email, usuario_id=None):
    """Retorna dados cadastrais de um usuário, sem expor o hash da senha."""
    criar_tabelas()

    with _conectar() as conexao:
        consulta = """
            SELECT id_usuario, nome_completo, email, telefone, data_nascimento, tipo
            FROM usuarios
            WHERE origem_registro IN ('legado', 'real')
        """
        parametros = ()
        if usuario_id is not None:
            consulta += " AND id_usuario = ? AND LOWER(email) = ?"
            parametros = (usuario_id, email.strip().lower())
        else:
            consulta += " AND LOWER(email) = ? LIMIT 2"
            parametros = (email.strip().lower(),)

        linhas = conexao.execute(
            consulta,
            parametros,
        ).fetchall()

    if len(linhas) > 1:
        logger.warning(
            "Consulta de usuário recusada: e-mail duplicado entre contas "
            "operacionais."
        )
        return None
    if not linhas:
        return None

    linha = linhas[0]

    return {
        "id": linha[0],
        "nome": linha[1],
        "email": linha[2],
        "telefone": linha[3],
        "data_nasc": _data_para_tela(linha[4]),
        "tipo": linha[5],
    }