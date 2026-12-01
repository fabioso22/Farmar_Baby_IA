# Farmar Baby IA

Aplicação desktop para apoio à organização e visualização de informações relacionadas ao acompanhamento da gestação. A interface é desenvolvida com CustomTkinter e a persistência da aplicação é centralizada no MySQL, compatível com a configuração hospedada no Aiven.

## Visão geral

O sistema oferece dois perfis:

- **Gestante:** cria uma conta, entra no sistema e acessa o painel de acompanhamento.
- **Profissional:** cria uma conta mediante código de autorização e acessa um painel com pacientes, consultas e alertas autorizados.

## Estrutura principal

| Arquivo/pasta | Responsabilidade |
| --- | --- |
| `main.py` | Inicializa a janela e direciona a navegação entre telas. |
| `login.py`, `cadastro.py` | Telas de autenticação e cadastro, com persistência de usuários por `banco.py`. |
| `dashboard.py`, `dashboard_profissional.py` | Painéis que consultam e gravam informações pelo repositório MySQL. |
| `ui_components.py` | Componentes visuais reutilizáveis. |
| `config_database.py` | Carregamento de configuração e criação centralizada de conexões MySQL. |
| `banco.py` | Cadastro, autenticação e hashing seguro de senhas. |
| `base_model.py` | Gerenciamento de conexões, cursores e transações MySQL. |
| `repositorio_clinico.py` | Consultas e operações clínicas, com validação e isolamento por usuário/origem. |
| `demo_lotes.py` | Gerenciamento transacional de lotes de demonstração e manifesto. |
| `migrations/` | Migrations MySQL aditivas para isolamento de dados demo e persistência clínica. |
| `tests/` | Testes automatizados de persistência, validações e interface. |

## Instalação e execução

1. Instale o Python e abra um terminal na pasta raiz do projeto.
2. (Opcional, recomendado) Crie e ative um ambiente virtual:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Instale as dependências:

   ```powershell
   pip install -r requirements.txt
   ```

4. Inicie a aplicação:

   ```powershell
   python main.py
   ```

## Conexão com MySQL / Aiven

Configure `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` e `DB_NAME` no ambiente ou copie `.env.example` para `.env` na raiz e informe as credenciais. As variáveis já presentes no ambiente têm precedência. Mantenha credenciais reais fora do código e do Git.

Exemplo no PowerShell:

```powershell
$env:DB_HOST = "endereco-do-servidor"
$env:DB_PORT = "3306"
$env:DB_USER = "usuario-da-aplicacao"
$env:DB_PASSWORD = "senha"
$env:DB_NAME = "farmar_baby"
python main.py
```

A conexão é criada em `config_database.py`. Cadastro e autenticação passam por `banco.py`; as operações clínicas e dos painéis passam por `repositorio_clinico.py`, que usa `base_model.py`. O projeto utiliza MySQL como único banco de dados da aplicação.

## Cadastro profissional

Para criar uma conta com o perfil **Profissional**, informe o código de autorização na tela de cadastro. O valor padrão é `FARMAR-PRO-2026`; pode ser substituído pela variável de ambiente `FARMAR_PROFISSIONAL_CODE`:

```powershell
$env:FARMAR_PROFISSIONAL_CODE = "seu-codigo-de-autorizacao"
python main.py
```

Em implantações reais, configure esse código por ambiente e mantenha-o em segredo.

## Banco de dados e senhas

A tabela `usuarios` é criada/verificada por `banco.py`. O cadastro e o login usam consultas parametrizadas. As senhas são armazenadas com **PBKDF2-HMAC-SHA256**, salt aleatório de 16 bytes e 100.000 iterações; a senha em texto puro não é armazenada.

Usuários existentes podem ser classificados como `legado`; novos cadastros da aplicação são marcados como `real`. Usuários `demo` são associados a um UUID de lote. Consultas operacionais excluem a origem demo.

### Isolamento de dados de demonstração

A migration que configura o isolamento pode ser aplicada com:

```powershell
python -m migrations.demo_isolation up
```

Ela cria estruturas de controle de lotes e adiciona metadados de origem aos usuários. Não gera lotes ou usuários. O rollback é recusado quando há dados reais ou de demonstração que dependam dessas estruturas.

`demo_lotes.py` valida a propriedade das chaves do manifesto e, antes de uma limpeza, compara o manifesto com os registros pertencentes ao lote. A limpeza aceita somente lotes `active` ou `failed`, ocorre em uma transação e mantém o manifesto como histórico. Revise cuidadosamente o lote antes de solicitar qualquer limpeza.

### Persistência clínica

`migrations/persistencia_clinica.py` define as tabelas MySQL aditivas `medicoes_prenatais`, `exames_laboratoriais` e `acompanhamentos_fetais`. A migration depende das tabelas `usuarios`, `dados_gestacao`, `demo_lotes` e `demo_lote_registros`. Antes de usar essas operações em um ambiente Aiven, confirme e aplique as migrations necessárias nesse banco. O script oferece verificações de estrutura e rollback cauteloso.

Os painéis utilizam o repositório MySQL para os fluxos atualmente implementados. A configuração concreta do esquema no Aiven precisa corresponder às migrations e tabelas existentes no ambiente; a documentação e os testes locais não comprovam que migrations tenham sido aplicadas em uma instância remota.

## Testes automatizados

Com as dependências instaladas, execute a suíte a partir da raiz:

```powershell
pytest
```

Os testes de inicialização das telas gráficas podem exigir um ambiente com suporte a display.

## Aviso sobre dados de demonstração

Informações clínicas, pacientes, consultas, sinais vitais, alertas e monitoramento podem estar em modo de demonstração. Não trate conteúdo demonstrativo como medição real nem como orientação médica personalizada. Em caso de dúvida clínica, procure a equipe de pré-natal; em uma urgência, procure atendimento imediatamente.
