from datetime import date, datetime

import pytest

import demo_lotes
from repositorio_clinico import ErroPersistenciaClinica, RepositorioClinico


LOTE_DEMO_ID = "00000000-0000-4000-8000-000000000001"


class CursorSimulado:
    def __init__(self, rows=(), rowcount=1, lastrowid=51):
        self.rows = list(rows)
        self.rowcount = rowcount
        self.lastrowid = lastrowid
        self.closed = False

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows

    def close(self):
        self.closed = True


class ConexaoClinicaSimulada:
    def __init__(
        self,
        tipo="gestante",
        origem="real",
        lote_usuario=None,
        gestacao=(7, "real", None),
        falhar_manifesto=False,
        medicao_existente=None,
    ):
        self.tipo = tipo
        self.origem = origem
        self.lote_usuario = lote_usuario
        self.gestacao = gestacao
        self.falhar_manifesto = falhar_manifesto
        self.medicao_existente = medicao_existente
        self.consultas = []
        self.commits = 0
        self.rollbacks = 0
        self.fechada = False

    def execute(self, query, parametros=()):
        normalizada = " ".join(query.split())
        self.consultas.append((normalizada, parametros))

        if normalizada == "START TRANSACTION":
            return CursorSimulado()
        if normalizada.startswith(
            "SELECT tipo, origem_registro, lote_demo_id FROM usuarios"
        ):
            return CursorSimulado(
                [(self.tipo, self.origem, self.lote_usuario)]
            )
        if normalizada.startswith(
            "SELECT dg.usuarios_id_usuario, u.origem_registro, u.lote_demo_id"
        ):
            return CursorSimulado([self.gestacao] if self.gestacao else [])
        if normalizada.startswith(
            "SELECT id_medicao_prenatal, dados_gestacao_id_dados_gestacao"
        ):
            return CursorSimulado(
                [self.medicao_existente] if self.medicao_existente else []
            )
        if normalizada.startswith(
            "SELECT usuarios_id_usuario FROM dados_gestacao"
        ):
            return CursorSimulado([(7,)])
        if normalizada.startswith("SELECT 1 FROM demo_lote_registros"):
            return CursorSimulado([(1,)])
        if normalizada.startswith(
            "SELECT id_lote_demo, status, generator_version"
        ):
            return CursorSimulado(
                [(LOTE_DEMO_ID, "generating", "test", None, None, None)]
            )
        if normalizada.startswith("SELECT 1 FROM medicoes_prenatais t"):
            return CursorSimulado([(1,)])
        if normalizada.startswith("SELECT 1 FROM exames_laboratoriais t"):
            return CursorSimulado([(1,)])
        if normalizada.startswith("SELECT 1 FROM acompanhamentos_fetais t"):
            return CursorSimulado([(1,)])
        if normalizada.startswith("INSERT INTO demo_lote_registros"):
            if self.falhar_manifesto:
                raise RuntimeError("falha simulada ao gravar manifesto")
            return CursorSimulado()
        if normalizada.startswith("INSERT INTO "):
            return CursorSimulado(lastrowid=51)

        raise AssertionError(f"Consulta não simulada: {normalizada}")

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.fechada = True


def _conectar(monkeypatch, connection):
    monkeypatch.setattr(
        demo_lotes.DatabaseConnection,
        "get_connection",
        lambda: connection,
    )


def test_insere_medicao_e_valida_usuario_e_gestacao_na_mesma_transacao(
    monkeypatch,
):
    connection = ConexaoClinicaSimulada(gestacao=(7, "real", None))
    _conectar(monkeypatch, connection)

    registro_id = RepositorioClinico().criar_medicao_prenatal(
        usuario_id=7,
        gestacao_id=12,
        registrado_em=datetime(2025, 1, 2, 10, 30),
        semana_gestacional=20,
        peso_kg="63.25",
        id_origem_local="a" * 32,
    )

    assert registro_id == 51
    insercao = next(
        (query, params)
        for query, params in connection.consultas
        if query.startswith("INSERT INTO medicoes_prenatais")
    )
    assert "VALUES (?, ?, ?, ?, ?, ?, ?, ?)" in insercao[0]
    assert insercao[1] == (
        7,
        12,
        datetime(2025, 1, 2, 10, 30),
        20,
        "63.25",
        None,
        None,
        "a" * 32,
    )
    assert any("FOR UPDATE" in query for query, _ in connection.consultas)
    assert connection.commits == 1
    assert connection.rollbacks == 0
    assert connection.fechada


