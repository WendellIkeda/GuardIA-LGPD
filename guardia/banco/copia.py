"""
Análise e cópia anonimizada de um banco PostgreSQL.

Fluxo:
  1. analisar_banco(): lê o schema e uma amostra de cada tabela (somente leitura) e
     detecta as colunas e os textos livres com dados pessoais.
  2. gerar_copia(): cria um banco novo no mesmo servidor com a MESMA estrutura
     (sequences, tabelas, PK, FK, UNIQUE, CHECK e índices com os mesmos nomes) e
     copia os dados em lotes, censurados ou sintéticos. O dado real é transformado
     em memória antes de ser gravado: ele nunca é escrito no banco de destino.
     No fim, as sequences continuam do ponto em que estavam na origem, e cada tabela
     é conferida: a cópia precisa ter o mesmo número de linhas da origem.

Se a cópia falhar no meio, ou a conferência der diferença, o banco de destino criado é apagado.
"""
from collections import Counter # Importa o Counter, um dicionário que conta quantas vezes cada coisa aparece

from sqlalchemy import MetaData, String, UniqueConstraint, create_engine, func, select, text # Importa as peças do SQLAlchemy usadas para ler a estrutura do banco, conectar, contar, ler e rodar comandos SQL

from guardia.anonimizacao import anonimizar_registro # Importa a função que anonimiza uma linha da tabela
from guardia.anonimizacao import anonimizar_texto # Importa a função que anonimiza os dados pessoais dentro de um texto
from guardia.banco.conexao import apagar_banco # Importa a função que apaga um banco
from guardia.banco.conexao import criar_banco_de_copia # Importa a função que cria o banco de cópia vazio
from guardia.banco.conexao import ocultar_senha_da_url # Importa a função que esconde a senha da URL
from guardia.classificacao import calcular_faixa_de_risco # Importa a função que diz a faixa do score (baixo, médio ou alto)
from guardia.classificacao import calcular_score_de_risco # Importa a função que calcula o score de risco de uma tabela
from guardia.classificacao import priorizar_tabelas # Importa a função que marca as tabelas prioritárias
from guardia.deteccao import classificar_coluna # Importa a função que detecta o tipo de dado pessoal de uma coluna
from guardia.deteccao import escanear_texto # Importa a função que acha dados pessoais dentro de um texto
from guardia.deteccao import identificar_dado_sensivel # Importa a função que avisa sobre possível dado sensível pelo nome da coluna
from guardia.enumeracoes import DependenciaDaSequencia # Importa o enum com os jeitos de uma sequence estar ligada a uma coluna
from guardia.enumeracoes import ModoDeAnonimizacao # Importa o enum com os modos de anonimização
from guardia.enumeracoes import TipoDeDadoPessoal # Importa o enum com os tipos de dado pessoal
from guardia.excecoes import CopiaIncompleta # Importa o erro lançado quando a cópia fica incompleta
from guardia.excecoes import ModoInvalido # Importa o erro lançado quando o modo é inválido
from guardia.modelos import AnaliseDaTabela # Importa a classe que guarda a análise de uma tabela
from guardia.modelos import AnaliseDoBanco # Importa a classe que guarda a análise do banco inteiro
from guardia.modelos import ResultadoDaCopia # Importa a classe que guarda o resultado da cópia
from guardia.substituidor import Substituidor # Importa a classe que gera os valores sintéticos


TAMANHO_DA_AMOSTRA = 1000 # Quantidade máxima de linhas de cada tabela usadas na detecção

