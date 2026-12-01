"""
Etapa 2: classificação dos dados pessoais encontrados e do risco de cada tabela.

- Classificação LGPD de cada tipo de dado: direto, indireto ou sensível, com risco e mitigação.
- Situação de conformidade: conforme, atenção ou não conforme, equações (2), (3) e (4).
- Score de risco R de cada tabela, equação (8), e a faixa dele: baixo, médio ou alto.
- Priorização: tabelas com R > μ + σ são prioritárias.
"""
import statistics # Importa o módulo statistics, que calcula média e desvio padrão

from guardia.deteccao import PADROES_DE_DETECCAO, PESO_MAXIMO # Importa a tabela de regras de cada tipo e o maior peso entre os tipos
from guardia.enumeracoes import ClassificacaoDoDadoPessoal # Importa o enum com as classificações de dado pessoal
from guardia.enumeracoes import FaixaDeRisco # Importa o enum com as faixas de risco (baixo, médio e alto)
from guardia.enumeracoes import NivelDeRisco # Importa o enum com os níveis de risco
from guardia.enumeracoes import SituacaoDeConformidade # Importa o enum com as situações de conformidade
from guardia.enumeracoes import TipoDeDadoPessoal # Importa o enum com os tipos de dado pessoal
from guardia.modelos import RegraDeClassificacao # Importa a classe que guarda a classificação de um tipo de dado


_MITIGACAO_DE_DADO_SENSIVEL = 'Remover ou anonimizar em todas as linhas' # Mitigação sugerida para os tipos de dado sensível

# Classificação LGPD de cada tipo de dado pessoal: classificação, risco e mitigação
REGRAS_DE_CLASSIFICACAO = { # Cria o dicionário: cada tipo de dado pessoal e a sua classificação
    TipoDeDadoPessoal.CPF:                RegraDeClassificacao(ClassificacaoDoDadoPessoal.DIRETO,                        NivelDeRisco.CRITICO,        'Mascarar 6 dígitos'), # Classificação do CPF
    TipoDeDadoPessoal.RG:                 RegraDeClassificacao(ClassificacaoDoDadoPessoal.DIRETO,                        NivelDeRisco.ALTO,           'Mascarar prefixo/sufixo'), # Classificação do RG
    TipoDeDadoPessoal.NOME:               RegraDeClassificacao(ClassificacaoDoDadoPessoal.DIRETO,                        NivelDeRisco.ALTO,           'Ocultar sobrenome'), # Classificação do nome de pessoa
    TipoDeDadoPessoal.EMAIL:              RegraDeClassificacao(ClassificacaoDoDadoPessoal.DIRETO,                        NivelDeRisco.ALTO,           'Ocultar prefixo do usuário'), # Classificação do e-mail
    TipoDeDadoPessoal.TELEFONE:           RegraDeClassificacao(ClassificacaoDoDadoPessoal.DIRETO,                        NivelDeRisco.ALTO,           'Ocultar os 4 últimos dígitos'), # Classificação do telefone
    TipoDeDadoPessoal.DATA_DE_NASCIMENTO: RegraDeClassificacao(ClassificacaoDoDadoPessoal.INDIRETO,                      NivelDeRisco.MEDIO,          'Reter apenas o ano'), # Classificação da data de nascimento
    TipoDeDadoPessoal.CEP:                RegraDeClassificacao(ClassificacaoDoDadoPessoal.INDIRETO,                      NivelDeRisco.BAIXO_OU_MEDIO, 'Ocultar os 3 últimos dígitos'), # Classificação do CEP

    # Dados pessoais sensíveis (Art. 5.º, II)
    TipoDeDadoPessoal.TIPO_SANGUINEO:     RegraDeClassificacao(ClassificacaoDoDadoPessoal.SENSIVEL_DE_SAUDE,             NivelDeRisco.CRITICO,        _MITIGACAO_DE_DADO_SENSIVEL), # Risco crítico e a mitigação de dado sensível
    TipoDeDadoPessoal.FILIACAO_SINDICAL:  RegraDeClassificacao(ClassificacaoDoDadoPessoal.SENSIVEL_DE_FILIACAO_SINDICAL, NivelDeRisco.CRITICO,        _MITIGACAO_DE_DADO_SENSIVEL), # Risco crítico e a mitigação de dado sensível
    TipoDeDadoPessoal.RELIGIAO:           RegraDeClassificacao(ClassificacaoDoDadoPessoal.SENSIVEL_DE_RELIGIAO,          NivelDeRisco.CRITICO,        _MITIGACAO_DE_DADO_SENSIVEL), # Risco crítico e a mitigação de dado sensível
}

# Regra devolvida para um tipo que não está na tabela acima
_REGRA_DE_TIPO_DESCONHECIDO = RegraDeClassificacao(ClassificacaoDoDadoPessoal.REQUER_ANALISE_MANUAL, NivelDeRisco.DESCONHECIDO, 'N/A') # O risco é desconhecido e não há mitigação sugerida

