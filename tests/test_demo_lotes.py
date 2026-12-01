import re
import uuid

import mysql.connector
import pytest

import demo_lotes


class CursorSimulado:
    def __init__(self, rows=(), rowcount=0, lastrowid=None):
        self._rows = list(rows)
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return self._rows

    def close(self):
        pass


class ConexaoSimulada:
    def __init__(
        self,
        lote_status="active",
        manifesto=(),
        registros=None,
        registro_pertence=True,
        lote_existe=True,
        falhar_delete=False,
        id_lote="id",
        tabelas_clinicas_ausentes=(),
        relacao_inconsistente=False,
    ):
        self.lote_status = lote_status
        self.manifesto = list(manifesto)
        self.registros = registros or {}
        self.registro_pertence = registro_pertence
        self.lote_existe = lote_existe
        self.falhar_delete = falhar_delete
        self.id_lote = id_lote
        self.tabelas_clinicas_ausentes = set(tabelas_clinicas_ausentes)
        self.relacao_inconsistente = relacao_inconsistente
        self.consultas = []
        self.commits = 0
        self.rollbacks = 0
        self.fechada = False

    def execute(self, query, parametros=()):
        normalizada = " ".join(query.split())
        self.consultas.append((normalizada, parametros))

        if normalizada == "START TRANSACTION":
            return CursorSimulado()
        if normalizada.startswith("SELECT id_lote_demo, status"):
            rows = (
                [
                    (
                        self.id_lote,
                        self.lote_status,
                        "test",
                        None,
                        None,
                        None,
                    )
                ]
                if self.lote_existe
                else []
            )
            return CursorSimulado(rows)
        if normalizada.startswith("SELECT table_name FROM information_schema.tables"):
            tabelas = {
                "medicoes_prenatais",
                "exames_laboratoriais",
                "acompanhamentos_fetais",
            } - self.tabelas_clinicas_ausentes
            return CursorSimulado([(tabela,) for tabela in sorted(tabelas)])
        if normalizada.startswith("SELECT tipo_registro, chave_primaria"):
            return CursorSimulado(self.manifesto)
        if normalizada.startswith("SELECT 1 FROM") and "NOT EXISTS" in normalizada:
            return CursorSimulado([(1,)] if self.relacao_inconsistente else [])
        if normalizada.startswith("SELECT 1 FROM"):
            return CursorSimulado([(1,)] if self.registro_pertence else [])
        if normalizada.startswith("SELECT t.") and " FROM " in normalizada:
            tabela = re.search(r"FROM ([a-z_]+) t", normalizada).group(1)
            linhas = self.registros.get(tabela, set())
            if len(demo_lotes._ENTIDADES[tabela].chave_primaria) == 1:
                linhas = {(chave,) for chave in linhas}
            return CursorSimulado(sorted(linhas))
        if normalizada.startswith("INSERT INTO demo_lotes"):
            return CursorSimulado(rowcount=1)
        if normalizada.startswith("INSERT INTO demo_lote_registros"):
            return CursorSimulado(rowcount=1)
        if normalizada.startswith("UPDATE demo_lotes"):
            return CursorSimulado(rowcount=1)
        if normalizada.startswith("DELETE FROM"):
            if self.falhar_delete:
                raise mysql.connector.IntegrityError("Falha simulada de FK")
            return CursorSimulado(rowcount=1)

        raise AssertionError(f"Consulta não simulada: {normalizada}")

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.fechada = True


def _conectar_com(monkeypatch, conexao):
    monkeypatch.setattr(
        demo_lotes.DatabaseConnection,
        "get_connection",
        lambda: conexao,
    )


def _uuid():
    return str(uuid.uuid4())