def test_exame_demo_registra_manifesto_no_mesmo_commit(monkeypatch):
    id_lote = LOTE_DEMO_ID
    connection = ConexaoClinicaSimulada(
        origem="demo",
        lote_usuario=id_lote,
        gestacao=None,
    )
    _conectar(monkeypatch, connection)

    registro_id = RepositorioClinico().criar_exame_laboratorial(
        usuario_id=7,
        tipo_exame="Hemograma",
        solicitado_em=date(2025, 1, 2),
        resultado_textual=None,
        lote_demo_id=id_lote,
    )

    assert registro_id == 51
    manifesto = next(
        (query, params)
        for query, params in connection.consultas
        if query.startswith("INSERT INTO demo_lote_registros")
    )
    assert manifesto[1] == (id_lote, "exames_laboratoriais", "51")
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_nao_cria_registro_para_usuario_de_outro_lote(monkeypatch):
    connection = ConexaoClinicaSimulada(
        origem="demo",
        lote_usuario="00000000-0000-4000-8000-000000000002",
        gestacao=None,
    )
    _conectar(monkeypatch, connection)

    with pytest.raises(ErroPersistenciaClinica, match="não pertence"):
        RepositorioClinico().criar_medicao_prenatal(
            usuario_id=7,
            registrado_em=datetime(2025, 1, 2),
            peso_kg=62,
            lote_demo_id=LOTE_DEMO_ID,
        )

    assert not any(
        query.startswith("INSERT INTO") for query, _ in connection.consultas
    )
    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_nao_associa_clinica_a_usuario_profissional(monkeypatch):
    connection = ConexaoClinicaSimulada(tipo="profissional")
    _conectar(monkeypatch, connection)

    with pytest.raises(ErroPersistenciaClinica, match="gestante"):
        RepositorioClinico().criar_medicao_prenatal(
            usuario_id=7,
            registrado_em=datetime(2025, 1, 2),
            peso_kg=62,
        )

    assert not any(
        query.startswith("INSERT INTO") for query, _ in connection.consultas
    )
    assert connection.rollbacks == 1


def test_falha_ao_registrar_manifesto_reverte_insercao_clinica(monkeypatch):
    id_lote = LOTE_DEMO_ID
    connection = ConexaoClinicaSimulada(
        origem="demo",
        lote_usuario=id_lote,
        gestacao=None,
        falhar_manifesto=True,
    )
    _conectar(monkeypatch, connection)

    with pytest.raises(RuntimeError, match="manifesto"):
        RepositorioClinico().criar_medicao_prenatal(
            usuario_id=7,
            registrado_em=datetime(2025, 1, 2),
            peso_kg=62,
            lote_demo_id=id_lote,
        )

    assert any(
        query.startswith("INSERT INTO medicoes_prenatais")
        for query, _ in connection.consultas
    )
    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_acompanhamento_fetal_aceita_campos_de_crescimento_opcionais(
    monkeypatch,
):
    connection = ConexaoClinicaSimulada(gestacao=(7, "real", None))
    _conectar(monkeypatch, connection)

    registro_id = RepositorioClinico().criar_acompanhamento_fetal(
        gestacao_id=12,
        registrado_em=datetime(2025, 1, 2, 10),
        bpm_fetal=145,
    )

    assert registro_id == 51
    insercao = next(
        (query, params)
        for query, params in connection.consultas
        if query.startswith("INSERT INTO acompanhamentos_fetais")
    )
    assert insercao[1] == (
        12,
        1,
        datetime(2025, 1, 2, 10),
        145,
        None,
        None,
        None,
        None,
    )
    assert connection.commits == 1


def test_nao_aceita_gestacao_de_outro_usuario(monkeypatch):
    connection = ConexaoClinicaSimulada(gestacao=(8, "real", None))
    _conectar(monkeypatch, connection)

    with pytest.raises(ErroPersistenciaClinica, match="não pertence"):
        RepositorioClinico().criar_medicao_prenatal(
            usuario_id=7,
            gestacao_id=12,
            registrado_em=datetime(2025, 1, 2),
            peso_kg=60,
        )

    assert not any(
        query.startswith("INSERT INTO") for query, _ in connection.consultas
    )
    assert connection.rollbacks == 1


class RepositorioLeituraSimulado(RepositorioClinico):
    def __init__(self):
        self.consultas = []

    def fetch_all(self, query, params=None):
        self.consultas.append((" ".join(query.split()), params))
        return []


def test_listagem_operacional_exclui_demo_e_origens_incorretas():
    repositorio = RepositorioLeituraSimulado()

    assert repositorio.listar_medicoes_prenatais(7) == []
    query, parametros = repositorio.consultas[0]

    assert "u.origem_registro IN ('legado', 'real')" in query
    assert "u.lote_demo_id IS NULL" in query
    assert "demo_lote_registros" not in query
    assert parametros == (7,)


