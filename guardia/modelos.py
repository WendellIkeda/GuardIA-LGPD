"""
Modelos de dados do GuardIA: classes que só guardam informação (dataclasses).
Quem cria e preenche esses objetos são as etapas do GuardIA.
"""
from dataclasses import dataclass, field # Importa o @dataclass, que cria sozinho o __init__ da classe a partir dos campos, e o field, que configura um campo

from sqlalchemy import MetaData # Importa o MetaData, a classe do SQLAlchemy que guarda a estrutura de um banco

from guardia.enumeracoes import ClassificacaoDoDadoPessoal # Importa o enum com as classificações de dado pessoal
from guardia.enumeracoes import FaixaDeRisco # Importa o enum com as faixas de risco (baixo, médio e alto)
from guardia.enumeracoes import ForcaDoPadrao # Importa o enum com as forças do padrão (forte ou fraco)
from guardia.enumeracoes import ModoDeAnonimizacao # Importa o enum com os modos de anonimização
from guardia.enumeracoes import NivelDeRisco # Importa o enum com os níveis de risco
from guardia.enumeracoes import TipoDeDadoPessoal # Importa o enum com os tipos de dado pessoal


@dataclass
class PadraoDeDeteccao:
    """
    Como reconhecer um tipo de dado pessoal: uma linha do Quadro 2 do artigo. Guarda o formato que o valor
    precisa ter, se esse formato basta sozinho (padrão forte) ou se também precisa do contexto (padrão fraco),
    o peso do tipo no score de risco e os termos que indicam o tipo no nome da coluna.
    A tabela PADROES_DE_DETECCAO (deteccao.py) tem um destes para cada tipo de dado pessoal.
    """
    expressao_regular:  str | None    # Formato que o valor precisa ter; None quando o tipo não tem formato próprio
    forca:              ForcaDoPadrao # Forte (F): o valor sozinho já basta; fraco (W): o valor também precisa do contexto
    peso:               int           # Peso do tipo no score de risco: quanto maior, mais grave é deixar esse dado exposto
    termos_de_contexto: tuple         # Começos de palavra que, no nome da coluna, indicam esse tipo de dado (o contexto C)
    sensivel:           bool = False  # Se é dado pessoal sensível (Art. 5.º, II), que tem uma proteção maior na LGPD

    def __post_init__(self):
        """
        Converte os termos de contexto em uma tupla quando eles foram escritos como um texto só.
        O Python chama este método logo depois do __init__ criado pelo @dataclass.
        """
        # Um termo sozinho pode ser escrito como texto: aqui ele vira uma tupla com esse termo.
        # Sem isso, o Python percorreria o texto letra por letra, e cada letra viraria um termo.
        if isinstance(self.termos_de_contexto, str): # Confere se os termos foram escritos como um texto só
            self.termos_de_contexto = (self.termos_de_contexto,) # Troca o texto por uma tupla com ele dentro (a vírgula é o que faz a tupla)


@dataclass
class DadoPessoalDaColuna:
    """
    Dado pessoal que o GuardIA detectou em uma coluna do banco: qual é o tipo do dado e como ele foi detectado.
    É criado pela função classificar_coluna (deteccao.py), que aplica a regra D = F ∨ (W ∧ C), e é usado
    para calcular o score de risco, montar o relatório e anonimizar a coluna na cópia.
    """
    tipo:                   TipoDeDadoPessoal # Tipo de dado pessoal detectado na coluna
    forca:                  ForcaDoPadrao     # Como foi detectado: forte (F, só pelo valor) ou fraco (W, pelo formato junto com o contexto)
    peso:                   int               # Peso do tipo no score de risco (Quadro 2 do artigo): quanto maior, mais grave
    taxa:                   float             # Parte da amostra, de 0 a 1, cujos valores combinam com o tipo detectado
    tem_contexto:           bool              # Se o nome da coluna indica esse tipo de dado (o C da regra)
    sensivel:               bool = False      # Se é dado pessoal sensível (Art. 5.º, II): é tratado em todas as linhas, até nas vazias
    contexto_pelo_conteudo: bool = False      # Se o contexto veio do conteúdo, porque o nome da coluna é genérico e não diz o que ela guarda
    valores_observados:     tuple = ()        # Só para dado sensível: os valores diferentes da amostra, usados no sorteio do dado sintético
    taxa_de_preenchimento:  float = 1.0       # Só para dado sensível: parte das linhas, de 0 a 1, que tem valor, usada no sorteio do dado sintético


