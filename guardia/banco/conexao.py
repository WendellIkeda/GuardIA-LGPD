"""
Conexão com o banco de dados (PostgreSQL).

- A senha nunca é passada por argumento de linha de comando: vem da variável de
  ambiente PGPASSWORD ou é digitada sem aparecer na tela (getpass), quando o
  console permite (veja _pedir_senha).
- O banco de ORIGEM é aberto em modo somente leitura (default_transaction_read_only):
  o GuardIA não consegue alterar o banco original, nem por engano.
- A cópia é criada como um banco NOVO no mesmo servidor.
"""
import getpass # Importa o módulo getpass, que lê a senha sem mostrá-la na tela
import os # Importa o módulo os, que dá acesso às variáveis de ambiente do sistema
import re # Importa o módulo re, de expressões regulares (busca de padrões em texto)
import sys # Importa o módulo sys, que dá acesso à entrada do programa

from sqlalchemy import create_engine, text # Importa a função que conecta no banco e a que prepara um comando SQL
from sqlalchemy.engine import URL, make_url # Importa a classe que representa uma URL de conexão e a função que lê uma URL escrita como texto
from sqlalchemy.exc import ArgumentError # Importa o erro que o SQLAlchemy lança quando não consegue ler a URL

from guardia.constantes import DRIVER, HOST_PADRAO, PORTA_PADRAO # Importa o driver do PostgreSQL e o endereço e a porta padrão do servidor
from guardia.constantes import NIVEL_DE_ISOLAMENTO_SEM_TRANSACAO # Importa o nível de isolamento sem transação
from guardia.constantes import VARIAVEL_DE_AMBIENTE_DA_SENHA # Importa o nome da variável de ambiente que guarda a senha
from guardia.enumeracoes import ModoDeAnonimizacao # Importa o enum com os modos de anonimização
from guardia.excecoes import BancoJaExiste # Importa o erro lançado quando o banco de cópia já existe
from guardia.excecoes import BancoNaoSuportado # Importa o erro lançado quando o banco não é PostgreSQL
from guardia.excecoes import DadosDeConexaoInvalidos # Importa o erro lançado quando os dados de conexão são inválidos
from guardia.excecoes import DestinoIgualAOrigem # Importa o erro lançado quando a cópia teria o nome do banco original
from guardia.excecoes import ModoInvalido # Importa o erro lançado quando o modo é inválido
from guardia.excecoes import NomeDeBancoInvalido # Importa o erro lançado quando o nome do banco é inválido
from guardia.excecoes import UrlInvalida # Importa o erro lançado quando a URL está mal escrita


# Final do nome do banco de cópia em cada modo: assim a cópia censurada e a sintética podem existir juntas
SUFIXO_DE_CADA_MODO = { # Cria o dicionário: cada modo e o final que ele acrescenta ao nome do banco
    ModoDeAnonimizacao.MASCARAR: '_censurado', # Cópia com os dados censurados por '*'
    ModoDeAnonimizacao.SINTETICO: '_sintetico', # Cópia com os dados sintéticos
}

_NOME_DE_BANCO_VALIDO = re.compile(r'^[a-z_][a-z0-9_]{0,62}$') # Padrão de nome válido: começa com letra minúscula ou "_" e tem até 63 letras, números ou "_"

# Opções que o driver envia ao PostgreSQL ao abrir cada conexão com o banco original:
# avisam que toda transação da conexão é só de leitura, então o GuardIA não consegue alterar a origem
_OPCOES_DA_CONEXAO_SO_DE_LEITURA = {'startup_params': {'options': '-c default_transaction_read_only=on'}} # Liga o modo só de leitura já na abertura da conexão