# Comando SQL que lista as sequences do banco, com a configuração, o valor atual e a coluna dona de cada uma.
# Os códigos 'a' e 'i' do deptype estão explicados no enum DependenciaDaSequencia
_SQL_DAS_SEQUENCIAS = text("""
                          SELECT s.sequencename    AS nome,
                                 s.data_type::TEXT AS tipo,
                                 s.start_value,
                                 s.min_value,
                                 s.max_value,
                                 s.increment_by,
                                 s.cycle,
                                 s.cache_size,
                                 s.last_value,
                                 d.deptype,
                                 tab.relname       AS tabela,
                                 att.attname       AS coluna
                            FROM pg_sequences s
                            JOIN pg_namespace n ON n.nspname = s.schemaname
                            JOIN pg_class seq ON seq.relname = s.sequencename AND seq.relnamespace = n.oid
                       LEFT JOIN pg_depend d ON d.objid = seq.oid
                             AND d.classid = 'pg_class'::REGCLASS
                             AND d.deptype IN ('a', 'i')
                       LEFT JOIN pg_class tab ON tab.oid = d.refobjid
                       LEFT JOIN pg_attribute att ON att.attrelid = d.refobjid AND att.attnum = d.refobjsubid
                           WHERE s.schemaname = CURRENT_SCHEMA()
                        ORDER BY s.sequencename
                       """)

# Comando SQL que lista as views, functions, triggers e tipos compostos do banco, que a cópia não leva
_SQL_DOS_OBJETOS_NAO_COPIADOS = text("""
                         SELECT 'view' AS tipo, c.relname AS nome
                           FROM pg_class c
                           JOIN pg_namespace n ON n.oid = c.relnamespace
                          WHERE n.nspname = CURRENT_SCHEMA()
                            AND c.relkind IN ('v', 'm')

                          UNION ALL

                         SELECT 'function', p.proname
                           FROM pg_proc p
                           JOIN pg_namespace n ON n.oid = p.pronamespace
                          WHERE n.nspname = CURRENT_SCHEMA()

                          UNION ALL

                         SELECT 'trigger', t.tgname
                           FROM pg_trigger t
                           JOIN pg_class c ON c.oid = t.tgrelid
                           JOIN pg_namespace n ON n.oid = c.relnamespace
                          WHERE n.nspname = CURRENT_SCHEMA()
                            AND NOT t.tgisinternal

                          UNION ALL

                         SELECT 'tipo composto', t.typname
                           FROM pg_type t
                           JOIN pg_class c ON c.oid = t.typrelid
                           JOIN pg_namespace n ON n.oid = t.typnamespace
                          WHERE n.nspname = CURRENT_SCHEMA()
                            AND c.relkind = 'c'
                         """)

TAMANHO_DO_LOTE = 5000 # Quantidade de linhas lidas e gravadas de cada vez


