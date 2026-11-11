# Campanha de navegador — fase 14B

Data: 2026-11-11. Ramo: `beta/0.1.0-postgresql`. A campanha exercitou a aplicação React já existente sobre uma cópia PostgreSQL descartável. Não conclui a migração, não termina folhas, ensaios ou relatórios e não inicia deployment nem transferência de dados de produção.

## 1. Git e ponto de recuperação

O ponto de recuperação da fase 14A, gravado antes desta campanha, é `8b58c21`, etiqueta `beta-postgres-audit-sqlite-2026-11-11`. O commit `79284d8` contém a fase 13 e não contém a 14A. O RaLab5 original permanece em `4e726ec`. Não houve push. As alterações de código da aplicação nesta fase são nulas. Os documentos desta campanha ficam por gravar até haver um pedido explícito de commit.

## 2. Isolamento do ambiente

A sessão usou `RALAB_DB_ENGINE=postgres` e `RALAB_DB_PURPOSE=test`. A base efetiva foi `ralab5_beta_tmp_14b`, criada com `CREATE DATABASE ... WITH TEMPLATE ralab5_beta_test` e proprietário `ralab5_beta`. No momento da cópia, `ralab5_beta_test` não tinha sessões. Durante a campanha, `pg_stat_activity` mostrou sessões apenas em `postgres` e em `ralab5_beta_tmp_14b`. `ralab5_beta` e `ralab5_beta_test` não tiveram sessão da aplicação. `RALAB_ALLOW_DEV_DATABASE` não foi definido. O preflight confirmou que `connect_db()` recusa SQLite com PostgreSQL selecionado. A API escutou em `127.0.0.1:8010` e o Vite em `127.0.0.1:5174`; a configuração do Vite recusa um proxy para a porta 8000. A autenticação foi local, sem palavra-passe, com os utilizadores já presentes na cópia. O armazenamento de constats de metrologia foi apontado para um diretório temporário. O armazenamento documental geral continua apontado para a árvore `storage` da Beta; nenhum ficheiro foi carregado.

## 3. Motor e base confirmados

`GET /api/status` respondeu com estado operacional, versão `0.1.0-beta.1` e autenticação sem palavra-passe. A sessão abriu a cópia temporária. No fecho, sem `RALAB_DB_ENGINE`, `selected_engine()` volta a `sqlite`. As contagens iniciais da cópia coincidiam com `ralab5_beta_test`: 53 affaires, 70 demandes, 60 ensaios, 13 missões G3, 15 utilizadores, 159 tabelas de negócio, 66 itens de metrologia sem modelo e 13 ligações de normas sem documento. `ralab5_beta` tinha zero tabelas de negócio nos schemas `core`, `qsse`, `security` e `reference`.

## 4. Páginas realmente abertas

Foram abertas no navegador, com conteúdo carregado: entrada, dashboard, affaire `2026-RA-023`, demande `2026-SP-D0052`, campagne `2026-SP-C001`, intervention `2026-SP-INT0001`, échantillon `2025-SP-E0121`, folha ID `2025-SP-ID0959`, relatório dessa folha, ferramentas, administração, missão G3 `2025-RA-008-D0054-G0001`, cálculo ALIZÉ `2026-CALC-AL-0001`, qualidade, planeamento, portal do laboratório, DST, estudos, contactos, nivelamento `2026-RST-NI0001`, plano `2026-RST-PI0001`, canevas desse plano, nota técnica `2026-RA-NT0003` e análise QSSE. A primeira abertura da nota apresentou o documento vazio; a abertura seguinte mostrou o título, a referência e o estado « En rédaction ». A API dessa nota respondeu 200. A rota `/g3/notes-techniques/1` procurou a intervenção 1, a API respondeu 404 e a página mostrou « Intervention #1 introuvable ».

## 5. Percursos de criação, edição e consulta