def ler_dados_de_conexao():
    """
    Lê no terminal os dados de acesso ao banco: a URL completa ou o host, a porta, o banco e o usuário.
    A senha vem da variável de ambiente PGPASSWORD ou é pedida ao usuário.

    Retorna:
        URL: a URL de conexão do SQLAlchemy, já com a senha.
    """
    print('Informe o acesso ao banco de dados (Enter aceita o valor entre colchetes).') # Explica como responder às perguntas
    url_digitada = input('URL completa (opcional, ex.: postgresql://usuario@localhost:5432/banco): ').strip() # Pergunta a URL completa e tira os espaços das pontas

    if url_digitada: # Confere se o usuário digitou uma URL
        return completar_senha_da_url(converter_texto_em_url(url_digitada)) # Lê a URL, acrescenta a senha e devolve

    host = input(f'Host [{HOST_PADRAO}]: ').strip() or HOST_PADRAO # Pergunta o endereço do servidor; com Enter, usa o padrão
    porta = input(f'Porta [{PORTA_PADRAO}]: ').strip() or PORTA_PADRAO # Pergunta a porta; com Enter, usa a padrão
    banco = input('Banco: ').strip() # Pergunta o nome do banco
    usuario = input('Usuário: ').strip() # Pergunta o usuário do banco

    return completar_senha_da_url(montar_url(host, banco, usuario, porta)) # Monta a URL, acrescenta a senha e devolve


def converter_texto_em_url(texto):
    """
    Converte o texto de uma URL do PostgreSQL, com ou sem senha, na URL do SQLAlchemy, com o driver do GuardIA.
    Lança UrlInvalida se o texto não puder ser lido ou não tiver o nome do banco, e BancoNaoSuportado
    se a URL não for de um PostgreSQL.

    Retorna:
        URL: a URL de conexão pronta para usar.
    """
    try:
        url = make_url(texto) # Lê o texto e transforma numa URL do SQLAlchemy

    except (ArgumentError, ValueError): # Se o texto não pôde ser lido como URL
        raise UrlInvalida(f'não foi possível ler "{texto}"') from None # Lança o erro de URL inválida, sem mostrar o erro técnico

    # Qualquer forma de escrever PostgreSQL na URL passa a usar o driver do GuardIA
    if url.drivername in ('postgresql', 'postgres', 'postgresql+psycopg', 'postgresql+psycopg2'): # Confere se a URL é de PostgreSQL, escrita de um desses jeitos
        url = url.set(drivername=DRIVER) # Troca o driver pelo do GuardIA

    if not url.drivername.startswith('postgresql'): # Confere se a URL não é de PostgreSQL
        raise BancoNaoSuportado(url.drivername) # Lança o erro de banco não suportado

    if not url.database: # Confere se a URL não tem o nome do banco
        raise UrlInvalida('falta o nome do banco') # Lança o erro de URL inválida

    return url # Devolve a URL pronta para usar


def montar_url(host, banco, usuario, porta=PORTA_PADRAO, senha=None):
    """
    Monta a URL de conexão do PostgreSQL a partir dos dados de acesso.
    Lança DadosDeConexaoInvalidos se faltar o banco ou o usuário, ou se a porta não for um número.

    Retorna:
        URL: a URL de conexão do SQLAlchemy.
    """
    if not banco or not usuario: # Confere se faltou o nome do banco ou o usuário
        raise DadosDeConexaoInvalidos('o banco e o usuário são obrigatórios.') # Lança o erro de dados de conexão inválidos

    try:
        porta = int(porta) # Transforma a porta em número inteiro

    except (TypeError, ValueError): # Se a porta não era um número
        raise DadosDeConexaoInvalidos(f'a porta precisa ser um número (foi informado "{porta}").') from None # Lança o erro de dados de conexão inválidos, sem mostrar o erro técnico

    return URL.create(DRIVER, username=usuario, password=senha, host=host, port=porta, database=banco) # Monta e devolve a URL de conexão


