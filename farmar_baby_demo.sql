-- ============================================================================
-- Farmar Baby - Script MySQL para Demonstração (MySQL Workbench)
-- Banco simplificado para demonstração (sem login, usuário ou senha).
-- ============================================================================

CREATE DATABASE IF NOT EXISTS farmar_baby_demo
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_unicode_ci;

USE farmar_baby_demo;

-- ----------------------------------------------------------------------------
-- 1. Locais de Atendimento
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS locais_atendimento (
    id_local INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(150) NOT NULL,
    tipo ENUM('UBS', 'Maternidade', 'Clínica', 'Hospital') NOT NULL DEFAULT 'UBS',
    endereco VARCHAR(255) NOT NULL,
    telefone VARCHAR(30) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------------------------
-- 2. Profissionais de Saúde
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS profissionais (
    id_profissional INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(150) NOT NULL,
    especialidade VARCHAR(100) NOT NULL,
    registro_profissional VARCHAR(40) NOT NULL,
    id_local INT NULL,
    CONSTRAINT fk_profissional_local
        FOREIGN KEY (id_local) REFERENCES locais_atendimento(id_local)
        ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------------------------
-- 3. Gestantes (Pacientes)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS gestantes (
    id_gestante INT AUTO_INCREMENT PRIMARY KEY,
    nome VARCHAR(150) NOT NULL,
    idade INT NOT NULL,
    telefone VARCHAR(30) NOT NULL,
    semanas_gestacao INT NOT NULL,
    risco ENUM('Baixo', 'Médio', 'Alto') NOT NULL DEFAULT 'Baixo',
    pressao_arterial VARCHAR(30) NOT NULL DEFAULT '110/70 mmHg',
    peso_kg DECIMAL(5,2) NOT NULL DEFAULT 65.00,
    id_profissional_responsavel INT NULL,
    observacoes TEXT NULL,
    CONSTRAINT fk_gestante_profissional
        FOREIGN KEY (id_profissional_responsavel) REFERENCES profissionais(id_profissional)
        ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------------------------
-- 4. Consultas e Agenda
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS consultas (
    id_consulta INT AUTO_INCREMENT PRIMARY KEY,
    id_gestante INT NOT NULL,
    id_profissional INT NULL,
    id_local INT NULL,
    data_consulta DATE NOT NULL,
    horario TIME NOT NULL,
    tipo_consulta VARCHAR(120) NOT NULL,
    status ENUM('Agendada', 'Confirmada', 'Concluída', 'Cancelada') NOT NULL DEFAULT 'Agendada',
    CONSTRAINT fk_consulta_gestante
        FOREIGN KEY (id_gestante) REFERENCES gestantes(id_gestante)
        ON DELETE CASCADE,
    CONSTRAINT fk_consulta_profissional
        FOREIGN KEY (id_profissional) REFERENCES profissionais(id_profissional)
        ON DELETE SET NULL,
    CONSTRAINT fk_consulta_local
        FOREIGN KEY (id_local) REFERENCES locais_atendimento(id_local)
        ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------------------------
-- 5. Alertas Clínicos
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alertas (
    id_alerta INT AUTO_INCREMENT PRIMARY KEY,
    id_gestante INT NOT NULL,
    titulo VARCHAR(150) NOT NULL,
    descricao TEXT NOT NULL,
    prioridade ENUM('Baixa', 'Média', 'Alta') NOT NULL DEFAULT 'Média',
    criado_em DATE NOT NULL,
    resolvido TINYINT(1) NOT NULL DEFAULT 0,
    CONSTRAINT fk_alerta_gestante
        FOREIGN KEY (id_gestante) REFERENCES gestantes(id_gestante)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ----------------------------------------------------------------------------
-- 6. Diário Gestacional (Registros de Acompanhamento)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS diario_gestacional (
    id_registro INT AUTO_INCREMENT PRIMARY KEY,
    id_gestante INT NOT NULL,
    data_registro DATE NOT NULL,
    humor VARCHAR(60) NOT NULL,
    sintomas VARCHAR(255) NULL,
    peso_kg DECIMAL(5,2) NULL,
    pressao_arterial VARCHAR(30) NULL,
    anotacoes TEXT NULL,
    CONSTRAINT fk_diario_gestante
        FOREIGN KEY (id_gestante) REFERENCES gestantes(id_gestante)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ============================================================================
-- DADOS DE DEMONSTRAÇÃO
-- ============================================================================

INSERT INTO locais_atendimento (nome, tipo, endereco, telefone) VALUES
('UBS Central Materno-Infantil', 'UBS', 'Av. Brasil, 450 - Centro', '(11) 3321-1001'),
('Hospital Maternidade Vida', 'Maternidade', 'Rua das Flores, 120 - Jardim', '(11) 3321-2002'),
('Clínica Cuidar Gestante', 'Clínica', 'Av. Paulista, 980 - Bela Vista', '(11) 3321-3003'),
('UBS Vila Esperança', 'UBS', 'Rua da Paz, 88 - Vila Esperança', '(11) 3321-4004');

INSERT INTO profissionais (nome, especialidade, registro_profissional, id_local) VALUES
('Dra. Mariana Costa', 'Obstetrícia', 'CRM-SP 145820', 2),
('Dr. Rafael Almeida', 'Ginecologia e Obstetrícia', 'CRM-SP 198432', 3),
('Enf. Camila Rocha', 'Enfermagem Obstétrica', 'COREN-SP 441290', 1);

INSERT INTO gestantes (nome, idade, telefone, semanas_gestacao, risco, pressao_arterial, peso_kg, id_profissional_responsavel, observacoes) VALUES
('Ana Paula Silva', 27, '(11) 98765-1101', 24, 'Baixo', '110/70 mmHg', 64.50, 1, 'Pré-natal em dia, sem intercorrências.'),
('Beatriz Santos', 31, '(11) 98765-1102', 32, 'Médio', '130/85 mmHg', 72.30, 1, 'Monitoramento semanal de pressão arterial.'),
('Camila Oliveira', 24, '(11) 98765-1103', 16, 'Baixo', '115/75 mmHg', 59.80, 3, 'Suplementação de ácido fólico e ferro.'),
('Daniela Souza', 35, '(11) 98765-1104', 36, 'Alto', '140/90 mmHg', 78.40, 2, 'Acompanhamento intensivo por hipertensão gestacional.'),
('Eduarda Pereira', 29, '(11) 98765-1105', 20, 'Baixo', '110/70 mmHg', 63.00, 3, 'Ultrassonografia morfológica agendada.');

INSERT INTO consultas (id_gestante, id_profissional, id_local, data_consulta, horario, tipo_consulta, status) VALUES
(1, 1, 2, CURDATE(), '09:00:00', 'Pré-natal de Rotina', 'Confirmada'),
(2, 1, 2, CURDATE(), '10:30:00', 'Avaliação de Pressão Arterial', 'Agendada'),
(3, 3, 1, DATE_ADD(CURDATE(), INTERVAL 2 DAY), '14:00:00', 'Consulta de Enfermagem Obstétrica', 'Agendada'),
(4, 2, 3, DATE_ADD(CURDATE(), INTERVAL 1 DAY), '08:30:00', 'Retorno Alto Risco', 'Confirmada'),
(5, 3, 1, DATE_ADD(CURDATE(), INTERVAL 5 DAY), '15:30:00', 'Ultrassonografia Morfológica', 'Agendada');

INSERT INTO alertas (id_gestante, titulo, descricao, prioridade, criado_em, resolvido) VALUES
(4, 'Pressão arterial elevada', 'Medição de 140/90 mmHg registrada no acompanhamento.', 'Alta', CURDATE(), 0),
(2, 'Monitoramento de pressão', 'Pressão limítrofe (130/85 mmHg) — acompanhar evolução.', 'Média', CURDATE(), 0),
(5, 'Exame morfológico próximo', 'Confirmar preparo e horário da ultrassonografia.', 'Baixa', DATE_SUB(CURDATE(), INTERVAL 1 DAY), 0);

INSERT INTO diario_gestacional (id_gestante, data_registro, humor, sintomas, peso_kg, pressao_arterial, anotacoes) VALUES
(1, CURDATE(), 'Disposta', 'Nenhum sintoma relevante', 64.50, '110/70 mmHg', 'Caminhada leve pela manhã.'),
(2, CURDATE(), 'Cansada', 'Leve inchaço nos pés', 72.30, '130/85 mmHg', 'Repouso com pernas elevadas à noite.'),
(4, CURDATE(), 'Preocupada', 'Dor de cabeça leve', 78.40, '140/90 mmHg', 'Orientada a manter medição diária.');
