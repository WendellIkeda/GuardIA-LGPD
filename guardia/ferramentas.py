"""
Funções de alto nível para agentes de IA (são as ferramentas descritas em tools.json).

A senha do banco NUNCA passa pela IA: estas funções leem a senha da variável de
ambiente PGPASSWORD, que o próprio usuário configura antes de iniciar o agente.
Por segurança, nenhuma delas sobrescreve um banco que já exista.
"""
import os # Importa o módulo os, que dá acesso às variáveis de ambiente do sistema

from guardia.banco.conexao import criar_engine_de_origem # Importa a função que abre o banco original só para leitura
from guardia.banco.conexao import montar_url # Importa a função que monta a URL de conexão com o banco
from guardia.banco.conexao import ocultar_senha_da_url # Importa a função que esconde a senha da URL
from guardia.banco.conexao import sugerir_nome_do_destino # Importa a função que sugere o nome do banco de cópia
from guardia.banco.conexao import verificar_se_banco_existe # Importa a função que diz se um banco já existe
from guardia.banco.copia import analisar_banco # Importa a função que detecta os dados pessoais do banco
from guardia.banco.copia import gerar_copia # Importa a função que cria a cópia anonimizada do banco
from guardia.constantes import PORTA_PADRAO # Importa a porta padrão do PostgreSQL
from guardia.constantes import VARIAVEL_DE_AMBIENTE_DA_SENHA # Importa o nome da variável de ambiente que guarda a senha
from guardia.excecoes import SenhaNaoInformada # Importa o erro lançado quando a senha não foi definida
from guardia.relatorio import gerar_relatorio # Importa a função que monta o relatório em Markdown


def analisar_banco_dados(host, banco, usuario, porta=PORTA_PADRAO):
    """
    Analisa o banco em modo somente leitura, com a senha da variável de ambiente PGPASSWORD,
    e gera o relatório de riscos.

    Retorna:
        str: o relatório de riscos em Markdown.
    """
    url = _montar_url_com_senha_do_ambiente(host, banco, usuario, porta) # Monta a URL de conexão, com a senha da variável de ambiente
    analise_do_banco = analisar_banco(criar_engine_de_origem(url), ocultar_senha_da_url(url)) # Abre o banco só para leitura e detecta os dados pessoais

    return gerar_relatorio(analise_do_banco) # Monta e devolve o relatório


def gerar_copia_anonimizada(host, banco, usuario, modo, porta=PORTA_PADRAO, destino=None):
    """
    Gera a cópia anonimizada do banco, como um banco novo no mesmo servidor, com os dados censurados
    (modo 'mascarar') ou sintéticos (modo 'sintetico'). Sem destino, usa o nome sugerido para o modo.
    Nunca apaga um banco que já existe.

    Retorna:
        str: o relatório em Markdown da análise e da cópia, ou um aviso se o banco de destino já existir.
    """
    url = _montar_url_com_senha_do_ambiente(host, banco, usuario, porta) # Monta a URL de conexão, com a senha da variável de ambiente
    destino = destino or sugerir_nome_do_destino(url, modo) # Usa o nome informado para a cópia ou, se não houver, o nome sugerido para o modo

    if verificar_se_banco_existe(url, destino): # Confere se já existe um banco com esse nome
        return f'O banco "{destino}" já existe. Escolha outro nome em "destino".' # Devolve um aviso, sem apagar o banco que já existe

    engine = criar_engine_de_origem(url) # Abre o banco original só para leitura
    analise_do_banco = analisar_banco(engine, ocultar_senha_da_url(url)) # Detecta os dados pessoais do banco
    resultado = gerar_copia(engine, url, analise_do_banco, modo, destino, ao_progredir=lambda mensagem: None) # Cria a cópia anonimizada, sem mostrar o progresso

    return gerar_relatorio(analise_do_banco, resultado) # Monta e devolve o relatório da análise e da cópia


def _montar_url_com_senha_do_ambiente(host, banco, usuario, porta):
    """
    Monta a URL de conexão com a senha lida da variável de ambiente PGPASSWORD (usada pelas ferramentas da IA).
    Lança SenhaNaoInformada se a variável não estiver definida.

    Retorna:
        URL: a URL de conexão do SQLAlchemy, já com a senha.
    """
    senha = os.environ.get(VARIAVEL_DE_AMBIENTE_DA_SENHA) # Lê a senha da variável de ambiente; se ela não existir, fica None

    if senha is None: # Confere se a variável de ambiente não foi definida
        raise SenhaNaoInformada() # Lança o erro avisando que falta definir a senha

    return montar_url(host, banco, usuario, porta, senha=senha) # Monta e devolve a URL de conexão com a senha