@dataclass
class DadoPessoalNoTexto:
    """
    Dado pessoal que o GuardIA encontrou escrito no meio de um texto livre, com a posição dele no texto.
    É criado pela função escanear_texto (deteccao.py) e é usado para trocar só esse pedaço do texto na cópia.
    """
    inicio: int               # Posição do primeiro caractere do trecho no texto (a contagem começa em 0)
    fim:    int               # Posição logo depois do último caractere do trecho
    tipo:   TipoDeDadoPessoal # Tipo de dado pessoal encontrado no trecho
    valor:  str               # O pedaço do texto que contém o dado pessoal


@dataclass
class RegraDeClassificacao:
    """
    Como a LGPD classifica um tipo de dado pessoal: se ele é direto, indireto ou sensível, o nível de risco
    de deixá-lo exposto e a medida sugerida para reduzir esse risco (mitigação).
    A tabela REGRAS_DE_CLASSIFICACAO (classificacao.py) tem uma destas para cada tipo, e o relatório
    mostra o risco e a classificação de cada coluna com dado pessoal.
    """
    classificacao: ClassificacaoDoDadoPessoal # Se o dado é pessoal direto, indireto ou sensível, segundo a LGPD
    risco:         NivelDeRisco               # Quão grave é expor esse dado, do crítico ao baixo
    mitigacao:     str                        # Medida sugerida para reduzir o risco desse dado


@dataclass
class AnaliseDaTabela:
    """
    Resultado da análise de uma tabela do banco: as colunas com dado pessoal, os dados achados nos textos
    livres, os avisos de possíveis dados sensíveis, o score de risco e se a tabela é prioritária.
    É criada pela função analisar_banco (banco/copia.py) e é usada no relatório e na cópia anonimizada.
    """
    nome:                         str                 # Nome da tabela no banco
    total_de_linhas:              int                 # Quantidade de linhas da tabela
    total_de_colunas:             int                 # Quantidade de colunas da tabela (o N da equação 8)
    colunas:                      dict                # Colunas em que foi detectado dado pessoal, cada uma com o DadoPessoalDaColuna que diz o tipo e como ele foi detectado
    colunas_de_texto_livre:       list                # Colunas de texto em que o GuardIA procura dados pessoais escritos no meio do texto
    dados_encontrados_nos_textos: dict                # Quantos dados pessoais de cada tipo foram achados em cada coluna de texto livre
    avisos:                       list                # Colunas com possível dado sensível que o GuardIA não trata (só aparecem no relatório)
    forcar_sintetico:             dict                # Colunas de chave (PK, FK ou UNIQUE) que recebem dado sintético até no modo censura
    score_de_risco:               float = 0.0         # Score de risco R da tabela, de 0 a 100 (equação 8 do artigo)
    faixa_de_risco:               FaixaDeRisco = None # Faixa do score de risco: baixo, médio ou alto
    prioritaria:                  bool = False        # Se a tabela é prioritária: score maior que a média mais o desvio padrão de todas


@dataclass
class AnaliseDoBanco:
    """
    Resultado da análise do banco inteiro: a análise de cada tabela e o que mais é preciso para gerar
    a cópia anonimizada (a estrutura do banco, as sequences e os nomes de pessoas conhecidos).
    É criada pela função analisar_banco (banco/copia.py) e é usada para gerar o relatório e a cópia.
    """
    url:                  str                                            # Endereço do banco analisado, com a senha escondida (é o que aparece no relatório)
    tabelas:              list                                           # A análise de cada tabela do banco: uma AnaliseDaTabela por tabela
    nomes_conhecidos:     set                                            # Todos os nomes de pessoas das colunas de nome, para encontrá-los também dentro dos textos livres
    objetos_nao_copiados: list                                           # Views, functions, triggers e tipos compostos do banco, com o tipo e o nome de cada um: a cópia não os leva
    metadata:             MetaData = field(repr=False, default=None)     # Estrutura do banco lida pelo SQLAlchemy (tabelas, colunas e constraints), usada para criar a cópia
    sequencias:           list = field(repr=False, default_factory=list) # Sequences do banco, com a configuração, o valor atual e a coluna dona de cada uma, para recriá-las na cópia


@dataclass
class ResultadoDaCopia:
    """
    Resumo da cópia anonimizada que foi gerada: o endereço do banco de cópia, o modo usado e, em cada tabela,
    quantas linhas foram copiadas e quantos valores foram alterados.
    É criado pela função gerar_copia (banco/copia.py) e é usado na seção 5 do relatório.
    """
    destino:         str                                # Endereço do banco de cópia criado, com a senha escondida
    modo:            ModoDeAnonimizacao                 # Como os dados pessoais foram tratados: censura ou dados sintéticos
    linhas_copiadas: dict = field(default_factory=dict) # Quantas linhas foram copiadas de cada tabela
    alteracoes:      dict = field(default_factory=dict) # Para cada tabela, quantos valores ou trechos de texto foram trocados em cada coluna
