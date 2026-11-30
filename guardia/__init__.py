"""
GuardIA-LGPD: auditoria e anonimização de dados pessoais (LGPD).

Cada etapa fica em um arquivo só, com as funções na ordem do fluxo: a função
principal em cima e as funções de apoio dela logo abaixo. As funções que só
servem de apoio dentro do próprio arquivo são privadas (_nome).

As etapas seguem a ordem do artigo:
  1. deteccao.py       encontra os dados pessoais (regra D = F ∨ (W ∧ C))
  2. classificacao.py  classifica o risco e calcula o score de cada tabela
  3. anonimizacao.py   censura ou troca os dados por dados sintéticos
     substituidor.py   a classe que gera os dados sintéticos
  4. avaliacao.py      calcula precisão e revocação da detecção
  5. relatorio.py      monta o relatório em Markdown

banco/conexao.py  acesso ao PostgreSQL: URL, senha, origem só de leitura, criar e apagar banco
banco/copia.py    análise do banco e cópia anonimizada com a mesma estrutura
ferramentas.py    funções chamadas pela IA (descritas no tools.json)

constantes.py     valores fixos usados em mais de um arquivo
utilitarios.py    funções de apoio usadas por mais de um arquivo
enumeracoes.py    as listas fechadas de opções (enums)
excecoes.py       os erros do GuardIA (todos herdam de ErroDoGuardia)
modelos.py        as classes que só guardam dados (dataclasses)
"""
