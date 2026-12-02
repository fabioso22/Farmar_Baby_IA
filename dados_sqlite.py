"""Persistência e carga local em SQLite (farmar_baby.db) para o painel profissional/administrador."""

from datetime import date, timedelta
import hashlib
import os
import random
import sqlite3

DB_PADRAO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "farmar_baby.db")


def _hash_senha(senha: str) -> str:
    salt = "farmar_baby_salt_2026"
    digest = hashlib.sha256(f"{salt}:{senha}".encode("utf-8")).hexdigest()
    return f"{salt}:{digest}"


def garantir_tabelas_sqlite(db_path: str = DB_PADRAO) -> None:
    """Cria as tabelas clínicas no SQLite caso ainda não existam."""
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS usuarios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                telefone TEXT NOT NULL,
                data_nasc TEXT NOT NULL,
                senha_hash TEXT NOT NULL,
                tipo TEXT NOT NULL DEFAULT 'gestante'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pacientes_clinicos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                gestante_id INTEGER NOT NULL UNIQUE,
                nome TEXT NOT NULL,
                idade INTEGER NOT NULL,
                semanas INTEGER NOT NULL,
                risco TEXT NOT NULL DEFAULT 'Baixo',
                pressao TEXT NOT NULL DEFAULT '110/70 mmHg',
                peso_kg REAL NOT NULL DEFAULT 65.0,
                ultima_consulta TEXT,
                proxima_consulta TEXT,
                observacoes TEXT DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS consultas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                gestante_id INTEGER NOT NULL,
                paciente_nome TEXT NOT NULL,
                data_consulta TEXT NOT NULL,
                horario TEXT NOT NULL,
                tipo_consulta TEXT NOT NULL,
                local_atendimento TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Agendada'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alertas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                gestante_id INTEGER NOT NULL,
                paciente_nome TEXT NOT NULL,
                titulo TEXT NOT NULL,
                descricao TEXT NOT NULL,
                prioridade TEXT NOT NULL DEFAULT 'Média',
                criado_em TEXT NOT NULL,
                resolvido INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS locais (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL UNIQUE,
                endereco TEXT NOT NULL,
                telefone TEXT NOT NULL,
                tipo TEXT NOT NULL DEFAULT 'UBS'
            )
            """
        )
        conn.commit()


def carregar_painel_profissional_sqlite(db_path: str = DB_PADRAO):
    """Carrega pacientes, consultas, alertas e locais do SQLite local."""
    if not os.path.exists(db_path):
        return [], [], [], []
    garantir_tabelas_sqlite(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        pacientes = [
            {
                "id": r["gestante_id"],
                "gestante_id": r["gestante_id"],
                "nome": r["nome"],
                "idade": r["idade"],
                "semanas": r["semanas"],
                "risco": r["risco"],
                "pressao": r["pressao"],
                "peso_kg": r["peso_kg"],
                "ultima_consulta": r["ultima_consulta"],
                "proxima_consulta": r["proxima_consulta"],
                "observacoes": r["observacoes"],
            }
            for r in conn.execute(
                "SELECT * FROM pacientes_clinicos ORDER BY semanas DESC, nome ASC"
            ).fetchall()
        ]
        consultas = [
            {
                "id": r["id"],
                "gestante_id": r["gestante_id"],
                "paciente_id": r["gestante_id"],
                "paciente": r["paciente_nome"],
                "data": r["data_consulta"],
                "horario": r["horario"],
                "tipo": r["tipo_consulta"],
                "local": r["local_atendimento"],
                "status": r["status"],
            }
            for r in conn.execute(
                "SELECT * FROM consultas ORDER BY data_consulta ASC, horario ASC"
            ).fetchall()
        ]
        alertas = [
            {
                "id": r["id"],
                "gestante_id": r["gestante_id"],
                "paciente_id": r["gestante_id"],
                "paciente": r["paciente_nome"],
                "titulo": r["titulo"],
                "descricao": r["descricao"],
                "prioridade": r["prioridade"],
                "criado_em": r["criado_em"],
                "resolvido": bool(r["resolvido"]),
            }
            for r in conn.execute(
                "SELECT * FROM alertas ORDER BY resolvido ASC, id DESC"
            ).fetchall()
        ]
        locais = [
            {
                "id": r["id"],
                "nome": r["nome"],
                "endereco": r["endereco"],
                "telefone": r["telefone"],
                "tipo": r["tipo"],
            }
            for r in conn.execute("SELECT * FROM locais ORDER BY nome ASC").fetchall()
        ]
    return pacientes, consultas, alertas, locais


def popular_banco_100(db_path: str = DB_PADRAO) -> int:
    """Insere 100 registros realistas no banco SQLite (usuários, pacientes, consultas, alertas e locais)."""
    garantir_tabelas_sqlite(db_path)
    rng = random.Random(2026)
    nomes_primeiros = [
        "Ana", "Beatriz", "Camila", "Daniela", "Eduarda", "Fernanda",
        "Gabriela", "Helena", "Isabela", "Juliana", "Larissa", "Mariana",
        "Natália", "Olívia", "Patrícia", "Rafaela", "Sofia", "Tatiana",
        "Vanessa", "Yasmin", "Amanda", "Bruna", "Carla", "Débora", "Érica",
    ]
    sobrenomes = [
        "Silva", "Santos", "Oliveira", "Souza", "Pereira", "Costa",
        "Rodrigues", "Almeida", "Nascimento", "Lima", "Araújo", "Fernandes",
        "Carvalho", "Gomes", "Martins", "Rocha", "Ribeiro", "Alves",
    ]
    riscos = ["Baixo", "Baixo", "Baixo", "Médio", "Médio", "Alto"]
    pressoes = ["110/70 mmHg", "115/75 mmHg", "120/80 mmHg", "130/85 mmHg", "140/90 mmHg"]
    tipos_consulta = [
        "Pré-natal de Rotina",
        "Ultrassonografia Morfológica",
        "Avaliação de Pressão Arterial",
        "Consulta de Enfermagem Obstétrica",
        "Retorno de Exames Laboratoriais",
    ]
    locais_base = [
        ("UBS Central Materno-Infantil", "Av. Brasil, 450 - Centro", "(11) 3321-1001", "UBS"),
        ("Hospital Maternidade Vida", "Rua das Flores, 120 - Jardim", "(11) 3321-2002", "Maternidade"),
        ("Clínica Cuidar Gestante", "Av. Paulista, 980 - Bela Vista", "(11) 3321-3003", "Clínica"),
        ("UBS Vila Esperança", "Rua da Paz, 88 - Vila Esperança", "(11) 3321-4004", "UBS"),
        ("Centro Obstétrico Santa Clara", "Rua das Acácias, 310 - Sul", "(11) 3321-5005", "Hospital"),
    ]
    titulos_alerta = [
        ("Pressão arterial elevada", "Medição acima de 135/85 mmHg registrada no diário.", "Alta"),
        ("Consulta de pré-natal atrasada", "Paciente sem registro de consulta há mais de 30 dias.", "Média"),
        ("Ganho de peso acima do esperado", "Variação ponderal semanal superior ao recomendado.", "Média"),
        ("Sintomas de edema relatados", "Relato de inchaço persistente em membros inferiores.", "Alta"),
        ("Exame de glicemia pendente", "Aguardando resultado do teste de tolerância à glicose.", "Baixa"),
    ]

    hoje = date.today()
    insercoes = 0
    senha_padrao = _hash_senha("123456")

    with sqlite3.connect(db_path) as conn:
        # 5 locais
        for nome, end, tel, tipo in locais_base:
            cur = conn.execute(
                "INSERT OR IGNORE INTO locais (nome, endereco, telefone, tipo) VALUES (?, ?, ?, ?)",
                (nome, end, tel, tipo),
            )
            insercoes += cur.rowcount

        # 50 gestantes (usuarios + pacientes_clinicos) -> 50 inserções de usuários
        gestantes_criadas = []
        for i in range(1, 51):
            nome = f"{rng.choice(nomes_primeiros)} {rng.choice(sobrenomes)}"
            email = f"gestante{i:03d}@farmarbaby.com"
            tel = f"119{rng.randint(80000000, 99999999)}"
            ano = rng.randint(1986, 2004)
            mes = rng.randint(1, 12)
            dia = rng.randint(1, 28)
            data_nasc = f"{dia:02d}/{mes:02d}/{ano}"

            cur = conn.execute(
                "INSERT OR IGNORE INTO usuarios (nome, email, telefone, data_nasc, senha_hash, tipo) "
                "VALUES (?, ?, ?, ?, ?, 'gestante')",
                (nome, email, tel, data_nasc, senha_padrao),
            )
            insercoes += cur.rowcount

            row = conn.execute(
                "SELECT id, nome FROM usuarios WHERE email = ?", (email,)
            ).fetchone()
            if row:
                gid, gnome = row[0], row[1]
                gestantes_criadas.append((gid, gnome))
                semanas = rng.randint(6, 39)
                idade = hoje.year - ano
                risco = rng.choice(riscos)
                pressao = rng.choice(pressoes)
                peso = round(rng.uniform(54.0, 88.0), 1)
                ult = (hoje - timedelta(days=rng.randint(5, 35))).isoformat()
                prox = (hoje + timedelta(days=rng.randint(1, 25))).isoformat()
                conn.execute(
                    "INSERT OR IGNORE INTO pacientes_clinicos "
                    "(gestante_id, nome, idade, semanas, risco, pressao, peso_kg, ultima_consulta, proxima_consulta, observacoes) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (gid, gnome, idade, semanas, risco, pressao, peso, ult, prox, "Acompanhamento pré-natal regular."),
                )

        # 30 consultas
        for i in range(30):
            gid, gnome = rng.choice(gestantes_criadas)
            data_c = (hoje + timedelta(days=rng.randint(0, 14))).isoformat()
            hora_c = f"{rng.randint(8, 17):02d}:{rng.choice(['00', '30'])}"
            tipo_c = rng.choice(tipos_consulta)
            local_c = rng.choice(locais_base)[0]
            status_c = rng.choice(["Agendada", "Confirmada", "Concluída"])
            cur = conn.execute(
                "INSERT INTO consultas (gestante_id, paciente_nome, data_consulta, horario, tipo_consulta, local_atendimento, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (gid, gnome, data_c, hora_c, tipo_c, local_c, status_c),
            )
            insercoes += cur.rowcount

        # 15 alertas
        for i in range(15):
            gid, gnome = rng.choice(gestantes_criadas)
            titulo, desc, prio = rng.choice(titulos_alerta)
            criado = (hoje - timedelta(days=rng.randint(0, 7))).isoformat()
            cur = conn.execute(
                "INSERT INTO alertas (gestante_id, paciente_nome, titulo, descricao, prioridade, criado_em, resolvido) "
                "VALUES (?, ?, ?, ?, ?, ?, 0)",
                (gid, gnome, titulo, desc, prio, criado),
            )
            insercoes += cur.rowcount

        conn.commit()
    return insercoes
