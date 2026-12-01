"""
Etapa 1: detecção de dados pessoais (LGPD) pelo nome da coluna e pelo conteúdo.

Regra do artigo, equação (1):   D = F ∨ (W ∧ C)

  F  padrão FORTE: basta o valor para indicar dado pessoal
     (e-mail; CPF com dígitos verificadores válidos pelo módulo 11)
  W  padrão FRACO: o valor tem o formato, mas sozinho não basta
     (formato de CPF com dígitos inválidos, RG, data, telefone, CEP,
     tipo sanguíneo, filiação sindical e religião)
  C  CONTEXTO: uma palavra do nome da coluna começa com um termo do tipo
     ("cpf", "nasc", "tel"...) ou, em texto livre, uma dessas palavras
     aparece logo antes do valor

Os tipos, as expressões regulares, as forças, os pesos e os termos de contexto
estão na tabela PADROES_DE_DETECCAO, no começo deste arquivo (Quadro 2 do artigo).

Nome de pessoa não tem padrão de valor (Quadro 2 do artigo): exige contexto
e valores com aparência de nome (2 ou mais palavras com inicial maiúscula), o
que evita tratar "Produto 1" ou "Vestuário" como nome de pessoa.

Extensão da regra para colunas de nome genérico, que não diz o que a coluna guarda
(uma letra solta ou uma das PALAVRAS_DE_NOME_GENERICO, com ou sem número no fim):
nelas o contexto C pode vir do próprio conteúdo, quando pelo menos 70% da amostra
tem o formato do tipo. Vale só para os TIPOS_RECONHECIDOS_PELO_CONTEUDO. O relatório
mostra essas colunas como "contexto pelo conteúdo", separadas da regra do artigo.
"""
import re # Importa o módulo re, de expressões regulares (busca de padrões em texto)

from guardia.enumeracoes import ForcaDoPadrao # Importa o enum com as forças do padrão (forte ou fraco)
from guardia.enumeracoes import TipoDeDadoPessoal # Importa o enum com os tipos de dado pessoal
from guardia.modelos import DadoPessoalDaColuna # Importa a classe que guarda o dado pessoal detectado em uma coluna
from guardia.modelos import DadoPessoalNoTexto # Importa a classe que guarda um dado pessoal achado no texto
from guardia.modelos import PadraoDeDeteccao # Importa a classe que guarda as regras de um tipo de dado
from guardia.utilitarios import normalizar_texto # Importa a função que deixa o texto em minúsculas e sem acentos
from guardia.utilitarios import verificar_se_esta_vazio # Importa a função que diz se um valor está vazio


# Filiação sindical: o nome do sindicato ou a situação da pessoa nele, em qualquer caixa
_EXPRESSAO_REGULAR_DE_FILIACAO_SINDICAL = (r'(?i:sind\w*.*' # Nome do sindicato
                                           r'|(?:n[ãa]o\s+)?(?:filiad[ao]|sindicalizad[ao]|associad[ao])' # Filiada ou não filiada
                                           r'|sim|n[ãa]o|em\s+avalia[çc][ãa]o|n[ãa]o\s+informad[ao])') # Sim, não, em avaliação ou não informada

# Religião: as mais declaradas no Brasil e as respostas de quem não tem religião, com ou sem acento e em qualquer caixa
_EXPRESSAO_REGULAR_DE_RELIGIAO = (r'(?i:cat[oó]lic[ao]|evang[eé]lic[ao]|protestante|crist[ãa]o?|esp[ií]rita' # Religiões cristãs e o espiritismo
                                  r'|umbanda|candombl[eé]|budista|hindu|judaic[ao]|judeu|judia|isl[aâ]mic[ao]|mu[çc]ulman[ao]' # Matriz africana, orientais, judaísmo e islamismo
                                  r'|ateu|ateia|agn[oó]stic[ao]|sem\s+religi[ãa]o|nenhuma)') # Respostas de quem não tem religião

