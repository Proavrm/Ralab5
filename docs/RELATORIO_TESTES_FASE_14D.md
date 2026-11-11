# Fase 14D — testes de isolamento e atualizações permanentes

Ramo `beta/0.1.0-postgresql`. Não houve deployment, transferência de produção nem declaração de migração concluída.

## 1. Git e ponto de recuperação

A árvore de trabalho é RaLab5 Beta. O ponto de recuperação da fase 14C, criado antes das alterações desta fase, é o commit `1265b68`, com a etiqueta `beta-postgres-permanentes-2026-11-11`. A mensagem ficou com uma linha `EOF` residual e não foi reescrita. `df6453a` é a fase 14B, não a 14C. O RaLab5 original permanece em `4e726ec`, com as alterações locais que já tinha, e não foi modificado. As alterações da fase 14D estão por gravar.

## 2. Causa da alteração acidental

O teste antigo de segurança pedia que a atualização de Affaires recusasse a substituição integral. A fase 14C passou essa atualização a uma fusão. A chamada, já sem essa recusa, encontrou o Excel operacional mais recente em `storage/references`, fundiu as linhas pela chave de negócio e gravou o resultado em `ralab5_beta_test`. Foram acrescentadas 13 linhas em `reference.affaires`. Essa base foi reposta na fase 14C. A fase 14D impede a repetição do percurso.

## 3. Isolamento

As escritas da suite usam `ralab5_beta_tmp_suite`. As atualizações que precisam de ficar gravadas até ao fim do teste usam `ralab5_beta_tmp_14d`. As duas bases são criadas a partir de `ralab5_beta_test` e eliminadas no fecho da sessão. As comparações SQLite usam uma cópia temporária dos oito ficheiros operacionais. Com a finalidade de teste, uma ligação a `ralab5_beta` ou `ralab5_beta_test`, um ficheiro dentro de `storage` ou de `data`, e um carregamento de referências ou de QSSE sem diretório temporário são recusados antes de alterar esses destinos. A entrada dos testes são livros construídos na sessão, não os Excel operacionais.

## 4. Duas execuções

A suite PostgreSQL foi executada duas vezes seguidas, sem reposição manual entre elas. Cada execução terminou com 52 aprovações e 41 avisos, em 54,46 s e 54,08 s. Não houve falhas.

## 5. Sequências

A verificação das 19163 linhas, das diferenças e das 79 relações históricas está separada da verificação das sequências da base preservada. Esta última lê `ralab5_beta_test` em modo só de leitura e encontrou zero sequências divergentes. Noutro teste, sobre a base descartável, `nextval` seguido de reversão mantém a contagem de `core.audits` e deixa a sequência chamada. Esse avanço não é tratado como corrupção de dados.

## 6. Atualizações permanentes

Sobre `ralab5_beta_tmp_14d`, os pedidos HTTP usados pela interface cobriram Affaires, Études, DST e FNC/QSSE: seleção do ficheiro, pré-visualização de Affaires e Études, atualização, mensagem devolvida, repetição, linha duplicada, ficheiro inválido, conservação de um campo cujo cabeçalho não vinha no ficheiro e conservação de uma linha que o ficheiro não trazia. A repetição não aumentou as contagens. DST atualizou um `N° chrono` existente, inseriu um novo e ignorou a linha sem número. FNC/QSSE, repetido com substituição, manteve um registo do ano 2099. Nenhum destes pedidos abriu SQLite.

## 7. Armazenamento temporário

Os ficheiros carregados ficaram no diretório temporário indicado por `RALAB_REFERENCE_STORAGE` e `RALAB_QSSE_STORAGE`. A comparação de `storage/references` e de `storage/documents/qsse` antes e depois do teste não encontrou alterações. Os oito ficheiros SQLite operacionais mantiveram o mesmo conteúdo.

## 8. Folha ID 959

Um `PUT` com o estado já gravado e sem novas medições devolveu a folha 959 com o mesmo `statut`, o mesmo `updated_at`, as mesmas medições e o mesmo resumo calculado. A mudança de `updated_at` observada na fase 14C não vinha de uma alteração de campo persistente: o pedido antigo gravava a data mesmo quando os valores comparáveis ficavam iguais. Quando nada mudou, o pedido termina sem `UPDATE` e sem sincronizar a atribuição. As fórmulas não foram alteradas.

## 9. Problemas PostgreSQL ainda existentes

A migração global não está concluída. Três efeitos secundários continuam no percurso PostgreSQL: a consulta da caixa de trabalho sincroniza atribuições, a lista de normas prepara o referencial e a pré-visualização G3 marca o livrable. Não foram executados o envio de correio, a carga especial ALIZÉ, Gel-Dégel nem Talren.

## 10. Desenvolvimento pendente

G3, nivelamentos, planos de implantação, folhas de ensaio e relatórios continuam em desenvolvimento e não foram completados. O cartão de auditorias marcado « À connecter » pode permanecer assim. Não existe ensaio em `Brouillon`. Os importadores históricos de PMT, DE, SC e os scripts de carga inicial permanecem como arquivo. As futuras importações de medições não fazem parte desta fase. Estes percursos não são falhas da migração PostgreSQL.

## 11. Integridade final

O motor predefinido, sem `RALAB_DB_ENGINE`, é SQLite. `ralab5_beta` tem zero tabelas de negócio. `ralab5_beta_test` tem 53 affaires RST, 70 demandes, 60 ensaios, 15 utilizadores, 20 DST, 1527 estudos e 877 affaires de referência, no total 19163 linhas, 79 relações históricas e zero sequências divergentes. Não ficaram linhas `ZZ-BETA`. As bases `ralab5_beta_tmp_suite` e `ralab5_beta_tmp_14d` foram eliminadas. O RaLab5 original e os documentos operacionais da Beta permaneceram intactos.

## 12. Próxima etapa

A etapa seguinte é fechar os três efeitos secundários que ainda escrevem durante uma consulta, sem completar os módulos em desenvolvimento e sem iniciar deployment nem transferência de dados de produção.