def test_listagem_demo_exige_uuid_exato_e_chave_manifestada():
    id_lote = LOTE_DEMO_ID
    repositorio = RepositorioLeituraSimulado()

    repositorio.listar_exames_laboratoriais(7, id_lote)
    query, parametros = repositorio.consultas[0]

    assert "u.origem_registro = 'demo'" in query
    assert "u.lote_demo_id = ?" in query
    assert "m.tipo_registro = 'exames_laboratoriais'" in query
    assert "m.chave_primaria" in query
    assert parametros == (7, id_lote)


def test_listagem_de_fetos_usa_escopo_real_legado_ou_manifesto():
    repositorio = RepositorioLeituraSimulado()
    repositorio.listar_acompanhamentos_fetais(12)
    query, parametros = repositorio.consultas[0]

    assert "u.origem_registro IN ('legado', 'real')" in query
    assert "u.lote_demo_id IS NULL" in query
    assert parametros == (12,)


def test_recusa_gestacao_demo_de_outro_lote(monkeypatch):
    connection = ConexaoClinicaSimulada(
        origem="demo",
        lote_usuario=LOTE_DEMO_ID,
        gestacao=(
            7,
            "demo",
            "00000000-0000-4000-8000-000000000002",
        ),
    )
    _conectar(monkeypatch, connection)

    with pytest.raises(ErroPersistenciaClinica, match="lote"):
        RepositorioClinico().criar_medicao_prenatal(
            usuario_id=7,
            gestacao_id=12,
            registrado_em=datetime(2025, 1, 2),
            peso_kg=62,
            lote_demo_id=LOTE_DEMO_ID,
        )

    assert not any(
        query.startswith("INSERT INTO") for query, _ in connection.consultas
    )
    assert connection.rollbacks == 1


def test_importacao_repetida_retorna_medicao_existente_sem_inserir(monkeypatch):
    id_origem = "a" * 32
    existente = (
        51,
        12,
        datetime(2025, 1, 2, 10, 30),
        20,
        63.25,
        None,
        None,
        id_origem,
    )
    connection = ConexaoClinicaSimulada(
        gestacao=(7, "real", None),
        medicao_existente=existente,
    )
    _conectar(monkeypatch, connection)

    registro_id = RepositorioClinico().criar_medicao_prenatal(
        usuario_id=7,
        gestacao_id=12,
        registrado_em=datetime(2025, 1, 2, 10, 30),
        semana_gestacional=20,
        peso_kg=63.25,
        id_origem_local=id_origem,
    )

    assert registro_id == 51
    assert not any(
        query.startswith("INSERT INTO medicoes_prenatais")
        for query, _ in connection.consultas
    )
    assert connection.commits == 1
    assert connection.rollbacks == 0


def test_mesmo_id_de_origem_com_dados_divergentes_falha_sem_sobrescrever(
    monkeypatch,
):
    existente = (
        51,
        12,
        datetime(2025, 1, 2, 10, 30),
        20,
        63.25,
        None,
        None,
        "a" * 32,
    )
    connection = ConexaoClinicaSimulada(
        gestacao=(7, "real", None),
        medicao_existente=existente,
    )
    _conectar(monkeypatch, connection)

    with pytest.raises(
        ErroPersistenciaClinica,
        match="dados diferentes",
    ):
        RepositorioClinico().criar_medicao_prenatal(
            usuario_id=7,
            gestacao_id=12,
            registrado_em=datetime(2025, 1, 2, 10, 30),
            semana_gestacional=20,
            peso_kg=64.25,
            id_origem_local="a" * 32,
        )

    assert not any(
        query.startswith("INSERT INTO medicoes_prenatais")
        for query, _ in connection.consultas
    )
    assert connection.commits == 0
    assert connection.rollbacks == 1


def test_fuso_horario_e_recusado_sem_conversao_implicita():
    with pytest.raises(ErroPersistenciaClinica, match="fuso"):
        RepositorioClinico().criar_medicao_prenatal(
            usuario_id=7,
            registrado_em=datetime.fromisoformat(
                "2025-01-02T10:00:00+00:00"
            ),
            peso_kg=60,
        )


@pytest.mark.parametrize(
    "argumentos",
    [
        {"peso_kg": None},
        {"peso_kg": 19.99},
        {"peso_kg": 300.01},
        {"semana_gestacional": 0, "peso_kg": 60},
        {"semana_gestacional": 43, "peso_kg": 60},
        {"pressao_sistolica": 19, "pressao_diastolica": 80},
        {"pressao_sistolica": 120, "pressao_diastolica": 201},
        {"pressao_sistolica": 301, "pressao_diastolica": 80},
    ],
)
def test_medicao_exige_valor_clinico_valido(argumentos):
    if "pressao_sistolica" in argumentos:
        argumentos.setdefault("pressao_diastolica", 80)
    parametros = {
        "usuario_id": 7,
        "registrado_em": datetime(2025, 1, 2),
        **argumentos,
    }

    with pytest.raises(ErroPersistenciaClinica):
        RepositorioClinico().criar_medicao_prenatal(**parametros)