# Quadro 2 do artigo: tipo → Expressão Regular, Força, Peso (W) e Termos de Contexto
PADROES_DE_DETECCAO = { # Cria o dicionário: cada tipo de dado pessoal e as regras para reconhecê-lo
    # Tipo de Dado                        Expressão Regular                                                          Força                Peso  Termos de contexto
    TipoDeDadoPessoal.CPF:                PadraoDeDeteccao(r'\d{3}\.?\d{3}\.?\d{3}-?\d{2}',                          ForcaDoPadrao.FORTE, 3,    'cpf'), # Regras do CPF
    TipoDeDadoPessoal.RG:                 PadraoDeDeteccao(r'\d{1,2}\.?\d{3}\.?\d{3}-?[\dXx]',                       ForcaDoPadrao.FRACO, 3,    'rg'), # Regras do RG
    TipoDeDadoPessoal.EMAIL:              PadraoDeDeteccao(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+',                          ForcaDoPadrao.FORTE, 3,    ('email', 'mail')), # Regras do e-mail
    TipoDeDadoPessoal.DATA_DE_NASCIMENTO: PadraoDeDeteccao(r'\d{2}/\d{2}/\d{4}|\d{2}-\d{2}-\d{4}|\d{4}-\d{2}-\d{2}', ForcaDoPadrao.FRACO, 2,    ('nasc', 'aniversario')), # Regras da data de nascimento
    TipoDeDadoPessoal.TELEFONE:           PadraoDeDeteccao(r'\(?\d{2}\)?\s?9?\d{4}-?\d{4}',                          ForcaDoPadrao.FRACO, 2,    ('tel', 'celular', 'fone', 'whats', 'zap', 'ramal', 'contato')), # Regras do telefone
    TipoDeDadoPessoal.NOME:               PadraoDeDeteccao(None,                                                     ForcaDoPadrao.FRACO, 1,    'nome'), # Regras do nome de pessoa (não tem expressão regular)
    TipoDeDadoPessoal.CEP:                PadraoDeDeteccao(r'\d{5}-?\d{3}',                                          ForcaDoPadrao.FRACO, 1,    ('cep', 'endereco')), # Regras do CEP

    # Dados pessoais SENSÍVEIS (Art. 5.º, II): Tipo Sanguíneo = dado referente à saúde / genético; Filiação Sindical; Religião = convicção religiosa
    TipoDeDadoPessoal.TIPO_SANGUINEO:     PadraoDeDeteccao(r'(?:AB|A|B|O)\s?[+-]',                                   ForcaDoPadrao.FRACO, 3,    'sangu',                      sensivel=True), # Regras do tipo sanguíneo
    TipoDeDadoPessoal.FILIACAO_SINDICAL:  PadraoDeDeteccao(_EXPRESSAO_REGULAR_DE_FILIACAO_SINDICAL,                  ForcaDoPadrao.FRACO, 3,    'sindic',                     sensivel=True), # Regras da filiação sindical
    TipoDeDadoPessoal.RELIGIAO:           PadraoDeDeteccao(_EXPRESSAO_REGULAR_DE_RELIGIAO,                           ForcaDoPadrao.FRACO, 3,    ('religi', 'crenc', 'credo'), sensivel=True), # Regras da religião
}

PESO_MAXIMO = max(padrao.peso for padrao in PADROES_DE_DETECCAO.values()) # Maior peso entre todos os tipos, usado no cálculo do score de risco

# Tipos sensíveis: poucos valores possíveis, então não podem ter troca 1-para-1 (seria
# reversível pela frequência); são censurados ou sorteados de novo em todas as linhas.
TIPOS_SENSIVEIS = {tipo for tipo, padrao in PADROES_DE_DETECCAO.items() if padrao.sensivel} # Conjunto com os tipos marcados como sensíveis na tabela acima

# Fração mínima da amostra de uma coluna que precisa casar com o padrão
LIMIAR_DE_DETECCAO = 0.5 # Metade da amostra (0,5 = 50%)

# Extensão da regra do artigo: numa coluna de nome genérico, o contexto C pode vir do próprio conteúdo.
# Palavras que, sozinhas no nome da coluna (com ou sem número no fim), não dizem o que ela guarda
PALAVRAS_DE_NOME_GENERICO = { # Cria o conjunto com essas palavras
    'campo', 'coluna', 'col', 'dado', 'dados', 'info', 'informacao', 'informacoes', # Palavras de campo e de informação
    'valor', 'valores', 'item', 'extra', 'outro', 'outros', 'atributo', # Palavras de valor e de item
    'attr', 'field', 'value', # Palavras em inglês
}

# Fração mínima da amostra que precisa ter o formato do tipo quando o contexto vem do conteúdo
LIMIAR_DO_CONTEXTO_PELO_CONTEUDO = 0.7 # Maior que o LIMIAR_DE_DETECCAO, porque não há o nome da coluna para confirmar

# Tipos que podem ser reconhecidos pelo conteúdo: os que têm um formato próprio, difícil de confundir.
# Ficam de fora o nome de pessoa e a filiação sindical, cujos valores se parecem com outros textos,
# e o CPF, que sem os dígitos verificadores certos não é reconhecido sem o nome da coluna.
TIPOS_RECONHECIDOS_PELO_CONTEUDO = {
    TipoDeDadoPessoal.RG,
    TipoDeDadoPessoal.TELEFONE,
    TipoDeDadoPessoal.CEP,
    TipoDeDadoPessoal.DATA_DE_NASCIMENTO,
    TipoDeDadoPessoal.TIPO_SANGUINEO,
    TipoDeDadoPessoal.RELIGIAO,
}

# Valor inteiro da coluna casando com o padrão (fullmatch)
_EXPRESSOES_REGULARES_DOS_VALORES = { # Cria o dicionário: cada tipo e a sua expressão regular já preparada para uso
    tipo: re.compile(padrao.expressao_regular) # Prepara (compila) a expressão regular do tipo, para a busca ficar mais rápida
    for tipo, padrao in PADROES_DE_DETECCAO.items() if padrao.expressao_regular # Passa por todos os tipos que têm expressão regular
}

# Nome de pessoa: palavras com inicial maiúscula, aceitando "da", "de", "do", "das", "dos", "e"
_PALAVRA_DE_NOME = r"[A-ZÀ-Ý][a-zà-ÿ]+" # Padrão de uma palavra de nome: uma letra maiúscula seguida de letras minúsculas

_EXPRESSAO_REGULAR_DE_NOME_DE_PESSOA = re.compile(rf"{_PALAVRA_DE_NOME}(?:\s+(?:(?:d[aeo]s?|e)\s+)?{_PALAVRA_DE_NOME})+") # Padrão do nome inteiro: uma palavra de nome e mais uma ou várias, com "da", "de", "do", "das", "dos" ou "e" no meio, se houver

# Dados pessoais SENSÍVEIS (Art. 5.º, II) que o protótipo não trata, ou que não foram reconhecidos pelo valor:
# só geram aviso no relatório, pelo nome da coluna.
TERMOS_DE_DADOS_SENSIVEIS = { # Cria o dicionário: categoria de dado sensível e os começos de palavra que a indicam
    'saúde':                         ('sangu', 'saude', 'doenc', 'diagnost', 'medic', 'alergi'), # Termos de dados de saúde
    'filiação a sindicato':          ('sindic',), # Termo de filiação a sindicato
    'convicção religiosa':           ('religi',), # Termo de religião
    'origem racial ou étnica':       ('etni', 'raca'), # Termos de raça e etnia
    'opinião política':              ('politic', 'partido'), # Termos de política
    'dado genético ou biométrico':   ('biometr', 'genetic', 'dna'), # Termos de dados genéticos e biométricos
    'vida sexual':                   ('sexual' , 'orientacao'), # Termos de vida sexual
}

# Quantas palavras antes do valor são olhadas para achar contexto em texto livre
JANELA_DE_CONTEXTO_NO_TEXTO = 4 # O GuardIA olha as 4 palavras que vêm antes do valor

# Ordem da busca no texto: padrões fortes primeiro, depois os fracos (que precisam de contexto)
_TIPOS_NA_ORDEM_DE_BUSCA = ( # Cria a tupla (lista que não muda) com os tipos na ordem em que são procurados
    TipoDeDadoPessoal.EMAIL, TipoDeDadoPessoal.CPF, TipoDeDadoPessoal.TELEFONE, # Primeiro o e-mail e o CPF (fortes), depois o telefone
    TipoDeDadoPessoal.CEP, TipoDeDadoPessoal.DATA_DE_NASCIMENTO, TipoDeDadoPessoal.RG, # Por último o CEP, a data de nascimento e o RG
)

# Trecho dentro de um texto casando com o padrão (sem dígito colado antes ou depois)
_EXPRESSOES_REGULARES_DOS_TEXTOS = { # Cria o dicionário: cada tipo e a expressão regular usada para achá-lo no meio de um texto
    tipo: re.compile(padrao.expressao_regular if tipo == TipoDeDadoPessoal.EMAIL # O e-mail usa a expressão regular do jeito que está na tabela
                     else rf'(?<!\d){padrao.expressao_regular}(?!\d)') # Os outros tipos não podem ter dígito colado antes nem depois
    for tipo, padrao in PADROES_DE_DETECCAO.items() if padrao.expressao_regular # Passa por todos os tipos que têm expressão regular
}

_EXPRESSAO_REGULAR_DE_PALAVRA = re.compile(r"[A-Za-zÀ-ÿ]+") # Padrão de uma palavra: uma ou mais letras seguidas, com ou sem acento


def classificar_coluna(nome_da_coluna, valores):
    """
    Aplica a regra D = F ∨ (W ∧ C) a uma amostra de valores da coluna para descobrir se ela tem dado pessoal.
    Se o nome da coluna é genérico, o contexto C também pode vir do conteúdo: o tipo é aceito quando pelo
    menos LIMIAR_DO_CONTEXTO_PELO_CONTEUDO da amostra tem o formato dele (só para os TIPOS_RECONHECIDOS_PELO_CONTEUDO).
    Quando mais de um tipo combina, escolhe primeiro o que o nome da coluna indica; depois o de padrão forte,
    o de maior taxa e, por último, o de maior peso.

    Retorna:
        DadoPessoalDaColuna | None: o dado pessoal detectado na coluna, ou None se nenhum tipo combinar.
    """
    amostra = [texto for texto in (_converter_para_texto(valor) for valor in valores) if texto] # Transforma cada valor em texto e descarta os vazios

    if not amostra: # Confere se não sobrou nenhum valor preenchido
        return None # Sem valores, não há o que detectar: devolve None (nada)

    tipos_indicados_pelo_contexto = identificar_tipos_pelo_contexto(nome_da_coluna) # Descobre quais tipos o nome da coluna indica (o C da regra)
    nome_generico = _verificar_se_nome_e_generico(nome_da_coluna) # Confere se o nome da coluna é genérico e não diz o que ela guarda
    total_da_amostra = len(amostra) # Conta quantos valores preenchidos há na amostra
    candidatos = [] # Lista que vai guardar todos os tipos que a coluna pode ser

    def criar_achado(tipo, forca, taxa, tem_contexto, contexto_pelo_conteudo=False):
        """
        Cria o DadoPessoalDaColuna de um tipo, com o peso e a marcação de dado sensível tirados da tabela de padrões.

        Retorna:
            DadoPessoalDaColuna: o resultado da detecção para o tipo.
        """
        padrao = PADROES_DE_DETECCAO[tipo] # Pega as regras do tipo na tabela de padrões
        return DadoPessoalDaColuna(tipo, forca, padrao.peso, taxa, tem_contexto, sensivel=tipo in TIPOS_SENSIVEIS, contexto_pelo_conteudo=contexto_pelo_conteudo) # Informa se o contexto veio do conteúdo da coluna

    for tipo, padrao in PADROES_DE_DETECCAO.items(): # Testa a coluna contra cada tipo de dado da tabela
        if tipo == TipoDeDadoPessoal.NOME: # O nome de pessoa não tem expressão regular, então é testado de outro jeito
            if TipoDeDadoPessoal.NOME in tipos_indicados_pelo_contexto:                          # W ∧ C
                taxa = sum(_validar_nome_de_pessoa(valor) for valor in amostra) / total_da_amostra # Calcula a parte da amostra que tem cara de nome de pessoa

                if taxa >= LIMIAR_DE_DETECCAO: # Confere se pelo menos metade da amostra tem cara de nome
                    candidatos.append(criar_achado(tipo, ForcaDoPadrao.FRACO, taxa, True)) # Guarda o nome como candidato, detectado por padrão fraco com contexto

            continue # Pula para o próximo tipo da tabela

        valores_que_casam = [valor for valor in amostra if _EXPRESSOES_REGULARES_DOS_VALORES[tipo].fullmatch(valor)] # Separa os valores que têm exatamente o formato do tipo
        taxa_do_formato = len(valores_que_casam) / total_da_amostra # Calcula a parte da amostra que tem o formato do tipo

        if tipo == TipoDeDadoPessoal.CPF: # O CPF só é padrão forte quando os dígitos verificadores estão certos
            taxa_do_padrao_forte = sum(validar_cpf(valor) for valor in valores_que_casam) / total_da_amostra # Calcula a parte da amostra que é CPF válido

        else: # Para os outros tipos
            taxa_do_padrao_forte = taxa_do_formato if padrao.forca == ForcaDoPadrao.FORTE else 0.0 # Usa a taxa do formato se o tipo for forte; se for fraco, a taxa forte é 0

        tem_contexto = tipo in tipos_indicados_pelo_contexto # Confere se o nome da coluna indica este tipo

        if taxa_do_padrao_forte >= LIMIAR_DE_DETECCAO:                                           # F
            candidatos.append(criar_achado(tipo, ForcaDoPadrao.FORTE, taxa_do_padrao_forte, tem_contexto)) # Guarda o tipo como candidato, detectado por padrão forte

        elif taxa_do_formato >= LIMIAR_DE_DETECCAO and tem_contexto:                             # W ∧ C
            candidatos.append(criar_achado(tipo, ForcaDoPadrao.FRACO, taxa_do_formato, True)) # Guarda o tipo como candidato, detectado por padrão fraco com contexto

        elif nome_generico and tipo in TIPOS_RECONHECIDOS_PELO_CONTEUDO and taxa_do_formato >= LIMIAR_DO_CONTEXTO_PELO_CONTEUDO: # W ∧ C pelo conteúdo
            candidatos.append(criar_achado(tipo, ForcaDoPadrao.FRACO, taxa_do_formato, False, contexto_pelo_conteudo=True)) # Guarda o tipo como candidato, com o contexto vindo do conteúdo

    if not candidatos: # Confere se nenhum tipo combinou com a coluna
        return None # Nenhum dado pessoal detectado: devolve None (nada)
    # Prioridade: o tipo que o nome da coluna indica; depois padrão forte; depois a maior taxa
    achado = max(candidatos, key=lambda achado_candidato: (achado_candidato.tem_contexto, # Escolhe o melhor candidato: primeiro o que tem contexto
                                                           achado_candidato.forca == ForcaDoPadrao.FORTE, # Depois o de padrão forte
                                                           achado_candidato.taxa, # Depois o de maior taxa
                                                           achado_candidato.peso)) # Por último, o de maior peso

    if achado.sensivel: # Confere se o tipo escolhido é dado sensível
        achado.valores_observados = tuple(sorted(set(amostra))) # Guarda os valores diferentes da amostra, em ordem, para o sorteio do dado sintético
        achado.taxa_de_preenchimento = total_da_amostra / len(valores) # Guarda a parte das linhas que tem valor preenchido

    return achado # Devolve o dado pessoal escolhido


def identificar_tipos_pelo_contexto(nome_da_coluna):
    """
    Identifica os tipos de dado que o nome da coluna indica (o contexto C da regra).
    Compara os termos de contexto com o começo de cada palavra do nome, e não com o nome inteiro,
    para um termo curto não ser achado no meio de outra palavra.

    Retorna:
        set[TipoDeDadoPessoal]: os tipos indicados pelo nome da coluna (vazio se nenhum for indicado).
    """
    palavras = _dividir_nome_da_coluna_em_palavras(nome_da_coluna) # Separa o nome da coluna em palavras

    return { # Devolve um conjunto (grupo sem repetição) com os tipos encontrados
        tipo for tipo, padrao in PADROES_DE_DETECCAO.items() # Passa por cada tipo de dado e pelas suas regras
        if any(palavra.startswith(termo) for palavra in palavras for termo in padrao.termos_de_contexto) # Fica com o tipo se alguma palavra do nome começa com um dos seus termos de contexto
    }


def _verificar_se_nome_e_generico(nome_da_coluna):
    """
    Verifica se o nome da coluna é genérico, ou seja, se ele não diz o que a coluna guarda: cada palavra
    do nome é uma letra solta ou uma das PALAVRAS_DE_NOME_GENERICO, com ou sem número no fim.

    Retorna:
        bool: True se o nome for genérico, ou False se não for.
    """
    palavras = _dividir_nome_da_coluna_em_palavras(nome_da_coluna)[:-1] # Separa o nome em palavras, sem a última da lista, que é a junção de todas
    palavras_sem_numero = [palavra.rstrip('0123456789') for palavra in palavras] # Tira os números do fim de cada palavra

    return bool(palavras) and all(len(palavra) <= 1 or palavra in PALAVRAS_DE_NOME_GENERICO # Devolve verdadeiro se cada palavra for uma letra solta ou uma palavra genérica
                                  for palavra in palavras_sem_numero) # Passa por cada palavra do nome, já sem o número do fim


def _validar_nome_de_pessoa(valor):
    """
    Verifica se o valor tem aparência de nome de pessoa: 2 ou mais palavras com inicial maiúscula.

    Retorna:
        bool: True se o valor parecer um nome de pessoa, ou False se não parecer.
    """
    return bool(_EXPRESSAO_REGULAR_DE_NOME_DE_PESSOA.fullmatch(_converter_para_texto(valor))) # Verifica se o nome da pessoa é compatível com a expressão regular de nomes.


def validar_cpf(cpf):
    """
    Valida o CPF: confere se ele tem 11 dígitos, se os dígitos não são todos iguais e se os dígitos
    verificadores estão corretos.

    Retorna:
        bool: True se o CPF for válido, ou False se não for.
    """
    digitos = re.sub(r'\D', '', str(cpf)) # Remove todos os caracteres que não são digitos.

    if len(digitos) != 11 or len(set(digitos)) == 1: # Checa se o CPF não tem 11 digitos ou se todos os digitos são iguais.
        return False # Devolve falso: o CPF é inválido

    # Verifica se os digitos verificadores do CPF são validos.
    digitos_verificadores_esperados = calcular_digitos_verificadores_do_cpf(digitos[:9]) # Calcula os 2 dígitos verificadores a partir dos 9 primeiros dígitos
    digitos_verificadores_informados = (int(digitos[9]), int(digitos[10])) # Pega os 2 últimos dígitos do CPF informado, como números

    return digitos_verificadores_esperados == digitos_verificadores_informados # Devolve verdadeiro se os dígitos calculados forem iguais aos informados


def calcular_digitos_verificadores_do_cpf(nove_digitos):
    """
    Calcula os 2 dígitos verificadores do CPF a partir dos 9 primeiros dígitos, pelas equações (5), (6) e (7) do artigo.

    Retorna:
        tuple[int, int]: o 1.º e o 2.º dígitos verificadores.
    """
    digitos = [int(caractere) for caractere in nove_digitos] # Transforma o texto com os 9 dígitos em uma lista de números.

    # No Python a posição começa em 0; no artigo, i começa em 1 (i = posicao + 1).
    # Por isso o peso (11 − i) do artigo vira (10 − posicao) aqui, e (12 − i) vira (11 − posicao).

    # Equações (5) e (6): S1 = Σ d_i · (11 − i), com i = 1..9
    primeira_soma = sum(digitos[posicao] * (10 - posicao) for posicao in range(9)) # Multiplica cada um dos 9 primeiros dígitos pelo seu peso (10, 9, 8, ..., 2) e soma os resultados.
    primeiro_resto = primeira_soma % 11 # Resto da divisão da 1.ª soma por 11 (o operador % dá o resto da divisão, chamado de "módulo 11").
    primeiro_digito_verificador = 0 if primeiro_resto < 2 else 11 - primeiro_resto # Define o 1.º dígito verificador: 0 se o resto for 0 ou 1; senão, 11 menos o resto.

    # Equação (7): S2 = Σ d_i · (12 − i), com i = 1..9, + 2 · DV1
    segunda_soma = sum(digitos[posicao] * (11 - posicao) for posicao in range(9)) + 2 * primeiro_digito_verificador # Multiplica os 9 primeiros dígitos pelos pesos (11, 10, ..., 3), soma os resultados e soma também 2 vezes o 1.º dígito verificador.
    segundo_resto = segunda_soma % 11 # Resto da divisão da 2.ª soma por 11.
    segundo_digito_verificador = 0 if segundo_resto < 2 else 11 - segundo_resto # Define o 2.º dígito verificador, com a mesma regra do 1.º.

    return primeiro_digito_verificador, segundo_digito_verificador # Retorna o 1.º e o 2.º dígitos verificadores.


def identificar_dado_sensivel(nome_da_coluna):
    """
    Identifica, pelo nome da coluna, a categoria de dado pessoal sensível (Art. 5.º, II) que ela pode guardar.

    Retorna:
        str | None: a categoria sugerida pelo nome da coluna, ou None se o nome não sugerir nenhuma.
    """
    palavras = _dividir_nome_da_coluna_em_palavras(nome_da_coluna) # Separa o nome da coluna em palavras

    for categoria, termos in TERMOS_DE_DADOS_SENSIVEIS.items(): # Passa por cada categoria e pelos seus termos
        if any(palavra.startswith(termo) for palavra in palavras for termo in termos): # Confere se alguma palavra do nome começa com algum termo da categoria
            return categoria # Devolve a categoria encontrada

    return None # Nenhuma categoria combinou: devolve None (nada)


def escanear_texto(texto, nomes_conhecidos=frozenset()):
    """
    Procura os dados pessoais escritos dentro de um texto livre.
    Os padrões fortes são aceitos sozinhos; os fracos, só com uma palavra de contexto pouco antes do valor.
    Os nomes conhecidos (das colunas de nome) também são procurados no texto.

    Retorna:
        list[DadoPessoalNoTexto]: os dados pessoais encontrados, na ordem em que aparecem no texto (vazia se não houver nenhum).
    """
    texto = _converter_para_texto(texto) # Transforma o valor em texto

    if not texto: # Confere se o texto está vazio
        return [] # Texto vazio: devolve uma lista vazia

    trechos = [] # Lista que vai guardar os dados pessoais encontrados

    def verificar_posicao_livre(inicio, fim):
        """
        Verifica se o pedaço do texto entre inicio e fim ainda não faz parte de nenhum trecho encontrado.

        Retorna:
            bool: True se o pedaço estiver livre, ou False se ele ocupar parte de um trecho já encontrado.
        """
        return all(fim <= trecho.inicio or inicio >= trecho.fim for trecho in trechos) # Devolve verdadeiro se o pedaço não encosta em nenhum trecho já encontrado

    for tipo in _TIPOS_NA_ORDEM_DE_BUSCA: # Procura cada tipo de dado, na ordem definida acima
        for ocorrencia in _EXPRESSOES_REGULARES_DOS_TEXTOS[tipo].finditer(texto): # Passa por cada pedaço do texto que tem o formato do tipo
            if not verificar_posicao_livre(ocorrencia.start(), ocorrencia.end()): # Confere se esse pedaço já faz parte de outro dado encontrado
                continue # Pula para o próximo pedaço

            tem_padrao_forte = (tipo == TipoDeDadoPessoal.EMAIL or (tipo == TipoDeDadoPessoal.CPF and validar_cpf(ocorrencia.group()))) # É padrão forte se for e-mail ou CPF com os dígitos verificadores certos

            if tem_padrao_forte or _verificar_contexto_antes_do_valor(texto, ocorrencia.start(), tipo): # Aceita o pedaço se é padrão forte ou se há palavra de contexto antes dele
                trechos.append(DadoPessoalNoTexto(ocorrencia.start(), ocorrencia.end(), tipo, ocorrencia.group())) # Guarda o dado encontrado, com a posição dele no texto

    if nomes_conhecidos: # Confere se foram informados nomes de pessoas conhecidos
        for trecho in _encontrar_nomes_conhecidos(texto, nomes_conhecidos): # Passa por cada nome conhecido achado no texto
            if verificar_posicao_livre(trecho.inicio, trecho.fim): # Confere se o nome não está em cima de outro dado já encontrado
                trechos.append(trecho) # Guarda o nome encontrado

    return sorted(trechos, key=lambda trecho: trecho.inicio) # Devolve os dados encontrados na ordem em que aparecem no texto


def _verificar_contexto_antes_do_valor(texto, inicio, tipo):
    """
    Verifica se uma palavra de contexto do tipo aparece entre as palavras que vêm logo antes do valor no texto.

    Retorna:
        bool: True se houver palavra de contexto antes do valor, ou False se não houver.
    """
    palavras = normalizar_texto(texto[:inicio]).split()[-JANELA_DE_CONTEXTO_NO_TEXTO:] # Pega o texto antes do valor, sem acentos, e fica com as últimas 4 palavras
    partes_das_palavras = [parte for palavra in palavras for parte in re.split(r'[^a-z0-9]+', palavra) if parte] # Corta cada palavra em tudo que não é letra nem número
    # Junta cada parte com a seguinte, para achar também os termos escritos com hífen no meio
    partes_das_palavras += [''.join(partes_das_palavras[posicao:posicao + 2]) # Acrescenta à lista cada parte grudada na parte seguinte
                            for posicao in range(len(partes_das_palavras))] # Passa por todas as posições da lista de partes
    termos_de_contexto = PADROES_DE_DETECCAO[tipo].termos_de_contexto # Pega os termos de contexto do tipo na tabela de padrões

    return any(parte.startswith(termo) for parte in partes_das_palavras for termo in termos_de_contexto) # Devolve verdadeiro se alguma parte começa com algum termo de contexto


def _encontrar_nomes_conhecidos(texto, nomes_conhecidos):
    """
    Encontra no texto os nomes de pessoas já conhecidos (das colunas de nome), testando primeiro os grupos
    de palavras mais longos.

    Retorna:
        list[DadoPessoalNoTexto]: os nomes encontrados, na ordem em que aparecem no texto.
    """
    trechos = [] # Lista que vai guardar os nomes encontrados
    palavras = list(_EXPRESSAO_REGULAR_DE_PALAVRA.finditer(texto)) # Acha todas as palavras do texto, com a posição de cada uma
    indice_inicial = 0 # Começa pela primeira palavra do texto

    while indice_inicial < len(palavras): # Repete enquanto ainda houver palavras para testar
        achou = False # Ainda não achou nenhum nome começando nesta palavra

        for indice_final in range(min(indice_inicial + 6, len(palavras)), indice_inicial + 1, -1): # Testa grupos de até 6 palavras, do maior para o menor
            inicio, fim = palavras[indice_inicial].start(), palavras[indice_final - 1].end() # Pega onde o grupo de palavras começa e termina no texto
            candidato = texto[inicio:fim] # Recorta do texto o grupo de palavras

            if candidato in nomes_conhecidos: # Confere se esse grupo é um nome de pessoa conhecido
                trechos.append(DadoPessoalNoTexto(inicio, fim, TipoDeDadoPessoal.NOME, candidato)) # Guarda o nome encontrado, com a posição dele no texto
                indice_inicial, achou = indice_final, True # Pula para a palavra logo depois do nome e marca que achou
                break # Para de testar grupos menores

        if not achou: # Confere se nenhum nome começa nesta palavra
            indice_inicial += 1 # Passa para a próxima palavra

    return trechos # Devolve a lista de nomes encontrados


def _dividir_nome_da_coluna_em_palavras(nome_da_coluna):
    """
    Divide o nome da coluna em palavras, separando nos sinais (como o "_") e na passagem de letra minúscula
    para maiúscula, e deixa tudo em minúsculas e sem acentos.

    Retorna:
        list[str]: as palavras do nome e, no fim, todas elas juntas numa palavra só.
    """
    nome_da_coluna = re.sub(r'([a-z])([A-Z])', r'\1_\2', str(nome_da_coluna)) # Coloca um "_" entre uma minúscula e a maiúscula que vem logo depois
    nome_da_coluna = normalizar_texto(nome_da_coluna) # Deixa o nome em minúsculas e sem acentos
    palavras = [palavra for palavra in re.split(r'[^a-z0-9]+', nome_da_coluna) if palavra] # Corta o nome em tudo que não é letra nem número e guarda os pedaços que não ficaram vazios
    palavras_juntas = ''.join(palavras) # Todas as palavras juntas, sem separador entre elas

    return palavras + [palavras_juntas] # Devolve a lista com as palavras e, no fim, todas elas juntas


def _converter_para_texto(valor):
    """
    Converte o valor em texto, sem os espaços das pontas.

    Retorna:
        str: o valor como texto, ou um texto vazio se o valor for None ou NaN.
    """
    return '' if verificar_se_esta_vazio(valor) else str(valor).strip() # Devolve texto vazio se o valor estiver vazio; senão, o valor como texto sem espaços nas pontas