def test_criar_lote_demo_gera_uuid_e_insere_somente_metadados(monkeypatch):
    conexao = ConexaoSimulada()
    _conectar_com(monkeypatch, conexao)

    id_lote = demo_lotes.criar_lote_demo("v1", seed=42)

    assert str(uuid.UUID(id_lote)) == id_lote
    insercao = next(
        query
        for query in conexao.consultas
        if query[0].startswith("INSERT INTO demo_lotes")
    )
    assert insercao[1] == (id_lote, "v1", 42)
    assert conexao.commits == 1
    assert conexao.rollbacks == 0
    assert conexao.fechada


def test_obter_lote_demo_consulta_por_uuid_completo(monkeypatch):
    id_lote = _uuid()
    conexao = ConexaoSimulada(id_lote=id_lote)
    _conectar_com(monkeypatch, conexao)

    lote = demo_lotes.obter_lote_demo(id_lote)

    assert lote["id_lote_demo"] == id_lote
    assert lote["status"] == "active"
    consulta = next(
        query
        for query in conexao.consultas
        if query[0].startswith("SELECT id_lote_demo, status")
    )
    assert consulta[1] == (id_lote,)


def test_registra_chave_somente_apos_validar_propriedade(monkeypatch):
    id_lote = _uuid()
    conexao = ConexaoSimulada(lote_status="generating")
    _conectar_com(monkeypatch, conexao)

    demo_lotes.registrar_registro_demo(id_lote, "usuarios", 17)

    insercao = next(
        query
        for query in conexao.consultas
        if query[0].startswith("INSERT INTO demo_lote_registros")
    )
    assert insercao[1] == (id_lote, "usuarios", "17")
    assert conexao.commits == 1
    assert conexao.rollbacks == 0


@pytest.mark.parametrize(
    ("operacao", "estado_atual", "novo_estado"),
    [
        (demo_lotes.iniciar_lote_demo, "planned", "generating"),
        (demo_lotes.falhar_lote_demo, "generating", "failed"),
    ],
)
def test_transicoes_de_estado_validam_estado_atual(
    monkeypatch,
    operacao,
    estado_atual,
    novo_estado,
):
    conexao = ConexaoSimulada(lote_status=estado_atual)
    _conectar_com(monkeypatch, conexao)

    operacao(_uuid())

    consulta = next(
        query
        for query in conexao.consultas
        if query[0].startswith("UPDATE demo_lotes")
    )
    assert consulta[1][0] == novo_estado
    assert conexao.commits == 1
    assert conexao.rollbacks == 0


def test_concluir_lote_recusa_registros_fora_do_manifesto(monkeypatch):
    conexao = ConexaoSimulada(
        lote_status="generating",
        registros={"usuarios": {17}},
    )
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(demo_lotes.ManifestoDemoInconsistente):
        demo_lotes.concluir_lote_demo(_uuid())

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert not any(
        "SET status = 'active'" in query
        for query, _ in conexao.consultas
    )


def test_limpeza_recusa_uuid_inexistente_e_faz_rollback(monkeypatch):
    conexao = ConexaoSimulada(lote_existe=False)
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(demo_lotes.LoteDemoNaoEncontrado):
        demo_lotes.limpar_lote_demo(_uuid())

    assert conexao.commits == 0
    assert conexao.rollbacks == 1
    assert not any(query.startswith("DELETE FROM") for query, _ in conexao.consultas)


def test_limpeza_recusa_lote_vazio_e_faz_rollback(monkeypatch):
    conexao = ConexaoSimulada(manifesto=())
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(demo_lotes.LoteDemoVazio):
        demo_lotes.limpar_lote_demo(_uuid())

    assert conexao.commits == 0
    assert conexao.rollbacks == 1
    assert not any(query.startswith("DELETE FROM") for query, _ in conexao.consultas)


def test_limpeza_recusa_estado_nao_permitido(monkeypatch):
    conexao = ConexaoSimulada(lote_status="generating")
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(demo_lotes.EstadoLoteDemoInvalido):
        demo_lotes.limpar_lote_demo(_uuid())

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert not any(query.startswith("DELETE FROM") for query, _ in conexao.consultas)


