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

## Revisão técnica em aberto

Quando um ensaio CFE tem um ensaio EL na mesma amostra, o resumo do servidor usa o liant externo desse EL. O valor próprio do CFE deixa de aparecer no resumo. Sem EL associado, e com temperatura de prélèvement, o resumo usa o liant do próprio CFE e a temperatura. Esta lógica não foi alterada e fica para validação técnica específica antes de qualquer mudança.

## O que esta fase não faz

Não há limpeza da Beta. Não há criação nem esvaziamento da futura base de produção. O motor predefinido continua SQLite. A base `ralab5_beta` permanece sem tabelas de negócio.
