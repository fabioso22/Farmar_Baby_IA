from base_model import BaseModel
from config_database import MySQLConnectionAdapter


class CursorSimulado:
    def __init__(self):
        self.linhas = [{"valor": 12}, {"valor": 13}]
        self.consulta = None
        self.parametros = None
        self.fechado = False

    def execute(self, consulta, parametros=()):
        self.consulta = consulta
        self.parametros = parametros
        return self

    def fetchone(self):
        return self.linhas.pop(0) if self.linhas else None

    def close(self):
        self.fechado = True


class ConexaoSimulada:
    def __init__(self):
        self.cursor_simulado = CursorSimulado()
        self.fechada = False

    def cursor(self, buffered=False, dictionary=False):
        assert buffered
        assert dictionary
        return self.cursor_simulado

    def commit(self):
        pass

    def rollback(self):
        pass

    def close(self):
        self.fechada = True


def test_fetch_one_usa_cursor_buffered_e_fecha_cursor_com_linhas_restantes(
    monkeypatch,
):
    mysql = ConexaoSimulada()
    monkeypatch.setattr(
        "base_model.DatabaseConnection.get_connection",
        lambda: MySQLConnectionAdapter(mysql),
    )

    resultado = BaseModel().fetch_one(
        "SELECT valor FROM tabela WHERE id = ?",
        (4,),
    )

    assert resultado == {"valor": 12}
    assert mysql.cursor_simulado.consulta == (
        "SELECT valor FROM tabela WHERE id = %s"
    )
    assert mysql.cursor_simulado.parametros == (4,)
    assert mysql.cursor_simulado.fechado
    assert mysql.fechada