def test_registro_de_chave_que_nao_pertence_ao_lote_e_revertido(monkeypatch):
    conexao = ConexaoSimulada(
        lote_status="generating",
        registro_pertence=False,
    )
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(demo_lotes.RegistroDemoNaoPertenceAoLote):
        demo_lotes.registrar_registro_demo(_uuid(), "usuarios", 9)

    assert not any(
        query.startswith("INSERT INTO demo_lote_registros")
        for query, _ in conexao.consultas
    )
    assert conexao.commits == 0
    assert conexao.rollbacks == 1


def test_entidade_compartilhada_nao_pode_ser_rastreada(monkeypatch):
    conexoes = []

    def conectar():
        conexoes.append(True)
        raise AssertionError("Não deveria abrir conexão.")

    monkeypatch.setattr(
        demo_lotes.DatabaseConnection,
        "get_connection",
        conectar,
    )

    with pytest.raises(demo_lotes.EntidadeDemoNaoPermitida):
        demo_lotes.registrar_registro_demo(_uuid(), "locais", 3)

    assert not conexoes
    assert "locais" not in demo_lotes.ENTIDADES_DEMO_PERMITIDAS
    assert "vacinas" not in demo_lotes.ENTIDADES_DEMO_PERMITIDAS
    assert "ia_resposta_faq" not in demo_lotes.ENTIDADES_DEMO_PERMITIDAS


def test_manifesto_nao_pode_limpar_entidade_fora_da_whitelist(monkeypatch):
    conexao = ConexaoSimulada(manifesto=[("locais", "3")])
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(demo_lotes.EntidadeDemoNaoPermitida):
        demo_lotes.limpar_lote_demo(_uuid())

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert not any(query.startswith("DELETE FROM") for query, _ in conexao.consultas)


def test_manifesto_com_registro_sem_propriedade_do_lote_faz_rollback(monkeypatch):
    id_lote = _uuid()
    conexao = ConexaoSimulada(
        manifesto=[("usuarios", "9")],
        registros={"usuarios": set()},
    )
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(demo_lotes.ManifestoDemoInconsistente):
        demo_lotes.limpar_lote_demo(id_lote)

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert not any(query.startswith("DELETE FROM") for query, _ in conexao.consultas)


def test_falha_de_fk_reverte_toda_a_limpeza(monkeypatch):
    conexao = ConexaoSimulada(
        manifesto=[("usuarios", "17")],
        registros={"usuarios": {17}},
        falhar_delete=True,
    )
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(mysql.connector.IntegrityError, match="FK"):
        demo_lotes.limpar_lote_demo(_uuid())

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert not any(
        query.startswith("UPDATE demo_lotes SET status = 'cleaned'")
        for query, _ in conexao.consultas
    )


def test_limpeza_apaga_somente_chaves_demo_manifestadas_preservando_legado(
    monkeypatch,
):
    id_lote = _uuid()
    conexao = ConexaoSimulada(
        manifesto=[("usuarios", "17")],
        registros={"usuarios": {17}},
    )
    _conectar_com(monkeypatch, conexao)

    resultado = demo_lotes.limpar_lote_demo(id_lote)

    exclusoes = [
        (query, parametros)
        for query, parametros in conexao.consultas
        if query.startswith("DELETE FROM")
    ]
    assert exclusoes == [
        ("DELETE FROM usuarios WHERE id_usuario = ?", (17,))
    ]
    consulta_propriedade = next(
        query
        for query, _ in conexao.consultas
        if query.startswith("SELECT t.id_usuario")
    )
    assert "t.origem_registro = 'demo'" in consulta_propriedade
    assert "t.lote_demo_id = ?" in consulta_propriedade
    assert resultado["usuarios"] == 1
    assert resultado["dados_gestacao"] == 0
    assert conexao.commits == 1
    assert conexao.rollbacks == 0