def analisar_banco(engine_de_origem, url_para_exibicao=''):
    """
    Analisa todas as tabelas do schema padrão em modo somente leitura: detecta as colunas e os textos livres
    com dados pessoais, calcula o score de risco de cada tabela e marca as prioritárias.

    Retorna:
        AnaliseDoBanco: a análise de todas as tabelas, junto com a estrutura do banco e as sequences,
        usadas para gerar a cópia.
    """
    metadata = MetaData() # Cria o objeto que vai guardar a estrutura do banco
    metadata.reflect(bind=engine_de_origem) # Lê do banco a estrutura de todas as tabelas
    analises_das_tabelas = [] # Lista que vai guardar a análise de cada tabela

    with engine_de_origem.connect() as conexao_de_origem: # Abre a conexão com o banco; ela é fechada sozinha no fim do bloco
        amostras = {} # Dicionário que vai guardar a amostra de cada tabela

        for tabela in metadata.sorted_tables: # Passa por cada tabela do banco
            total_de_linhas = conexao_de_origem.execute(select(func.count()).select_from(tabela)).scalar() # Conta quantas linhas a tabela tem
            amostra = conexao_de_origem.execute(select(tabela).limit(TAMANHO_DA_AMOSTRA)).mappings().all() # Lê até 1000 linhas da tabela
            amostras[tabela.name] = amostra # Guarda a amostra, para usar depois na busca nos textos

            colunas = {} # Dicionário que vai guardar as colunas com dado pessoal e o DadoPessoalDaColuna de cada uma

            for coluna in tabela.columns: # Passa por cada coluna da tabela
                achado = classificar_coluna(coluna.name, [linha[coluna.name] for linha in amostra]) # Detecta se a coluna tem dado pessoal, olhando os valores da amostra
                if achado: # Se foi detectado um dado pessoal
                    colunas[coluna.name] = achado # Guarda a coluna com o dado pessoal detectado nela

            chaves = _identificar_colunas_de_chave(tabela, metadata) # Descobre as colunas de chave da tabela
            colunas_de_texto = [ # Monta a lista das colunas de texto livre
                coluna.name for coluna in tabela.columns # Passa por cada coluna da tabela
                if isinstance(coluna.type, String) and coluna.name not in colunas and coluna.name not in chaves # Fica com as colunas de texto que não têm tipo detectado e não são chave
            ]

            avisos = [(coluna.name, categoria) for coluna in tabela.columns # Monta a lista de avisos com a coluna e a categoria de dado sensível
                      if coluna.name not in colunas and (categoria := identificar_dado_sensivel(coluna.name))] # Só das colunas sem tipo detectado cujo nome sugere dado sensível

            analises_das_tabelas.append(AnaliseDaTabela( # Guarda a análise da tabela
                nome=tabela.name, total_de_linhas=total_de_linhas, total_de_colunas=len(tabela.columns), # Nome da tabela, quantidade de linhas e de colunas
                colunas=colunas, colunas_de_texto_livre=colunas_de_texto, dados_encontrados_nos_textos={}, # Colunas com dado pessoal, colunas de texto livre e o resultado da busca nos textos, ainda vazio
                avisos=avisos, forcar_sintetico={coluna: chaves[coluna] for coluna in colunas if coluna in chaves}, # Avisos e as colunas com dado pessoal que são chave, com o motivo
            ))

        # Pré-passada: todos os nomes de pessoas, para achá-los também dentro dos textos
        nomes_de_pessoas = set() # Conjunto (grupo sem repetição) que vai guardar os nomes de pessoas
        for analise_da_tabela in analises_das_tabelas: # Passa pela análise de cada tabela
            tabela = metadata.tables[analise_da_tabela.nome] # Pega a tabela na estrutura do banco

            for coluna, achado in analise_da_tabela.colunas.items(): # Passa por cada coluna com dado pessoal
                if achado.tipo == TipoDeDadoPessoal.NOME: # Confere se a coluna é de nome de pessoa
                    valores = conexao_de_origem.execute(select(tabela.c[coluna]).distinct()).scalars() # Lê todos os nomes diferentes da coluna
                    nomes_de_pessoas.update(str(valor).strip() for valor in valores if valor) # Guarda os nomes preenchidos, sem espaços nas pontas

        for analise_da_tabela in analises_das_tabelas: # Passa pela análise de cada tabela
            for coluna in analise_da_tabela.colunas_de_texto_livre: # Passa por cada coluna de texto livre
                tipos = Counter(trecho.tipo for linha in amostras[analise_da_tabela.nome] for trecho in escanear_texto(linha[coluna], nomes_de_pessoas))

                if tipos: # Confere se algum dado pessoal foi achado nos textos
                    analise_da_tabela.dados_encontrados_nos_textos[coluna] = tipos # Guarda a contagem na análise da tabela

        sequencias = conexao_de_origem.execute(_SQL_DAS_SEQUENCIAS).mappings().all() # Lê as sequences do banco
        objetos_nao_copiados = [tuple(linha_do_resultado) for linha_do_resultado in conexao_de_origem.execute(_SQL_DOS_OBJETOS_NAO_COPIADOS)] # Lê os objetos que a cópia não leva

    # Score de risco, equação (8), e priorização R > μ + σ
    for analise_da_tabela in analises_das_tabelas: # Passa pela análise de cada tabela
        campos = [[achado.tipo] for achado in analise_da_tabela.colunas.values()] # Monta a lista de tipos de cada coluna com dado pessoal
        campos += [list(tipos) for tipos in analise_da_tabela.dados_encontrados_nos_textos.values()] # Acrescenta os tipos achados em cada coluna de texto livre
        analise_da_tabela.score_de_risco = calcular_score_de_risco(campos, analise_da_tabela.total_de_colunas) # Calcula o score de risco da tabela
        analise_da_tabela.faixa_de_risco = calcular_faixa_de_risco(analise_da_tabela.score_de_risco) # Descobre a faixa do score

    score_por_tabela = {analise_da_tabela.nome: analise_da_tabela.score_de_risco for analise_da_tabela in analises_das_tabelas} # Passa pela análise de cada tabela
    prioridade_por_tabela = priorizar_tabelas(score_por_tabela) # Descobre quais tabelas são prioritárias

    for analise_da_tabela in analises_das_tabelas: # Passa pela análise de cada tabela
        analise_da_tabela.prioritaria = prioridade_por_tabela[analise_da_tabela.nome] # Guarda se a tabela é prioritária

    return AnaliseDoBanco(url=url_para_exibicao, tabelas=analises_das_tabelas, nomes_conhecidos=nomes_de_pessoas, # Devolve a análise do banco: URL, análise das tabelas e nomes de pessoas
                          objetos_nao_copiados=objetos_nao_copiados, metadata=metadata, sequencias=list(sequencias)) # Objetos não copiados, estrutura do banco e sequences


