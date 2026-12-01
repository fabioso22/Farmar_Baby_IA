from decimal import Decimal

import pytest

import base_model
import repositorio_clinico
from repositorio_clinico import ErroPersistenciaClinica, RepositorioClinico


class CursorSimulado:
    def __init__(self, linhas=(), lastrowid=None, rowcount=1):
        self.linhas = list(linhas)
        self.lastrowid = lastrowid
        self.rowcount = rowcount
        self.fechado = False

    def fetchone(self):
        return self.linhas.pop(0) if self.linhas else None

    def fetchall(self):
        linhas = self.linhas[:]
        self.linhas.clear()
        return linhas

    def close(self):
        self.fechado = True


class ConexaoSimulada:
    def __init__(self):
        self.consultas = []
        self.cursores = []
        self.commits = 0
        self.rollbacks = 0
        self.fechada = False

    def execute(self, query, parametros=()):
        normalizada = " ".join(query.split())
        self.consultas.append((normalizada, parametros))
        if normalizada.startswith(
            "SELECT tipo, origem_registro, lote_demo_id FROM usuarios"
        ):
            cursor = CursorSimulado([("gestante", "real", None)])
        elif normalizada.startswith("INSERT INTO sinais_vitais"):
            cursor = CursorSimulado(lastrowid=23)
        else:
            cursor = CursorSimulado()
        self.cursores.append(cursor)
        return cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.fechada = True


def test_registrar_sinais_vitais_grava_na_tabela_existente_com_origem_manual(
    monkeypatch,
):
    conexao = ConexaoSimulada()
    monkeypatch.setattr(
        base_model.DatabaseConnection,
        "get_connection",
        lambda: conexao,
    )

    registro_id = RepositorioClinico().registrar_sinais_vitais(
        usuario_id=7,
        bpm=78,
        pa_sistolica=112,
        pa_diastolica=72,
        spo2="98.5",
        temperatura="36.6",
    )

    insercao, parametros = next(
        item
        for item in conexao.consultas
        if item[0].startswith("INSERT INTO sinais_vitais")
    )
    assert registro_id == 23
    assert "origem, usuarios_id_usuario" in insercao
    assert "VALUES (?, ?, ?, ?, ?, ?, 'Manual', ?)" in insercao
    assert parametros[1:] == (
        78,
        112,
        72,
        Decimal("98.5"),
        Decimal("36.6"),
        7,
    )
    assert parametros[0] in {
        "segunda", "terça", "quarta", "quinta", "sexta", "sabado", "domingo"
    }
    assert conexao.commits == 1
    assert conexao.fechada
    assert all(cursor.fechado for cursor in conexao.cursores)


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("bpm", 0),
        ("pa_sistolica", 0),
        ("pa_diastolica", 0),
        ("spo2", "101"),
        ("temperatura", "46"),
    ],
)
def test_registro_vital_invalido_e_recusado_antes_da_conexao(
    monkeypatch, campo, valor
):
    def conexao_nao_esperada():
        raise AssertionError("Não deveria abrir conexão para dados inválidos.")

    monkeypatch.setattr(
        base_model.DatabaseConnection,
        "get_connection",
        conexao_nao_esperada,
    )
    dados = {
        "usuario_id": 7,
        "bpm": 78,
        "pa_sistolica": 112,
        "pa_diastolica": 72,
        "spo2": "98.5",
        "temperatura": "36.6",
    }
    dados[campo] = valor

    with pytest.raises(ErroPersistenciaClinica):
        RepositorioClinico().registrar_sinais_vitais(**dados)


def test_pacientes_profissional_ficam_limitadas_a_vinculo_de_consulta(
    monkeypatch,
):
    chamadas = []
    repositorio = RepositorioClinico()
    monkeypatch.setattr(
        repositorio,
        "fetch_all",
        lambda query, parametros=(): chamadas.append(
            (" ".join(query.split()), parametros)
        ) or [],
    )

    assert repositorio.listar_pacientes_profissional(19) == []
    consulta, parametros = chamadas[0]

    assert parametros == (19, 19)
    assert "EXISTS ( SELECT 1 FROM consultas" in consulta
    assert "c.usuarios_id_profissional = ?" in consulta
    assert "u.lote_demo_id IS NULL" in consulta


def test_alertas_profissional_usa_alertas_persistidos_e_vinculo_existente(
    monkeypatch,
):
    chamadas = []
    repositorio = RepositorioClinico()
    monkeypatch.setattr(
        repositorio,
        "fetch_all",
        lambda query, parametros=(): chamadas.append(
            (" ".join(query.split()), parametros)
        ) or [],
    )

    assert repositorio.listar_alertas_profissional(19) == []
    consulta, parametros = chamadas[0]

    assert parametros == (19,)
    assert "FROM alertas_clinicos a" in consulta
    assert "a.resolvido <> 'sim'" in consulta
    assert "c.usuarios_id_profissional = ?" in consulta