def completar_senha_da_url(url):
    """
    Completa a URL com a senha quando ela não tem: usa a variável de ambiente PGPASSWORD ou, se ela não
    estiver definida, pede a senha ao usuário.

    Retorna:
        URL: a URL com a senha (a mesma URL, se ela já tinha senha).
    """
    if url.password: # Confere se a URL já tem senha
        return url # Devolve a URL como está

    senha = os.environ.get(VARIAVEL_DE_AMBIENTE_DA_SENHA) # Lê a senha da variável de ambiente; se ela não existir, fica None

    if senha is None: # Confere se a variável de ambiente não foi definida
        senha = _pedir_senha(f'Senha de {url.username}@{url.host}: ') # Pede a senha ao usuário

    return url.set(password=senha) # Devolve uma cópia da URL com a senha


def _pedir_senha(pergunta):
    """
    Pede a senha ao usuário sem mostrá-la na tela (getpass).

    O getpass só funciona num terminal de verdade (PowerShell, cmd, terminal do
    IntelliJ). No console de execução/debug do IntelliJ ele não mostra a pergunta
    nem lê o que é digitado, e o programa fica parado esperando. Nesse caso a senha
    é lida normalmente, com um aviso de que ela vai aparecer na tela.

    Retorna:
        str: a senha digitada.
    """
    if sys.stdin.isatty(): # Confere se o programa está num terminal de verdade
        return getpass.getpass(pergunta) # Pede a senha sem mostrar o que é digitado e a devolve

    print('Atenção: este console não consegue esconder a senha; ela vai aparecer na tela.') # Avisa que a senha vai aparecer
    print(f'Para escondê-la, rode no terminal ou defina a variável de ambiente {VARIAVEL_DE_AMBIENTE_DA_SENHA}.') # Diz como evitar que a senha apareça

    return input(pergunta) # Pede a senha do jeito normal e a devolve


def ocultar_senha_da_url(url):
    """
    Oculta a senha da URL, para ela poder aparecer na tela e no relatório.

    Retorna:
        str: a URL como texto, com a senha trocada por ***.
    """
    return url.render_as_string(hide_password=True) # Devolve a URL como texto, com a senha trocada por ***


def criar_engine_de_origem(url):
    """
    Cria a engine (a conexão do SQLAlchemy) com o banco original, em modo somente leitura.

    Retorna:
        Engine: a engine do banco original.
    """
    return create_engine(url, connect_args=_OPCOES_DA_CONEXAO_SO_DE_LEITURA, pool_pre_ping=True) # Cria e devolve a engine do banco original, só de leitura e testando cada conexão antes de usá-la, para não usar uma que caiu


def sugerir_nome_do_destino(url_de_origem, modo):
    """
    Sugere o nome do banco de cópia: o nome do banco de origem com o final do modo (_censurado ou _sintetico).
    Lança ModoInvalido se o modo não for um dos modos válidos.

    Retorna:
        str: o nome sugerido para o banco de cópia.
    """
    sufixo = SUFIXO_DE_CADA_MODO.get(modo) # Pega o final do nome do modo; aceita o enum ou o texto do modo

    if sufixo is None: # Confere se o modo não é um dos modos válidos
        raise ModoInvalido(modo) # Lança o erro de modo inválido

    return f'{url_de_origem.database}{sufixo}' # Devolve o nome do banco de origem com o final do modo


def verificar_se_banco_existe(url_de_origem, nome_do_banco):
    """
    Verifica se já existe um banco com esse nome no servidor da URL de origem.

    Retorna:
        bool: True se o banco já existir, ou False se não existir.
    """
    engine_administrativa = create_engine(url_de_origem, isolation_level=NIVEL_DE_ISOLAMENTO_SEM_TRANSACAO) # Prepara a conexão com o servidor, sem transação

    try:
        with engine_administrativa.connect() as conexao: # Abre a conexão com o servidor; ela é fechada sozinha no fim do bloco
            return conexao.execute(text('SELECT 1 FROM pg_database WHERE datname = :nome'),  {'nome': nome_do_banco}).scalar() is not None # Verifica se o banco de dados já existe

    finally:
        engine_administrativa.dispose() # Fecha todas as conexões com o servidor