def _identificar_colunas_de_chave(tabela, metadata):
    """
    Identifica as colunas de chave da tabela: as que estão em PK, FK, UNIQUE ou índice único, e as que
    são referenciadas por uma FK de outra tabela.

    Retorna:
        dict[str, str]: cada coluna de chave e o motivo de ela ser chave.
    """
    chaves = {} # Dicionário que vai guardar cada coluna de chave e o motivo
    for coluna in tabela.primary_key.columns: # Passa pelas colunas da chave primária
        chaves[coluna.name] = 'PRIMARY KEY' # Guarda a coluna com o motivo "PRIMARY KEY"

    for constraint in tabela.constraints: # Passa pelas constraints da tabela
        if isinstance(constraint, UniqueConstraint): # Confere se a constraint é do tipo UNIQUE
            for coluna in constraint.columns: # Passa pelas colunas dessa constraint
                chaves.setdefault(coluna.name, 'UNIQUE') # Guarda a coluna com o motivo "UNIQUE", se ela ainda não estiver guardada

    for indice in tabela.indexes: # Passa pelos índices da tabela
        if indice.unique: # Confere se o índice não aceita valores repetidos
            for coluna in indice.columns: # Passa pelas colunas desse índice
                chaves.setdefault(coluna.name, 'UNIQUE INDEX') # Guarda a coluna com o motivo "UNIQUE INDEX", se ela ainda não estiver guardada

    for chave_estrangeira in tabela.foreign_keys: # Passa pelas chaves estrangeiras da tabela
        chaves.setdefault(chave_estrangeira.parent.name, 'FOREIGN KEY') # Guarda a coluna com o motivo "FOREIGN KEY", se ela ainda não estiver guardada

    for outra_tabela in metadata.tables.values(): # Passa por todas as tabelas do banco
        for chave_estrangeira in outra_tabela.foreign_keys: # Passa pelas chaves estrangeiras de cada uma
            if chave_estrangeira.column.table is tabela: # Confere se a chave estrangeira aponta para a tabela que está sendo analisada
                chaves.setdefault(chave_estrangeira.column.name, f'referenciada por {outra_tabela.name}') # Guarda a coluna apontada, com o nome da tabela que aponta para ela

    return chaves # Devolve as colunas de chave e os motivos


