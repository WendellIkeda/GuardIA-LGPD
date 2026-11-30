"""
Exceções do GuardIA: os erros que o próprio GuardIA lança.

Todas herdam de ErroDoGuardia, então quem usa o GuardIA pode tratar qualquer
uma delas com um único "except ErroDoGuardia" e mostrar a mensagem ao usuário.
"""
from guardia.constantes import VARIAVEL_DE_AMBIENTE_DA_SENHA # Importa o nome da variável de ambiente que guarda a senha
from guardia.enumeracoes import ModoDeAnonimizacao # Importa o enum com os modos válidos


class ErroDoGuardia(Exception):
    """
    Exceção-mãe de todos os erros do GuardIA.

    A mensagem de cada erro já vem pronta para mostrar ao usuário:
        except ErroDoGuardia as erro:
            print(erro)
    """


class BancoNaoSuportado(ErroDoGuardia):
    """A URL de conexão é de um banco que o GuardIA ainda não suporta (só PostgreSQL)."""

    def __init__(self, tipo_do_banco):
        """Guarda o tipo do banco da URL e monta a mensagem do erro."""
        self.tipo_do_banco = tipo_do_banco # Guarda o tipo do banco dentro do erro
        super().__init__(f'Por enquanto o GuardIA só trabalha com PostgreSQL (a URL é de "{tipo_do_banco}").') # Monta a mensagem do erro com o __init__ da exceção-mãe


class UrlInvalida(ErroDoGuardia):
    """A URL de conexão não está no formato postgresql://usuario@host:porta/banco."""

    def __init__(self, motivo):
        """Guarda o motivo e monta a mensagem do erro."""
        self.motivo = motivo # Guarda o motivo dentro do erro
        super().__init__(f'URL de conexão inválida: {motivo}. Formato esperado: postgresql://usuario@host:porta/banco') # Monta a mensagem do erro com o __init__ da exceção-mãe


class DadosDeConexaoInvalidos(ErroDoGuardia):
    """Faltou informar o banco ou o usuário, ou a porta não é um número."""

    def __init__(self, motivo):
        """Guarda o motivo e monta a mensagem do erro."""
        self.motivo = motivo # Guarda o motivo dentro do erro
        super().__init__(f'Dados de conexão inválidos: {motivo}') # Monta a mensagem do erro com o __init__ da exceção-mãe


class SenhaNaoInformada(ErroDoGuardia):
    """
    A senha do banco não foi definida na variável de ambiente PGPASSWORD.

    Usada pelas ferramentas da IA (pasta ferramentas/): a senha nunca deve ser
    enviada para a IA, então ela precisa vir dessa variável.
    """

    def __init__(self):
        """Monta a mensagem do erro, que não precisa de nenhum valor."""
        super().__init__(f'Defina a variável de ambiente {VARIAVEL_DE_AMBIENTE_DA_SENHA} com a senha do banco antes de usar a ferramenta. A senha não deve ser enviada para a IA.') # Monta a mensagem do erro com o __init__ da exceção-mãe


class NomeDeBancoInvalido(ErroDoGuardia):
    """O nome do banco de cópia não segue o padrão aceito pelo GuardIA."""

    def __init__(self, nome_do_banco):
        """Guarda o nome do banco e monta a mensagem do erro."""
        self.nome_do_banco = nome_do_banco # Guarda o nome do banco dentro do erro
        super().__init__(f'Nome de banco inválido: "{nome_do_banco}". Use letras minúsculas, números e "_" (começando por letra ou "_", até 63 caracteres).') # Monta a mensagem do erro com o __init__ da exceção-mãe


class DestinoIgualAOrigem(ErroDoGuardia):
    """O banco de cópia teria o mesmo nome do banco original (ele seria apagado)."""

    def __init__(self, nome_do_banco):
        """Guarda o nome do banco e monta a mensagem do erro."""
        self.nome_do_banco = nome_do_banco # Guarda o nome do banco dentro do erro
        super().__init__(f'O banco de cópia não pode ter o mesmo nome do banco de origem ("{nome_do_banco}").') # Monta a mensagem do erro com o __init__ da exceção-mãe


class BancoJaExiste(ErroDoGuardia):
    """O banco de destino já existe e não foi autorizado sobrescrever."""

    def __init__(self, nome_do_banco):
        """Guarda o nome do banco e monta a mensagem do erro."""
        self.nome_do_banco = nome_do_banco # Guarda o nome do banco dentro do erro
        super().__init__(f'O banco "{nome_do_banco}" já existe.') # Monta a mensagem do erro com o __init__ da exceção-mãe


class ModoInvalido(ErroDoGuardia):
    """O modo da cópia não é 'mascarar' (censura) nem 'sintetico' (dados sintéticos)."""

    def __init__(self, modo):
        """Guarda o modo que foi informado e monta a mensagem do erro."""
        self.modo = modo # Guarda o modo informado dentro do erro
        super().__init__(f'Modo inválido: "{modo}". Use "{ModoDeAnonimizacao.MASCARAR}" ' # Monta a mensagem do erro com o __init__ da exceção-mãe
                         f'ou "{ModoDeAnonimizacao.SINTETICO}".') # Continuação da mensagem, com o segundo modo válido


class CopiaIncompleta(ErroDoGuardia):
    """
    A cópia de uma tabela ficou com uma quantidade de linhas diferente da origem.
    Quando isso acontece, o banco de cópia é apagado (nada fica pela metade).
    """

    def __init__(self, tabela, linhas_copiadas, linhas_no_destino):
        """Guarda a tabela e as duas contagens de linhas e monta a mensagem do erro."""
        self.tabela = tabela # Guarda o nome da tabela dentro do erro
        self.linhas_copiadas = linhas_copiadas # Guarda quantas linhas foram copiadas
        self.linhas_no_destino = linhas_no_destino # Guarda quantas linhas ficaram no banco de cópia
        super().__init__(f'A cópia da tabela "{tabela}" ficou incompleta: {linhas_copiadas} linhas copiadas, {linhas_no_destino} no banco de cópia. O banco de cópia foi apagado.') # Monta a mensagem do erro com o __init__ da exceção-mãe