def criar_banco_de_copia(url_de_origem, nome_do_destino, sobrescrever=False):
    """
    Cria o banco de cópia, vazio, no mesmo servidor e com a mesma codificação de texto do banco original.
    Só apaga um banco que já existe quando sobrescrever é True, e nunca aceita o nome do banco original.

    Retorna:
        URL: a URL do banco de cópia.
    """
    _validar_nome_do_banco(nome_do_destino) # Confere se o nome do banco de cópia é válido

    if nome_do_destino == url_de_origem.database: # Confere se o nome da cópia é igual ao do banco original
        raise DestinoIgualAOrigem(nome_do_destino) # Lança o erro, para o banco original nunca ser apagado

    engine_administrativa = create_engine(url_de_origem, isolation_level=NIVEL_DE_ISOLAMENTO_SEM_TRANSACAO) # Prepara a conexão com o servidor, sem transação

    try:
        with engine_administrativa.connect() as conexao: # Abre a conexão com o servidor; ela é fechada sozinha no fim do bloco
            colocar_entre_aspas = conexao.dialect.identifier_preparer.quote # Pega a função que coloca o nome entre aspas, quando o PostgreSQL precisa
            ja_existe = conexao.execute(text('SELECT 1 FROM pg_database WHERE datname = :nome'),  {'nome': nome_do_destino}).scalar() # Verifica se o banco de dados já existe

            if ja_existe: # Se o banco já existe
                if not sobrescrever: # E não foi autorizado apagá-lo
                    raise BancoJaExiste(nome_do_destino) # Lança o erro de banco que já existe

                conexao.execute(text(f'DROP DATABASE {colocar_entre_aspas(nome_do_destino)} WITH (FORCE)')) # Apaga o banco antigo, mesmo com conexões abertas nele

            codificacao = conexao.execute(text( # Pergunta ao servidor a codificação de texto do banco original
                'SELECT pg_encoding_to_char(encoding) FROM pg_database WHERE datname = current_database()' # Comando SQL que lê a codificação do banco atual
            )).scalar() # Pega a resposta

            conexao.execute(text( # Cria o banco de cópia
                f"CREATE DATABASE {colocar_entre_aspas(nome_do_destino)} TEMPLATE template0 ENCODING '{codificacao}'" # Comando SQL que cria o banco vazio, com a mesma codificação da origem
            ))

    finally:
        engine_administrativa.dispose() # Fecha todas as conexões com o servidor

    return url_de_origem.set(database=nome_do_destino) # Devolve a URL do banco de cópia


def apagar_banco(url_de_origem, nome_do_banco):
    """Apaga um banco criado pelo GuardIA, se ele existir (usado quando a cópia falha no meio)."""
    _validar_nome_do_banco(nome_do_banco) # Confere se o nome do banco é válido antes de usá-lo no comando

    engine_administrativa = create_engine(url_de_origem, isolation_level=NIVEL_DE_ISOLAMENTO_SEM_TRANSACAO) # Prepara a conexão com o servidor, sem transação

    try:
        with engine_administrativa.connect() as conexao: # Abre a conexão com o servidor; ela é fechada sozinha no fim do bloco
            colocar_entre_aspas = conexao.dialect.identifier_preparer.quote # Pega a função que coloca o nome entre aspas, quando o PostgreSQL precisa
            conexao.execute(text(f'DROP DATABASE IF EXISTS {colocar_entre_aspas(nome_do_banco)} WITH (FORCE)')) # Apaga o banco, se ele existir, mesmo com conexões abertas nele

    finally:
        engine_administrativa.dispose() # Fecha todas as conexões com o servidor


def _validar_nome_do_banco(nome_do_banco):
    """
    Valida o nome do banco: lança NomeDeBancoInvalido se ele não tiver só letras minúsculas, números e "_",
    começando por letra ou "_" e com até 63 caracteres.
    """
    if not _NOME_DE_BANCO_VALIDO.match(nome_do_banco): # Confere se o nome não segue o padrão
        raise NomeDeBancoInvalido(nome_do_banco) # Lança o erro avisando que o nome é inválido