def gerar_copia(engine_de_origem, url_de_origem, analise_do_banco, modo, nome_do_destino, sobrescrever=False, semente=None, ao_progredir=print):
    """
    Gera a cópia anonimizada: cria o banco nome_do_destino com a mesma estrutura da origem e copia os dados
    em lotes, censurados ou sintéticos, conforme o modo. No fim, confere se cada tabela ficou com o mesmo
    número de linhas da origem. Se algo der errado, apaga o banco de cópia, para nada ficar pela metade.

    Retorna:
        ResultadoDaCopia: o endereço da cópia, o modo e quantas linhas foram copiadas e quantos valores
        foram alterados em cada tabela.
    """
    # Aceita o texto ('mascarar' ou 'sintetico', que vem da CLI e da IA) ou o próprio enum
    try:
        modo = ModoDeAnonimizacao(modo) # Converte o modo no enum ModoDeAnonimizacao

    except ValueError: # Se o modo não é um dos modos válidos
        raise ModoInvalido(modo) from None # Lança o erro de modo inválido, sem mostrar o erro técnico

    url_de_destino = criar_banco_de_copia(url_de_origem, nome_do_destino, sobrescrever) # Cria o banco de cópia vazio e pega a URL dele
    engine_de_destino = create_engine(url_de_destino) # Prepara a conexão com o banco de cópia
    substituidor = Substituidor(semente) # Cria o gerador de valores sintéticos
    resultado = ResultadoDaCopia(destino=ocultar_senha_da_url(url_de_destino), modo=modo) # Começa o resultado da cópia, com a URL sem senha e o modo
    analises_por_nome = {analise_da_tabela.nome: analise_da_tabela for analise_da_tabela in analise_do_banco.tabelas} # Passa pela análise de cada tabela

    try:
        _criar_estrutura_do_banco(engine_de_destino, analise_do_banco) # Cria na cópia as sequences, as tabelas e as constraints
        with engine_de_origem.connect() as conexao_de_origem: # Abre a conexão com o banco original; ela é fechada sozinha no fim do bloco
            for tabela in analise_do_banco.metadata.sorted_tables: # Passa por cada tabela, na ordem certa para as chaves estrangeiras
                analise_da_tabela = analises_por_nome[tabela.name] # Pega a análise da tabela
                tipos = {coluna: achado.tipo for coluna, achado in analise_da_tabela.colunas.items()} # Monta o dicionário com o tipo de dado de cada coluna
                alteracoes = Counter() # Contador de valores trocados em cada coluna
                linhas_copiadas = 0 # Ainda nenhuma linha foi copiada
                colunas_de_ordenacao = list(tabela.primary_key.columns) or list(tabela.columns) # Ordena pela chave primária ou, se não houver, por todas as colunas
                # Lê a tabela inteira em pedaços (lotes), sem carregar tudo na memória de uma vez
                cursor = conexao_de_origem.execution_options(stream_results=True, yield_per=TAMANHO_DO_LOTE).execute(select(tabela).order_by(*colunas_de_ordenacao)) # Roda a leitura da tabela, já ordenada

                for lote in cursor.mappings().partitions(): # Passa por cada lote de linhas lidas
                    linhas_do_lote = [] # Lista que vai guardar as linhas anonimizadas do lote

                    for linha in lote: # Passa por cada linha do lote
                        linha = dict(linha) # Transforma a linha num dicionário comum (coluna e valor)
                        linha_anonimizada = anonimizar_registro(linha, tipos, modo, substituidor, analise_da_tabela.forcar_sintetico, analise_da_tabela.colunas) # Informa o dado pessoal detectado em cada coluna, usado nos dados sensíveis

                        for coluna in analise_da_tabela.colunas_de_texto_livre: # Passa por cada coluna de texto livre
                            texto_anonimizado, quantidade_de_trechos = anonimizar_texto(linha[coluna], modo, substituidor, analise_do_banco.nomes_conhecidos) # Texto da coluna, modo, substituidor e nomes de pessoas conhecidos
                            linha_anonimizada[coluna] = texto_anonimizado # Guarda o texto anonimizado na linha
                            alteracoes[coluna] += quantidade_de_trechos # Soma os trechos trocados no contador da coluna

                        for coluna in tipos: # Passa por cada coluna com dado pessoal
                            if linha_anonimizada[coluna] != linha[coluna]: # Confere se o valor mudou
                                alteracoes[coluna] += 1 # Soma 1 no contador da coluna

                        for coluna in list(tipos) + analise_da_tabela.colunas_de_texto_livre: # Passa por todas as colunas que podem ter mudado
                            linha_anonimizada[coluna] = _cortar_no_tamanho_da_coluna(linha_anonimizada[coluna], # Corta o valor novo, se ele passar do tamanho da coluna
                                                                                     tabela.c[coluna]) # Informa a coluna, para saber o tamanho máximo

                        linhas_do_lote.append(linha_anonimizada) # Guarda a linha anonimizada no lote

                    with engine_de_destino.begin() as conexao_de_destino: # Abre uma transação na cópia; ela é gravada sozinha no fim do bloco
                        conexao_de_destino.execute(tabela.insert(), linhas_do_lote) # Grava todas as linhas do lote na cópia

                    linhas_copiadas += len(linhas_do_lote) # Soma as linhas do lote no total copiado

                resultado.linhas_copiadas[tabela.name] = linhas_copiadas # Guarda no resultado quantas linhas da tabela foram copiadas
                resultado.alteracoes[tabela.name] = alteracoes # Guarda no resultado quantos valores foram trocados em cada coluna
                ao_progredir(f'   {tabela.name}: {linhas_copiadas} linhas copiadas') # Mostra o progresso da cópia

        _ajustar_sequencias(engine_de_destino, analise_do_banco) # Faz as sequences da cópia continuarem do ponto da origem

        with engine_de_destino.connect() as conexao_de_destino: # Abre a conexão com a cópia; ela é fechada sozinha no fim do bloco
            for tabela in analise_do_banco.metadata.sorted_tables: # Passa por cada tabela da cópia
                linhas_no_destino = conexao_de_destino.execute(select(func.count()).select_from(tabela)).scalar() # Conta quantas linhas a tabela tem na cópia
                if linhas_no_destino != resultado.linhas_copiadas[tabela.name]: # Confere se a contagem é diferente do que foi copiado
                    raise CopiaIncompleta(tabela.name, resultado.linhas_copiadas[tabela.name], linhas_no_destino) # Lança o erro de cópia incompleta

    except Exception: # Se deu qualquer erro durante a cópia
        engine_de_destino.dispose() # Fecha as conexões com a cópia
        apagar_banco(url_de_origem, nome_do_destino) # Apaga a cópia, para nada ficar pela metade
        raise # Lança o erro de novo, para quem chamou saber que deu errado

    finally:
        substituidor.descartar_dicionario()  # Sem o dicionário, não há como voltar ao dado real
        engine_de_destino.dispose() # Fecha as conexões com a cópia

    return resultado # Devolve o resultado da cópia


