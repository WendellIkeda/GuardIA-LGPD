"""
Funções de apoio usadas por mais de um arquivo do GuardIA.
"""
import unicodedata # Importa o módulo unicodedata, que sabe separar as letras dos seus acentos


def verificar_se_esta_vazio(valor):
    """
    Verifica se o valor está vazio, ou seja, se ele é None (sem valor nenhum) ou NaN (número inválido).

    Retorna:
        bool: True se o valor estiver vazio, ou False se não estiver.
    """
    if valor is None:               # Confere se o valor é None (sem valor nenhum)
        return True                 # Devolve verdadeiro: o valor está vazio

    try:                            # Tenta fazer a comparação abaixo; alguns tipos não deixam comparar
        return bool(valor != valor) # NaN é diferente de si

    except (TypeError, ValueError): # Se o tipo do valor não permitiu a comparação
        return False                # Devolve falso: o valor não está vazio


def normalizar_texto(texto):
    """
    Converte o valor em texto, passa as letras para minúsculas e remove os acentos.

    Retorna:
        str: o texto em letras minúsculas e sem acentos.
    """
    texto = unicodedata.normalize('NFKD', str(texto))                                                # Separa cada letra acentuada em duas partes: a letra e o acento
    return ''.join(caractere for caractere in texto if not unicodedata.combining(caractere)).lower() # Junta de novo só as letras, sem os acentos, e passa tudo para minúsculas