# Fator c_i do artigo: 1 = Não conforme, 0,5 = Atenção, 0 = Conforme
FATOR_DE_CONFORMIDADE = { # Cria o dicionário: cada situação de conformidade e o seu fator
    SituacaoDeConformidade.NAO_CONFORME: 1.0, # O risco conta inteiro
    SituacaoDeConformidade.ATENCAO: 0.5, # O risco conta pela metade
    SituacaoDeConformidade.CONFORME: 0.0, # O risco não conta
}

# Faixas iniciais do score (a calibrar nos testes): (limite de cima, faixa)
FAIXAS_DE_RISCO = ((10, FaixaDeRisco.BAIXO), (30, FaixaDeRisco.MEDIO), (float('inf'), FaixaDeRisco.ALTO)) # Abaixo de 10 é baixo, abaixo de 30 é médio e o resto é alto (inf = infinito)


def classificar_tipo_de_dado(tipo):
    """
    Classifica um tipo de dado pessoal segundo a LGPD: classificação, nível de risco e mitigação sugerida.

    Retorna:
        RegraDeClassificacao: a classificação do tipo, ou a de análise manual se o tipo não estiver na tabela.
    """
    return REGRAS_DE_CLASSIFICACAO.get(tipo, _REGRA_DE_TIPO_DESCONHECIDO) # Devolve a regra do tipo; se ele não estiver na tabela, devolve a regra de tipo desconhecido


def classificar_conformidade(detectado, protegido, exposto):
    """
    Classifica a situação de conformidade de um dado pessoal, pelas equações (2), (3) e (4) do artigo:
    conforme se ele não foi detectado ou está protegido; não conforme se está exposto; atenção nos outros casos.

    Retorna:
        SituacaoDeConformidade: conforme, atenção ou não conforme.
    """
    if not detectado or protegido: # Confere se o dado não foi detectado ou se está protegido
        return SituacaoDeConformidade.CONFORME # Nesses casos, está conforme

    return SituacaoDeConformidade.NAO_CONFORME if exposto else SituacaoDeConformidade.ATENCAO # Se está exposto, não está conforme; senão, merece atenção


def calcular_score_de_risco(tipos_por_campo, total_de_campos, conformidade=SituacaoDeConformidade.NAO_CONFORME):
    """
    Calcula o score de risco R de uma tabela pela equação (8) do artigo: R = 100 · (Σ r_i) / (w_máx · N),
    com r_i = w_i · c_i. tipos_por_campo é a lista com os tipos detectados em cada campo com dado pessoal;
    um campo de texto livre pode ter vários tipos, e vale o de maior peso. No banco de dados, o dado
    gravado em texto claro já está exposto (E verdadeiro).

    Retorna:
        float: o score de 0 a 100, com 2 casas decimais (0 se a tabela não tiver campos).
    """
    if total_de_campos <= 0: # Confere se a tabela não tem campos (evita dividir por zero)
        return 0.0 # Sem campos, o score é 0

    fator = FATOR_DE_CONFORMIDADE[conformidade] # Pega o fator da situação de conformidade
    soma_dos_riscos = sum(max(PADROES_DE_DETECCAO[tipo].peso for tipo in tipos) * fator for tipos in tipos_por_campo if tipos) # Faz isso para todos os campos que têm tipo detectado, e soma tudo

    return round(100 * soma_dos_riscos / (PESO_MAXIMO * total_de_campos), 2) # Aplica a equação 8 e arredonda o resultado para 2 casas decimais


def calcular_faixa_de_risco(score_de_risco):
    """
    Calcula a faixa do score de risco: baixo (R < 10), médio (10 ≤ R < 30) ou alto (R ≥ 30).

    Retorna:
        FaixaDeRisco: a faixa em que o score fica.
    """
    for limite, faixa_de_risco in FAIXAS_DE_RISCO: # Passa por cada faixa, da mais baixa para a mais alta
        if score_de_risco < limite: # Confere se o score fica abaixo do limite de cima da faixa
            return faixa_de_risco # Devolve a faixa encontrada

    return FAIXAS_DE_RISCO[-1][1] # Se nenhuma faixa serviu, devolve a última (a faixa alta)


def priorizar_tabelas(scores_por_tabela):
    """
    Prioriza as tabelas: marca como prioritárias as que têm score maior que a média mais o desvio padrão
    de todos os scores (R > μ + σ). Com menos de 2 tabelas, nenhuma é prioritária.

    Retorna:
        dict[str, bool]: cada nome de tabela com True, se ela for prioritária, ou False, se não for.
    """
    valores = list(scores_por_tabela.values()) # Pega só os scores, numa lista

    if len(valores) < 2: # Com menos de 2 tabelas não dá para comparar uma com as outras
        return {nome_da_tabela: False for nome_da_tabela in scores_por_tabela} # Nenhuma tabela é prioritária

    limite = statistics.mean(valores) + statistics.pstdev(valores) # Calcula o limite: a média dos scores mais o desvio padrão deles

    return {nome_da_tabela: score_da_tabela > limite for nome_da_tabela, score_da_tabela in scores_por_tabela.items()} # Marca como prioritária cada tabela com score acima do limite
