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

Os estudos ALIZÉ e as referências Excel importadas ficam por confirmar antes de qualquer destino de produção. Não foram classificados como dados reais aprovados. A futura produção não os transporta automaticamente.

Exceção já designada, sem mecanismo de cópia nesta fase: a affaire `2026-RA-076` e o grafo ligado a ela na Beta. O inventário e as regras de cópia seletiva estão em `docs/PREPARACAO_DEPLOYMENT_OVHCLOUD.md`, secção 4. Esta exceção não abre os outros estudos ALIZÉ.

As missões G3 existentes também ficam por confirmar. Não foram classificadas como estudos reais aprovados e não serão transportadas automaticamente para a produção.

Os relatórios, as notas técnicas e os livrables gerados a partir destes ensaios e estudos ficam na mesma classificação. A futura produção não os herda automaticamente.

Os indicadores atuais misturam estes ensaios de desenvolvimento com affaires e demandes operacionais. A interpretação mantém-se durante a migração. Na futura produção, as mesmas contagens devem responder zero quando as tabelas de ensaios começarem vazias, sem herdar automaticamente os resultados de desenvolvimento.

## Resultados históricos

Um resultado medido e o resultado calculado que foi gravado com ele devem conservar o valor da altura, mesmo que a fórmula, o coeficiente ou o arredondamento mudem depois.

A fase 8C separou a consulta da gravação. `GET /api/essais` e `GET /api/essais/{uid}` deixam de reescrever `resultats`, `resultat_principal`, `resultat_unite` e `resultat_label`. Se o resumo gravado existe, a resposta devolve esse valor. Se não existe, o resumo é calculado só para a resposta e não é gravado.

Uma reimportação PMT ou DE de um resultado em « Validé technique », « Émis » ou « Refusé » não o substitui. Se o Excel for diferente, a API responde 409 e os dados ficam como estavam. Um resultado ainda editável, como « Importé », continua a poder ser atualizado pela importação PMT. Não existe uma tabela de versões de fórmula.

A abertura de PL, PLD, FWD, DF, DE e PMT mostra o resumo gravado. Guardar sem alterar medições ou parâmetros não escreve de novo. Alterar uma medição de um rascunho continua a usar o calculador da própria folha. A sincronização de uma intervenção não recalcula um resumo já guardado e não altera um resultado protegido. A importação SC segue a mesma proteção: o mesmo ficheiro não cria outro registo e um ficheiro diferente não substitui uma folha protegida. A futura produção não deve percorrer os ensaios antigos para os atualizar. O recálculo fica reservado a uma edição efetiva de um resultado ainda editável, ou a uma correção pelo estado « Correction demandée ».

## Revisão técnica em aberto

Quando um ensaio CFE tem um ensaio EL na mesma amostra, o resumo do servidor usa o liant externo desse EL. O valor próprio do CFE deixa de aparecer no resumo. Sem EL associado, e com temperatura de prélèvement, o resumo usa o liant do próprio CFE e a temperatura. Esta lógica não foi alterada e fica para validação técnica específica antes de qualquer mudança.

## Três instalações

O RaLab5 original continua em SQLite, na pasta irmã, e não recebe esta preparação.

A RaLab5 Beta corre em PostgreSQL na base local `ralab5_beta`. Essa base contém o trabalho de desenvolvimento, incluindo ensaios e medições.

A produção futura corre em PostgreSQL na base `ralab5`, no servidor. Recebe a estrutura, os referenciais de instalação e, mais tarde, só os dados operacionais aprovados. A exclusão abaixo mantém-se.

## O que esta fase não faz

Não há limpeza da Beta. Não há criação da base de produção no servidor. Os ensaios, as medições, os resultados de desenvolvimento, as campanhas e intervenções por avaliar, os estudos ALIZÉ, as missões G3 e os relatórios gerados a partir desses dados continuam fora da base inicial de produção.
