import pytest

from config_database import MySQLConnectionAdapter


class CursorMySQLSimulado:
    def __init__(self, buffered, linhas):
        self.buffered = buffered
        self.linhas = list(linhas)
        self.fechado = False
        self.resultado_pendente = bool(linhas) and not buffered
        self.consulta_executada = None
        self.parametros_executados = None

    def execute(self, consulta, parametros=()):
        self.consulta_executada = consulta
        self.parametros_executados = parametros
        return self

    def fetchone(self):
        return self.linhas.pop(0) if self.linhas else None

    def close(self):
        self.fechado = True
        self.resultado_pendente = False


class ConexaoMySQLSimulada:
    def __init__(self):
        self.cursores = []
        self.fechada = False

    def cursor(self, buffered=False, dictionary=False):
        del dictionary
        cursor = CursorMySQLSimulado(
            buffered,
            [("primeira linha",), ("linha restante",)],
        )
        self.cursores.append(cursor)
        return cursor

    def commit(self):
        if any(cursor.resultado_pendente for cursor in self.cursores):
            raise RuntimeError("Unread result found")

    def rollback(self):
        pass

    def close(self):
        self.fechada = True


def test_resultado_com_multiplas_linhas_nao_fica_pendente_no_commit():
    mysql = ConexaoMySQLSimulada()
    conexao = MySQLConnectionAdapter(mysql)

    resultado = conexao.execute(
        "SELECT valor FROM tabela WHERE id = ?",
        (7,),
    ).fetchone()
    conexao.commit()
    conexao.close()

    assert resultado == ("primeira linha",)
    assert mysql.cursores[0].buffered
    assert mysql.cursores[0].consulta_executada == (
        "SELECT valor FROM tabela WHERE id = %s"
    )
    assert mysql.cursores[0].parametros_executados == (7,)
    assert mysql.cursores[0].fechado
    assert mysql.fechada


def test_conexao_fecha_cursores_ainda_abertos():
    mysql = ConexaoMySQLSimulada()
    conexao = MySQLConnectionAdapter(mysql)
    cursor = conexao.cursor()

    conexao.close()

    assert cursor._fechado
    assert mysql.cursores[0].fechado
    assert mysql.fechada


def test_mysql_cursor_buffered_e_repassa_erros_de_fechar_cursor():
    class CursorQueFalha(CursorMySQLSimulado):
        def close(self):
            raise RuntimeError("cursor close failure")

    class ConexaoComCursorQueFalha(ConexaoMySQLSimulada):
        def cursor(self, buffered=False, dictionary=False):
            del dictionary
            cursor = CursorQueFalha(buffered, [])
            self.cursores.append(cursor)
            return cursor

    mysql = ConexaoComCursorQueFalha()
    conexao = MySQLConnectionAdapter(mysql)
    conexao.cursor()

    with pytest.raises(RuntimeError, match="cursor close failure"):
        conexao.close()

    assert mysql.fechada
