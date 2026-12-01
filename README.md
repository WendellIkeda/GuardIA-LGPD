# GuardIA-LGPD 🛡️

Skill modular e biblioteca Python para análise, auditoria (precisão/revocação), classificação e anonimização de dados pessoais de acordo com a LGPD (Lei Geral de Proteção de Dados).

Funciona direto em um **banco de dados PostgreSQL**: o GuardIA lê o banco em modo somente leitura, detecta os dados pessoais e gera uma **cópia do banco** com esses dados **censurados** ou **substituídos por dados sintéticos**.

Projetada para ser **100% compatível com qualquer IA ou agente de desenvolvimento** (ChatGPT/Custom GPTs, Claude Code, LangChain, AutoGen, CrewAI, Ollama, Aider, Cursor, etc.).

---

## 📁 Estrutura do Repositório

Dentro de `guardia/`, cada etapa fica em **um arquivo só**, com as funções na ordem do fluxo:
a função principal em cima e as funções de apoio dela logo abaixo. A docstring do começo de cada
arquivo explica a etapa, a de cada função diz o que ela faz e o que retorna, e o
`guardia/__init__.py` tem o mapa de todos os arquivos.

```
GuardIA-LGPD/
├── main.py                  modo interativo
├── cli.py                   linha de comando (CLI)
├── SKILL.md                 instruções da Skill para agentes de IA
├── tools.json               ferramentas (function calling) que a IA pode chamar
├── requirements.txt         dependências (faker, SQLAlchemy, pg8000)
│
├── guardia/                 código do GuardIA, na ordem das etapas do artigo
│   ├── deteccao.py          1. encontra os dados pessoais: regra D = F ∨ (W ∧ C)
│   ├── classificacao.py     2. classifica o risco e calcula o score (equação 8)
│   ├── anonimizacao.py      3. censura ou troca por dados sintéticos
│   ├── substituidor.py         a classe que gera os dados sintéticos (dicionário bijetor)
│   ├── avaliacao.py         4. precisão e revocação da detecção
│   ├── relatorio.py         5. relatórios em Markdown, sem valores reais
│   ├── banco/               tudo que conversa com o PostgreSQL
│   │   ├── conexao.py       acesso, senha oculta, origem somente leitura, criação da cópia
│   │   └── copia.py         análise do banco e cópia anonimizada com a mesma estrutura
│   ├── ferramentas.py       funções descritas no tools.json
│   ├── constantes.py        valores fixos usados em mais de um arquivo
│   ├── utilitarios.py       funções de apoio usadas por mais de um arquivo
│   ├── enumeracoes.py       as listas fechadas de opções (enums)
│   ├── excecoes.py          os erros do GuardIA (todos herdam de ErroDoGuardia)
│   └── modelos.py           as classes que só guardam dados (dataclasses)
│
├── testes/                  testes unitários (unittest)
├── banco-de-dados/          banco de testes com dados fictícios (mestre.sql cria tudo)
└── docker/                  docker-compose.yml com o PostgreSQL de testes
```

---

## ⚙️ Instalação

Requer **Python 3.11 ou mais novo** (os enums usam `StrEnum`).

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

**Windows com o Controle Inteligente de Aplicativos ligado:** ele bloqueia as DLLs sem assinatura
digital, e o SQLAlchemy vem com algumas. Se aparecer o erro "Uma política de Controle de Aplicativo
bloqueou este arquivo", reinstale o SQLAlchemy em Python puro, sem nenhuma DLL (no PowerShell):
```powershell
$env:DISABLE_SQLALCHEMY_CEXT = "1"
pip install --force-reinstall --no-deps --no-binary sqlalchemy "SQLAlchemy==2.1.9"
```
O driver do PostgreSQL (pg8000) e o Faker já são escritos só em Python.

Banco de testes (dados fictícios), na pasta `docker/`:
```bash
docker compose up -d            # banco "guardia", usuário "guardia", senha "guardia"
```

---

## 🗄️ Banco de Dados

O GuardIA **nunca altera o banco original**: a conexão de origem é somente leitura. A cópia é criada como um banco **novo no mesmo servidor** (padrão: `<banco>_censurado` no modo censura e `<banco>_sintetico` no modo sintético, para as duas cópias poderem existir juntas), com as mesmas tabelas, sequences, PK, FK, UNIQUE, CHECK e índices, e os dados pessoais trocados. O usuário do banco precisa da permissão `CREATEDB`.

```bash
# só o relatório de riscos
python cli.py --host localhost --banco guardia --usuario guardia -m apenas_relatorio

# cópia com dados sintéticos coerentes (CPF válido, e-mail feito do nome, DDD/CEP da mesma cidade)
python cli.py --host localhost --banco guardia --usuario guardia -m sintetico

# cópia censurada (valores viram ****; datas ficam só com o ano)
python cli.py --url postgresql://guardia@localhost:5432/guardia -m mascarar --destino guardia_censurado
```

* **O que é detectado:** nome, CPF, RG, e-mail, data de nascimento, telefone e CEP, e os dados sensíveis tipo sanguíneo, filiação sindical e religião. Em coluna de nome genérico (uma letra solta, `campo1`, `dados`, `info`, `valor`), que não diz o que ela guarda, o tipo é deduzido do conteúdo quando pelo menos 70% dos valores têm o formato dele.
* **Senha:** nunca vai na linha de comando. Ela é pedida sem aparecer na tela, ou lida da variável de ambiente `PGPASSWORD`.
* **Banco de destino já existe:** o GuardIA para. Use `--destino` com outro nome ou `--sobrescrever` (pede confirmação).
* **`--semente N`:** gera sempre os mesmos dados sintéticos (resultados reprodutíveis).
* O relatório (`-r`, padrão `relatorio_lgpd_db_original.md`) traz tabelas, colunas, tipos, score de risco e avisos de possíveis dados sensíveis, **sem nenhum valor real**.

Modo interativo: `python main.py` (pergunta os dados de acesso ao banco e o que fazer).

---

## 🚀 Como Usar em Qualquer IA

### 1. Agentes baseados em Terminal / CLI (Claude Code, Aider, OpenHands, Terminal)
Execute diretamente pelo terminal usando a CLI, com os comandos da seção **Banco de Dados** acima.

### 2. Agentes de IA em Python (LangChain, CrewAI, AutoGen, LlamaIndex)
Importe as funções do GuardIA diretamente em seus workflows de agentes
(a senha vem da variável de ambiente `PGPASSWORD`):
```python
from guardia.ferramentas import analisar_banco_dados
from guardia.ferramentas import gerar_copia_anonimizada

relatorio = analisar_banco_dados('localhost', 'guardia', 'guardia')
relatorio_da_copia = gerar_copia_anonimizada('localhost', 'guardia', 'guardia', modo='sintetico')
```

### 3. ChatGPT Custom GPTs / Assistants API / Ollama
Importe as rotinas contidas em `tools.json` na aba **Actions** ou **Tools** da sua IA para que ela possa chamar o código automaticamente. As tools nunca recebem a senha do banco: configure `PGPASSWORD` antes de iniciar o agente.

---

## 🧪 Rodando os Testes Unitários

Para garantir que tudo está funcionando perfeitamente:
```bash
python -m unittest discover testes
```