def _criar_estrutura_do_banco(engine_de_destino, analise_do_banco):
    """
    Cria a estrutura do banco na cópia, nesta ordem: as sequences, as tabelas (com PK, FK, UNIQUE, CHECK
    e índices) e, por último, a ligação de cada sequence com a sua coluna (OWNED BY).
    """
    with engine_de_destino.begin() as conexao_de_destino: # Abre uma transação na cópia; ela é gravada sozinha no fim do bloco
        colocar_entre_aspas = conexao_de_destino.dialect.identifier_preparer.quote # Pega a função que coloca o nome entre aspas, quando o PostgreSQL precisa
        for sequencia in analise_do_banco.sequencias: # Passa por cada sequence do banco original
            if sequencia['deptype'] == DependenciaDaSequencia.CRIADA_PELA_COLUNA_IDENTITY: # Confere se a sequence é de uma coluna IDENTITY
                continue  # Sequence de coluna IDENTITY: criada com a tabela

            conexao_de_destino.execute(text( # Cria a sequence na cópia
                f"CREATE SEQUENCE {colocar_entre_aspas(sequencia['nome'])} AS {sequencia['tipo']}" # Nome e tipo da sequence
                f" START WITH {sequencia['start_value']} INCREMENT BY {sequencia['increment_by']}" # Valor inicial e de quanto em quanto ela anda
                f" MINVALUE {sequencia['min_value']} MAXVALUE {sequencia['max_value']}" # Menor e maior valor que ela aceita
                f" CACHE {sequencia['cache_size']} {'CYCLE' if sequencia['cycle'] else 'NO CYCLE'}" # Quantos valores ela reserva e se volta ao início quando chega no máximo
            ))

    # Sem isto o SQLAlchemy cria a coluna como SERIAL (com uma sequence nova "tabela_coluna_seq")
    # em vez de manter o DEFAULT NEXTVAL('sequence_original') da origem.
    for tabela in analise_do_banco.metadata.tables.values(): # Passa por cada tabela da estrutura do banco
        for coluna in tabela.columns: # Passa por cada coluna da tabela
            if coluna.server_default is not None and 'nextval(' in str(coluna.server_default.arg): # Confere se o valor padrão da coluna vem de uma sequence
                coluna.autoincrement = False # Avisa o SQLAlchemy para não criar uma sequence nova para essa coluna

    analise_do_banco.metadata.create_all(engine_de_destino) # Cria na cópia todas as tabelas, com chaves, constraints e índices por meio da Lib do SQLAlchemy

    with engine_de_destino.begin() as conexao_de_destino: # Abre uma transação na cópia; ela é gravada sozinha no fim do bloco
        colocar_entre_aspas = conexao_de_destino.dialect.identifier_preparer.quote # Pega a função que coloca o nome entre aspas, quando o PostgreSQL precisa
        for sequencia in analise_do_banco.sequencias: # Passa por cada sequence do banco original
            if sequencia['deptype'] == DependenciaDaSequencia.PERTENCE_A_UMA_COLUNA: # Confere se a sequence pertence a uma coluna
                nome_da_sequencia = colocar_entre_aspas(sequencia['nome']) # Prepara o nome da sequence para o comando SQL
                nome_da_tabela = colocar_entre_aspas(sequencia['tabela']) # Prepara o nome da tabela para o comando SQL
                nome_da_coluna = colocar_entre_aspas(sequencia['coluna']) # Prepara o nome da coluna para o comando SQL
                conexao_de_destino.execute(text(f'ALTER SEQUENCE {nome_da_sequencia} OWNED BY {nome_da_tabela}.{nome_da_coluna}')) # Comando SQL que diz a qual coluna a sequence pertence