def test_chave_nao_rastreada_bloqueia_limpeza_de_registros_demo(monkeypatch):
    conexao = ConexaoSimulada(
        manifesto=(),
        registros={"usuarios": {17}},
    )
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(demo_lotes.ManifestoDemoInconsistente):
        demo_lotes.limpar_lote_demo(_uuid())

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert not any(query.startswith("DELETE FROM") for query, _ in conexao.consultas)


def test_chave_composta_do_manifesto_tem_formato_canonico():
    entidade = demo_lotes._ENTIDADES["dados_gestacao_has_vacinas"]
    chave = {
        "dados_gestacao_id_dados_gestacao": 12,
        "dados_gestacao_usuarios_id_usuario": 4,
        "vacinas_id_vacina": 7,
    }

    serializada, valores = demo_lotes._serializar_chave(entidade, chave)

    assert demo_lotes._desserializar_chave(entidade, serializada) == valores


def test_limpeza_recusa_medicao_ligada_a_gestacao_de_outro_lote(monkeypatch):
    conexao = ConexaoSimulada(
        manifesto=[("medicoes_prenatais", "51")],
        registros={"medicoes_prenatais": {51}},
        relacao_inconsistente=True,
    )
    _conectar_com(monkeypatch, conexao)

    with pytest.raises(demo_lotes.ManifestoDemoInconsistente, match="ou lote"):
        demo_lotes.limpar_lote_demo(_uuid())

    assert conexao.rollbacks == 1
    assert conexao.commits == 0
    assert not any(
        query.startswith("DELETE FROM") for query, _ in conexao.consultas
    )


def test_limpeza_na_ordem_inversa_das_fks_clinicas(monkeypatch):
    manifesto = [
        ("usuarios", "17"),
        ("dados_gestacao", "7"),
        ("medicoes_prenatais", "31"),
        ("exames_laboratoriais", "41"),
        ("acompanhamentos_fetais", "51"),
    ]
    registros = {
        "usuarios": {17},
        "dados_gestacao": {7},
        "medicoes_prenatais": {31},
        "exames_laboratoriais": {41},
        "acompanhamentos_fetais": {51},
    }
    conexao = ConexaoSimulada(
        manifesto=manifesto,
        registros=registros,
        id_lote=_uuid(),
    )
    _conectar_com(monkeypatch, conexao)

    demo_lotes.limpar_lote_demo(conexao.id_lote)

    exclusoes = [
        query.split(" WHERE ", 1)[0].removeprefix("DELETE FROM ")
        for query, _ in conexao.consultas
        if query.startswith("DELETE FROM")
    ]
    assert exclusoes.index("acompanhamentos_fetais") < exclusoes.index(
        "dados_gestacao"
    )
    assert exclusoes.index("medicoes_prenatais") < exclusoes.index(
        "dados_gestacao"
    )
    assert exclusoes.index("exames_laboratoriais") < exclusoes.index(
        "dados_gestacao"
    )
    assert exclusoes.index("dados_gestacao") < exclusoes.index("usuarios")
    assert conexao.commits == 1
    assert conexao.rollbacks == 0


def test_lotes_legados_podem_ser_limpos_antes_da_migration_clinica(
    monkeypatch,
):
    conexao = ConexaoSimulada(
        manifesto=[("usuarios", "17")],
        registros={"usuarios": {17}},
        id_lote=_uuid(),
        tabelas_clinicas_ausentes={
            "medicoes_prenatais",
            "exames_laboratoriais",
            "acompanhamentos_fetais",
        },
    )
    _conectar_com(monkeypatch, conexao)

    demo_lotes.limpar_lote_demo(conexao.id_lote)

    assert not any(
        "FROM medicoes_prenatais" in query
        or "FROM exames_laboratoriais" in query
        or "FROM acompanhamentos_fetais" in query
        for query, _ in conexao.consultas
    )
    assert conexao.commits == 1
