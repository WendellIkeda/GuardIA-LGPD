"""
Enumerações do GuardIA: as listas fechadas de opções.

Todas são StrEnum: cada opção também é um texto. Assim TipoDeDadoPessoal.CPF == 'cpf'
é verdadeiro, e a opção pode ser escrita no relatório, comparada com o texto que vem
do banco ou da IA e usada como chave de dicionário. A vantagem sobre escrever o texto
direto no código: um nome digitado errado dá erro na hora, em vez de passar calado.
"""
from enum import StrEnum # Importa o StrEnum, um tipo de enum em que cada opção também é um texto


class TipoDeDadoPessoal(StrEnum):
    """
    Os tipos de dado pessoal que o GuardIA sabe detectar (Quadro 2 do artigo).
    É um StrEnum: cada tipo também é um texto, então pode ser comparado com texto,
    escrito no relatório e usado como chave de dicionário.
    """
    CPF = 'cpf'                                  # Cadastro de Pessoa Física
    RG = 'rg'                                    # Registro Geral (carteira de identidade)
    EMAIL = 'email'                              # Endereço de e-mail
    DATA_DE_NASCIMENTO = 'data_de_nascimento'    # Data em que a pessoa nasceu
    TELEFONE = 'telefone'                        # Número de telefone ou celular
    NOME = 'nome'                                # Nome de pessoa
    CEP = 'cep'                                  # Código de Endereçamento Postal
    TIPO_SANGUINEO = 'tipo_sanguineo'            # Dado pessoal sensível (Art. 5.º, II): saúde
    FILIACAO_SINDICAL = 'filiacao_sindical'      # Dado pessoal sensível (Art. 5.º, II)
    RELIGIAO = 'religiao'                        # Dado pessoal sensível (Art. 5.º, II): convicção religiosa


class ForcaDoPadrao(StrEnum):
    """Força do padrão de um tipo de dado na regra D = F ∨ (W ∧ C) do artigo."""
    FORTE = 'forte'      # F: só o valor já basta para indicar o dado pessoal
    FRACO = 'fraco'      # W: o valor tem o formato, mas também precisa do contexto (C)


class ClassificacaoDoDadoPessoal(StrEnum):
    """Classificação LGPD de um tipo de dado pessoal (Art. 5.º, I e II)."""
    DIRETO = 'Dado Pessoal Direto'                    # Identifica a pessoa sozinho
    INDIRETO = 'Dado Pessoal Indireto'                # Identifica a pessoa junto com outros dados
    SENSIVEL_DE_SAUDE = 'Dado Pessoal Sensível (saúde)'                               # Dado sensível sobre a saúde da pessoa
    SENSIVEL_DE_FILIACAO_SINDICAL = 'Dado Pessoal Sensível (filiação a sindicato)'    # Dado sensível sobre a filiação da pessoa a um sindicato
    SENSIVEL_DE_RELIGIAO = 'Dado Pessoal Sensível (convicção religiosa)'              # Dado sensível sobre a religião da pessoa
    REQUER_ANALISE_MANUAL = 'Requer Análise Manual'   # Tipo que o GuardIA não sabe classificar


class NivelDeRisco(StrEnum):
    """Nível de risco de um tipo de dado pessoal, usado na classificação LGPD."""
    CRITICO = 'Crítico'                # O risco mais grave: o dado sozinho expõe a pessoa
    ALTO = 'Alto'                      # Risco alto
    MEDIO = 'Médio'                    # Risco médio
    BAIXO_OU_MEDIO = 'Baixo/Médio'     # Risco entre baixo e médio
    DESCONHECIDO = 'Desconhecido'      # Tipo que o GuardIA não sabe classificar


class SituacaoDeConformidade(StrEnum):
    """Situação de um dado pessoal perante a LGPD, equações (2), (3) e (4) do artigo."""
    CONFORME = 'Conforme'              # O dado não foi detectado ou está protegido
    ATENCAO = 'Atenção'                # O dado foi detectado, não está protegido, mas não está exposto
    NAO_CONFORME = 'Não conforme'      # O dado foi detectado, não está protegido e está exposto


class FaixaDeRisco(StrEnum):
    """Faixa do score de risco R de uma tabela."""
    BAIXO = 'baixo'      # R < 10
    MEDIO = 'médio'      # 10 <= R < 30
    ALTO = 'alto'        # R >= 30


class ModoDeAnonimizacao(StrEnum):
    """Como os dados pessoais são tratados na cópia do banco."""
    MASCARAR = 'mascarar'        # Censura: o valor é trocado por '*'
    SINTETICO = 'sintetico'      # O valor é trocado por um dado falso e coerente


class DependenciaDaSequencia(StrEnum):
    """Como uma sequence está ligada a uma coluna (coluna deptype da tabela pg_depend do PostgreSQL)."""
    PERTENCE_A_UMA_COLUNA = 'a'          # Código 'a' (auto): sequence com OWNED BY, apagada junto com a coluna
    CRIADA_PELA_COLUNA_IDENTITY = 'i'    # Código 'i' (internal): sequence criada pelo próprio PostgreSQL para a coluna IDENTITY


class OpcaoDoMenu(StrEnum):
    """Opções do menu do modo interativo (main.py): o número que o usuário digita."""
    GERAR_RELATORIO = '1'            # Gera só o relatório de riscos
    GERAR_COPIA_CENSURADA = '2'      # Gera a cópia do banco com os dados censurados
    GERAR_COPIA_SINTETICA = '3'      # Gera a cópia do banco com dados sintéticos
    SAIR = '4'                       # Encerra o programa