def _ajustar_sequencias(engine_de_destino, analise_do_banco):
    """Ajusta as sequences da cópia para continuarem do ponto em que estão na origem."""
    with engine_de_destino.begin() as conexao_de_destino: # Abre uma transação na cópia; ela é gravada sozinha no fim do bloco
        colocar_entre_aspas = conexao_de_destino.dialect.identifier_preparer.quote # Pega a função que coloca o nome entre aspas, quando o PostgreSQL precisa
        for sequencia in analise_do_banco.sequencias: # Passa por cada sequence do banco original
            if sequencia['deptype'] == DependenciaDaSequencia.CRIADA_PELA_COLUNA_IDENTITY: # Se a sequence é de uma coluna IDENTITY
                comando_sql = text('SELECT SETVAL(PG_GET_SERIAL_SEQUENCE(:tabela, :coluna), :valor, :chamado)') # Comando que acha a sequence pela coluna e muda o valor dela
                parametros = {'tabela': colocar_entre_aspas(sequencia['tabela']), 'coluna': sequencia['coluna']} # Informa a tabela e a coluna da sequence

            else: # Se a sequence tem nome próprio
                comando_sql = text('SELECT SETVAL(CAST(:sequencia AS REGCLASS), :valor, :chamado)') # Comando que muda o valor da sequence pelo nome
                parametros = {'sequencia': colocar_entre_aspas(sequencia['nome'])} # Informa o nome da sequence

            if sequencia['last_value'] is None: # Se a sequence nunca foi usada na origem
                parametros.update(valor=sequencia['start_value'], chamado=False) # Volta ao valor inicial, sem marcá-lo como já usado

            else: # Se a sequence já foi usada na origem
                parametros.update(valor=sequencia['last_value'], chamado=True) # Continua do último valor usado na origem

            conexao_de_destino.execute(comando_sql, parametros) # Roda o comando na cópia


def _cortar_no_tamanho_da_coluna(valor, coluna):
    """
    Corta o valor no tamanho máximo da coluna quando ele é um texto maior do que o VARCHAR(n) dela aceita.

    Retorna:
        str ou o tipo do valor recebido: o texto cortado no tamanho da coluna, ou o próprio valor,
        se ele couber nela ou não for texto.
    """
    tamanho_maximo = getattr(coluna.type, 'length', None) # Pega o tamanho máximo da coluna; se ela não tiver, fica None

    if tamanho_maximo and isinstance(valor, str) and len(valor) > tamanho_maximo: # Confere se o valor é um texto maior do que a coluna aceita
        return valor[:tamanho_maximo] # Devolve só o começo do texto, no tamanho da coluna

    return valor # Devolve o valor como está
