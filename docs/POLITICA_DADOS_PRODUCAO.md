# Política de dados para a futura produção

Este documento prepara a migração futura para a nuvem. Não apaga dados da Beta, não cria a base de produção e não inicia deployment.

Os ensaios, as folhas, as medições e os resultados hoje presentes na Beta são dados de desenvolvimento. A igualdade PostgreSQL/SQLite prova que o programa grava e resume os mesmos valores. Não prova que esses valores sejam reais, nem que cumpram uma norma.

## O que a futura produção conserva

- Affaires, demandes e os outros dados operacionais reais e aprovados.
- Equipamentos, metrologia, QSSE, utilizadores, organização e referenciais validados.
- Catálogos, modelos, fórmulas e parâmetros de referência.
- A integridade de todas as relações entre esses registos.

## O que a futura produção não herda automaticamente

Os ensaios, as medições e os resultados de desenvolvimento ficam de fora da base inicial de produção. As campanhas e as intervenções são avaliadas uma a uma, porque podem misturar trabalho real e registos de teste.

As 79 relações históricas sem pai permanecem na Beta. A sua preservação nesta fase não decide o seu destino na produção.

## Resultados históricos

Um resultado medido e o resultado calculado que foi gravado com ele devem conservar o valor da altura, mesmo que a fórmula, o coeficiente ou o arredondamento mudem depois.

A auditoria da fase 8B mostra que esta regra ainda não está garantida em todo o RaLab5. A consulta de uma folha ou de um PMT não reescreve o JSON gravado. Uma folha com relatório « Validé technique », « Émis » ou « Refusé » recusa uma gravação normal. A repetição do mesmo ficheiro DE não substitui a folha já criada. Em sentido contrário, a consulta de um ensaio de laboratório reescreve as colunas de resumo com a fórmula atual, e a reimportação PMT com o mesmo nome de ficheiro substitui medições e resultados. Não existe uma tabela de versões de fórmula.

Enquanto esta regra não estiver fechada, a futura produção não deve recalcular ensaios antigos para os « atualizar ». A proposta é guardar o resumo no momento da gravação explícita e só o voltar a calcular por uma ação identificada, sem alterar os resultados já validados.

## Revisão técnica em aberto

Quando um ensaio CFE tem um ensaio EL na mesma amostra, o resumo do servidor usa o liant externo desse EL. O valor próprio do CFE deixa de aparecer no resumo. Sem EL associado, e com temperatura de prélèvement, o resumo usa o liant do próprio CFE e a temperatura. Esta lógica não foi alterada e fica para validação técnica específica antes de qualquer mudança.

## O que esta fase não faz

Não há limpeza da Beta. Não há criação nem esvaziamento da futura base de produção. O motor predefinido continua SQLite. A base `ralab5_beta` permanece sem tabelas de negócio.