O percurso consultado foi affaire `2026-RA-023`, demande `2026-SP-D0052`, campagne `2026-SP-C001` e intervention `2026-SP-INT0001`. Essa intervenção tem zero ensaios, zero amostras e zero prélèvements. A cadeia histórica consultada à parte foi amostra `2025-SP-E0121`, ensaio ID 959 e o respetivo relatório. As duas cadeias não foram ligadas artificialmente. Na administração foi criado o laboratório `ZZBETA`, região ARS e agência SP, apenas na cópia temporária. O formulário da folha ID foi aberto e anulado: a lista de estados apresentada não inclui « Importé » e uma gravação teria substituído o estado guardado. A linha ficou `Importé`, sem resultado principal, com `updated_at` `2026-04-11 07:04:45` e o mesmo `md5` das medições. O cartão da affaire mostrou o texto « Aucune intervention » ao lado da contagem 27. É uma diferença de apresentação; não houve erro PostgreSQL associado.

## 6. Documentos e fotografias

O relatório ID mostrou os valores guardados: número `2025-SP-ID0959`, affaire `2025-RA-001`, demande `2025-SP-D0102`, amostra `2025-SP-E0121`, material ID-1 e operador registado. Imprimir, exportar PDF, enviar para releitura, validar e preparar correio ficaram visíveis e não foram acionados. Não foi enviado correio. O canevas do plano abriu a paleta de pontos e o `updated_at` do plano 3 permaneceu `2026-04-25T10:00:00`. O fundo topográfico pedido pela página respondeu 404. Não houve carregamento, associação nem descarga de documento ou fotografia. O manifesto de 1012 ficheiros em `storage` ficou igual em tamanho e data.

## 7. Resultados históricos

A folha ID importada foi consultada, o formulário foi aberto e a edição foi anulada. A assinatura do ensaio 959 permaneceu a mesma no fim da campanha. O cálculo ALIZÉ de demonstração está em « Brouillon » e o cálculo fica bloqueado por faltarem espessura, módulo e coeficiente de Poisson da camada, o tráfego CAM e os parâmetros da plataforma. São dados de demonstração incompletos. A carga especial, Gel-Dégel e Talren não foram executados. A missão G3 não tinha livrables; os botões de criação e de geração ficaram visíveis e não foram carregados. A pré-visualização que marca um livrable como gerado não foi chamada.

## 8. Erros PostgreSQL

O registo da API não contém resposta 500, `Traceback`, `OperationalError`, `UndefinedTable` nem abertura SQLite durante a navegação. As respostas 404 observadas são o fundo topográfico em falta e a intervenção 1 inexistente na rota de nota técnica. A análise QSSE mostrou 2138 linhas. O DST mostrou 20 dossiers. Os estudos mostraram 1527 linhas. O planeamento mostrou 287 elementos, 211 em atraso e 18 DST, e o laboratório criado apareceu no filtro.

## 9. Correções implementadas

Nenhuma correção de código foi implementada. A lista de estados da folha, a pré-visualização G3, `ensure_ready` das normas e os importadores históricos permaneceram como estavam. A única reposição feita foi a do ficheiro `security.db` da Beta, depois da suite de testes.

## 10. Testes aprovados e falhados

A suite anterior, dezenove módulos PostgreSQL, terminou com 35 testes aprovados, zero falhas, 41 avisos de depreciação já conhecidos e 37,84 segundos. Corre sobre `ralab5_beta_test`, com reversão das escritas de prova. Quando volta o motor a SQLite, a garantia de schema reescreve `security.db`. O ficheiro foi reposto a partir da cópia anterior à suite e a assinatura coincidiu com o manifesto inicial. Não foi acrescentada uma suite de navegador automatizada. O navegador usado foi o da sessão Cursor.

## 11. Funcionalidades não testadas

Ficaram por abrir os dashboards de técnico e de responsável, o detalhe de uma passação, uma preparação, a página de prélèvements, a ficha de equipamento, o ecrã de competências, o registo de auditorias e a ficha FNC para além do resumo e da análise. Não foi gravada uma medição em rascunho, não foi provocada a recusa de uma folha protegida e não foi carregado documento nem fotografia. Os controlos permanentes de atualização ficaram visíveis e não foram executados: « Mettre à jour DB » de Affaires e de Études, « Importer Excel » do DST e « Actualiser source » da QSSE. Os importadores históricos também não foram executados.

