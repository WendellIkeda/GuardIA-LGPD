"""
Valores fixos usados em mais de um arquivo do GuardIA.

Os valores usados num arquivo só ficam no topo desse arquivo. A tabela com os tipos de
dado pessoal e as regras de detecção fica em deteccao.py (PADROES_DE_DETECCAO).
"""



# Driver do PostgreSQL usado pelo SQLAlchemy. O pg8000 é escrito só em Python, sem nenhuma DLL.
# Assim o Controle Inteligente de Aplicativos do Windows não tem o que bloquear.
DRIVER = 'postgresql+pg8000' # Banco PostgreSQL, acessado pelo driver pg8000

HOST_PADRAO = 'localhost' # Endereço padrão do servidor: o próprio computador

PORTA_PADRAO = 5432 # Porta padrão do PostgreSQL

# Variável de ambiente com a senha do banco (a mesma que o psql usa)
VARIAVEL_DE_AMBIENTE_DA_SENHA = 'PGPASSWORD' # Nome da variável de ambiente

# CREATE DATABASE e DROP DATABASE não podem rodar dentro de uma transação
NIVEL_DE_ISOLAMENTO_SEM_TRANSACAO = 'AUTOCOMMIT' # Cada comando é gravado na hora, sem transação

# Caractere que substitui cada letra ou número do valor censurado
CARACTERE_DA_MASCARA = '*' # O asterisco esconde o valor original

# Formatos em que uma data pode vir escrita como texto: dia/mês/ano, ano-mês-dia e dia-mês-ano
FORMATOS_DE_DATA = ('%d/%m/%Y', '%Y-%m-%d', '%d-%m-%Y') # Usados para reconhecer uma data e para gerar a data falsa no mesmo formato

# Arquivo em que o main.py salva o relatório e que a CLI usa quando não se informa outro
ARQUIVO_DO_RELATORIO = 'relatorio_lgpd_db_original.md' # Nome do arquivo do relatório, em Markdown (.md)

# Codificação do arquivo do relatório (UTF-8 abre certo no Windows e no Linux)
CODIFICACAO_DO_RELATORIO = 'utf-8' # Codificação que guarda os acentos corretamente



