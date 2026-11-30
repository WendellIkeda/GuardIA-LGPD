"""
Etapa 3: remediação dos dados pessoais, por censura (máscara total) ou substituição sintética.

- Censura: texto vira '*' com o mesmo tamanho, número vira 0 e data fica só com o ano
  (1.º de janeiro). Dado sensível recebe a mesma máscara em todas as linhas, inclusive
  nas vazias. Coluna de chave (PK, FK ou UNIQUE) recebe dado sintético, porque a mesma
  máscara repetida em todas as linhas quebraria a chave.
- Sintético: os valores falsos vêm da classe Substituidor (substituidor.py).
"""
import datetime # Importa o módulo datetime, que trabalha com datas e horas
from decimal import Decimal # Importa o Decimal, o tipo de número usado para valores com casas decimais exatas

from guardia.constantes import CARACTERE_DA_MASCARA # Importa o caractere usado na censura
from guardia.deteccao import TIPOS_SENSIVEIS # Importa o conjunto dos tipos de dado sensível
from guardia.deteccao import escanear_texto # Importa a função que acha dados pessoais dentro de um texto
from guardia.enumeracoes import ModoDeAnonimizacao # Importa o enum com os modos de anonimização
from guardia.enumeracoes import TipoDeDadoPessoal # Importa o enum com os tipos de dado pessoal
from guardia.utilitarios import verificar_se_esta_vazio # Importa a função que diz se um valor está vazio


# Dado sensível censurado: o mesmo valor em TODAS as linhas, inclusive nas vazias,
# para a cópia não revelar nem o valor nem quem tem/não tem o dado (ex.: quem é filiado).
MASCARA_DE_DADO_SENSIVEL = CARACTERE_DA_MASCARA * 8 # Oito asteriscos seguidos


def anonimizar_registro(registro, tipos, modo, substituidor, forcar_sintetico=(), achados=None):
    """
    Anonimiza as colunas com dado pessoal de um registro (uma linha da tabela, com cada coluna e o seu valor),
    por censura ou por dado sintético, conforme o modo. tipos diz o tipo detectado em cada coluna;
    forcar_sintetico tem as colunas de chave, que recebem dado sintético até na censura; achados tem o
    DadoPessoalDaColuna de cada coluna, usado no sorteio dos dados sensíveis. As colunas de nome são tratadas primeiro,
    para o e-mail sintético ser feito a partir do nome sintético da mesma pessoa.

    Retorna:
        dict: uma cópia do registro com os dados pessoais anonimizados (o registro original não muda).
    """
    registro_anonimizado = dict(registro) # Faz uma cópia da linha, para não alterar a original
    colunas_em_ordem = sorted(tipos, key=lambda coluna: tipos[coluna] != TipoDeDadoPessoal.NOME) # Coloca as colunas de nome primeiro e as outras depois
    nome_sintetico = None # Ainda não há nome sintético para montar o e-mail

    for coluna in colunas_em_ordem: # Passa por cada coluna com dado pessoal, na ordem acima
        tipo, valor = tipos[coluna], registro.get(coluna) # Pega o tipo da coluna e o valor dela nesta linha

        if tipo in TIPOS_SENSIVEIS:                       # Todas as linhas, inclusive as vazias
            if modo == ModoDeAnonimizacao.MASCARAR: # Se o modo é censura
                registro_anonimizado[coluna] = MASCARA_DE_DADO_SENSIVEL # Troca o valor pela máscara de dado sensível

            else: # Se o modo é dado sintético
                registro_anonimizado[coluna] = substituidor.sortear_dado_sensivel(achados[coluna]) # Sorteia um valor falso para o dado sensível

            continue # Pula para a próxima coluna

        if modo == ModoDeAnonimizacao.MASCARAR and coluna not in forcar_sintetico: # Se o modo é censura e a coluna não é chave
            registro_anonimizado[coluna] = mascarar_valor(valor) # Censura o valor

        else: # Se o modo é sintético, ou se a coluna é chave
            registro_anonimizado[coluna] = substituidor.substituir(tipo, valor, nome=nome_sintetico) # Troca o valor por um valor falso e coerente

            if tipo == TipoDeDadoPessoal.NOME and nome_sintetico is None and not verificar_se_esta_vazio(valor): # Confere se esta é a primeira coluna de nome preenchida
                nome_sintetico = registro_anonimizado[coluna] # Guarda o nome falso para montar o e-mail da mesma pessoa

    return registro_anonimizado # Devolve a linha anonimizada


def mascarar_valor(valor):
    """
    Mascara o valor por inteiro (censura): o texto vira asteriscos no mesmo tamanho, o número vira 0
    e a data vira 1.º de janeiro do mesmo ano.

    Retorna:
        str | int | float | Decimal | date | datetime: o valor censurado, do mesmo tipo do valor recebido
        (um valor de outro tipo vira texto com asteriscos, e um valor vazio volta como veio).
    """
    if verificar_se_esta_vazio(valor): # Confere se o valor está vazio
        return valor # Valor vazio continua vazio

    if isinstance(valor, datetime.datetime): # Confere se o valor é uma data com hora
        return valor.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0) # Mantém só o ano: vira 1.º de janeiro, à meia-noite

    if isinstance(valor, datetime.date): # Confere se o valor é uma data sem hora
        return valor.replace(month=1, day=1) # Mantém só o ano: vira 1.º de janeiro

    if isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool): # Confere se o valor é um número (verdadeiro e falso não contam)
        return type(valor)(0) # Troca o número por zero, do mesmo tipo do original

    return CARACTERE_DA_MASCARA * len(str(valor).strip()) # Troca o texto por asteriscos, no mesmo tamanho


def anonimizar_texto(texto, modo, substituidor, nomes_conhecidos=frozenset()):
    """
    Anonimiza só os trechos com dado pessoal dentro de um texto livre, por censura ou por dado sintético,
    e mantém o resto do texto como está.

    Retorna:
        tuple[str, int]: o texto anonimizado e a quantidade de trechos trocados
        (um texto vazio volta como veio, com 0 trechos).
    """
    if verificar_se_esta_vazio(texto): # Confere se o texto está vazio
        return texto, 0 # Devolve o texto como veio, com 0 trechos trocados

    trechos = escanear_texto(texto, nomes_conhecidos) # Acha os dados pessoais dentro do texto

    if not trechos: # Confere se nenhum dado pessoal foi achado
        return texto, 0 # Devolve o texto como veio, com 0 trechos trocados

    partes, posicao = [], 0 # Começa uma lista vazia de pedaços e a posição no começo do texto

    for trecho in trechos: # Passa por cada dado pessoal achado, na ordem do texto
        partes.append(texto[posicao:trecho.inicio]) # Guarda o pedaço do texto que vem antes do dado pessoal

        if modo == ModoDeAnonimizacao.MASCARAR: # Se o modo é censura
            partes.append(CARACTERE_DA_MASCARA * len(trecho.valor)) # Troca o dado por asteriscos, no mesmo tamanho

        else: # Se o modo é dado sintético
            partes.append(str(substituidor.substituir(trecho.tipo, trecho.valor))) # Troca o dado por um valor falso e coerente

        posicao = trecho.fim # Avança a posição para logo depois do dado pessoal

    partes.append(texto[posicao:]) # Guarda o pedaço do texto que vem depois do último dado pessoal

    return ''.join(partes), len(trechos) # Junta os pedaços num texto só e devolve junto com a quantidade de trechos trocados