## 12. Integridade das bases e dos ficheiros originais

Depois da suite e da reposição: `ralab5_beta_test` manteve 53 affaires, 70 demandes, 60 ensaios, 13 missões, 15 utilizadores, 20 linhas DST, 1527 estudos, 159 tabelas e zero laboratórios `ZZBETA`. As relações históricas continuam 66 e 13. `ralab5_beta` continua com zero tabelas de negócio. Os ficheiros `*.db` da Beta coincidem com o manifesto inicial. O armazenamento da Beta não mudou. O RaLab5 original continua em `4e726ec` e esta campanha não escreveu nessa árvore. A cópia `ralab5_beta_tmp_14b` foi a única base com o laboratório de prova e foi eliminada no fecho. Os scripts temporários também foram removidos. O diretório de metrologia apontado para a sessão não chegou a ser criado, porque nenhum constat foi gerado.

## 13. Cobertura global

A cobertura é parcial. Há navegação real de listas, fichas, uma criação de laboratório e uma edição anulada, sobre PostgreSQL isolado. Não há cobertura de gravação científica, de documentos, de todos os dashboards nem das sincronizações permanentes. Abrir páginas e passar a suite de API não declara a migração concluída.

## 14. Recomendações para a fase seguinte

Manter Affaires, Études, DST e FNC/QSSE como atualizações permanentes. A adaptação ainda em falta é a importação Excel DST, que continua a recusar PostgreSQL porque escreve `dst.db`. Affaires, Études e a atualização viva QSSE já usam `connect_domain` e podem ser provadas com ficheiros numa cópia temporária. Deixar os importadores Excel de PMT, DE, SC e dos restantes ensaios, e os scripts de migração e importação inicial, como ferramentas históricas: permanecem no repositório, fora do âmbito operacional, sem adaptação e sem eliminação. As ligações ainda visíveis em Ferramentas ficam registadas e não justificam correção nesta fase. Competências, equipamentos, metrologia, utilizadores, laboratórios, campanhas, intervenções, amostras, prélèvements, ensaios e folhas continuam a ser geridos na aplicação. As importações futuras de medições ou de ficheiros de equipamentos esperam pela arquitetura definitiva. A fase seguinte pode fechar os ecrãs ainda não abertos e a gravação controlada de uma medição em rascunho. Não iniciar deployment, não criar a base de produção e não transferir dados reais.

## Classificação pedida durante a campanha

Ferramentas históricas, conservadas e fora do âmbito futuro: importadores Excel de PMT, DE, SC e dos outros ensaios; scripts de migração; importação inicial, incluindo a reinicialização de `security.db`.

Mecanismos permanentes: atualização de Affaires, atualização de Études, atualização DST e atualização FNC/QSSE. A leitura destas áreas foi aberta. A escrita por ficheiro não foi executada. DST Excel é o mecanismo permanente que ainda recusa PostgreSQL.

Dados geridos na aplicação, sem importador novo: competências, equipamentos e metrologia, utilizadores e laboratórios, campanhas e intervenções, amostras, prélèvements e ensaios, folhas e a restante gestão operacional.

Importações futuras de medições ou de ficheiros de equipamentos: ficam por desenvolver quando a arquitetura definitiva estiver definida.

## Correções posteriores — fase 14C

As observações acima permanecem o registo da campanha 14B. A fase 14C, ainda não gravada em commit, corrigiu depois o subtítulo « Aucune intervention », a conservação do estado `Importé`, o pedido 404 da legenda topográfica e a mensagem da rota `/g3/notes-techniques/1`. A importação Excel DST e a aplicação PostgreSQL de Affaires e Études passaram a usar o domínio `reference`. O detalhe está em `docs/RELATORIO_MIGRACAO_BETA.md`, na secção da fase 14C. A primeira abertura vazia do aviso técnico não foi reproduzida e não foi alterada.
