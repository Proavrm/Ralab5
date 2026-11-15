# RaLab5 Beta — registo de migração

**Documento histórico, não operacional.** RaLab5-Beta exige PostgreSQL. SQLite não é suportado. As notas abaixo descrevem a preparação da cópia Beta e não constituem instruções de arranque.

Identificação: `0.1.0-beta.1`  
Árvore: `C:\Users\marco\OneDrive\Área de Trabalho\Logiciels labo marco\RaLab5-Beta`  
A instalação original não é modificada por este relatório.

## Ficheiro ausente na cópia

Único ficheiro presente na árvore original e ausente na Beta:

`storage/plans/RAL1EC - Copie/5854 - Boissonnet 17 - Implantation battages - 2023.11.02.jpg`

Motivo: o OneDrive não materializou o ficheiro. A leitura do conteúdo falha com `OSError: [Errno 22] Invalid argument`. O tamanho declarado é 4 215 703 bytes.

Existe outro ficheiro com o mesmo nome e o mesmo tamanho declarado:

`storage/plans/2021-RA-002/5854 - Boissonnet 17 - Implantation battages - 2023.11.02.jpg`

O conteúdo desta segunda imagem é idêntico entre a origem e a Beta (SHA-256 `6ec6e7c7c8290ea7f2100a9725e8aca48df532e947b6dc4deabdd6fb37a07c1d`). Não foi possível comparar esse conteúdo com o ficheiro em falta, porque a origem na nuvem não está legível. Não são tratados como o mesmo ficheiro. Nada foi substituído.

## Estado

A migração PostgreSQL não foi iniciada. As bases SQLite da Beta são cópias próprias, não ligações às bases originais.

## Verificação de 10 de novembro de 2026

Contagem fora de `.git`, `.venv`, `node_modules`, `__pycache__`, `.pytest_cache`, `dist` e dos ficheiros `*.db-wal` / `*.db-shm`: origem 7815 ficheiros, Beta 7822. A única ausência continua a ser o JPG acima. A origem desse JPG continua ilegível (`OSError: [Errno 22] Invalid argument`). A imagem homónima em `storage/plans/2021-RA-002/` mantém o SHA-256 `6ec6e7c7c8290ea7f2100a9725e8aca48df532e947b6dc4deabdd6fb37a07c1d` dos dois lados e 4 215 703 bytes. O conteúdo do ficheiro em falta não pôde ser comparado. Nada foi substituído e a instalação original não foi alterada.

Os oito ficheiros a mais na Beta são desta preparação: `.env`, `VERSION`, `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`, `alembic/versions/.gitkeep`, `requirements-postgres.txt` e este relatório.

`requirements.txt`, `requirements-dev.txt` e `package-lock.json` têm o mesmo SHA-256 que a origem. `package.json`, `vite.config.js` e `api_main.py` diferem apenas pela identificação `0.1.0-beta.1` e pelos portos 8010/5174. O ambiente Python da Beta foi recriado em `backend/current_fastapi/.venv` e instalou `requirements.txt`. `node_modules` não foi copiado nem instalado.

As oito bases (`ralab5.db`, `qsse.db`, `security.db`, `affaires.db`, `etudes.db`, `demandes.db`, `dst.db`, `reference_sync.db`) têm o mesmo tamanho que as originais, um único link cada e índices de ficheiro distintos. Não são hard links. Os caminhos por defeito de `security.db`, `affaires.db`, `etudes.db`, `demandes.db`, `dst.db` e `reference_sync.db` são relativos a esta árvore. `RALAB5_DB_PATH` e `RALAB5_QSSE_DB_PATH` são definidos pelo lançador `scripts/start_ralab5_test.ps1` apenas para esse processo.

Git: as duas árvores estão em `4e726ec712392778d9acd6ef6a32ebc603eb21d5`. A origem está em `cursor/setup-dev-environment-582d` com 86 entradas locais. A Beta está em `beta/0.1.0-postgresql` com essas 86 entradas mais 10 ficheiros próprios desta preparação. Nenhuma alteração local da origem falta na Beta. Nada disto está commitado. `.env` está ignorado pelo Git.

Arranque de prova, depois parado: `http://127.0.0.1:8010/api/status` respondeu `{"status":"ok","app":"RaLab4 API","version":"0.1.0-beta.1","frontend_built":false,"auth_mode":"passwordless"}`. A API arranca sem a instalação original. A interface ainda não, porque não há `node_modules` nem `dist`.

Problemas encontrados na verificação anterior e tratados de seguida nesta árvore:

- `scripts/start_ralab5_cloudflare.ps1` deixou de procurar a porta 8000.
- `scripts/configure_ralab5_proxy_auth.ps1` deixou de escrever variáveis de utilizador.
- `_tmp_validate_de_import.py` deixou de apontar para o `storage` original.
- O lançador continua a forçar `RALAB_DOSSIER_MODE=pending` e a retirar as raízes de dossiers do processo.

## Isolamento e preparação PostgreSQL

Os scripts de arranque e de proxy da Beta deixam de usar a porta 8000 e deixam de escrever variáveis de utilizador do Windows. O `.env` da Beta é a configuração própria; o lançador aplica-o só ao processo e impõe `RALAB_DOSSIER_MODE=pending` e as bases dentro desta árvore. O tunnel partilhado em `%USERPROFILE%\.cloudflared` não é lido. Não houve deployment cloud.

PostgreSQL não está instalado nesta máquina e o Docker também não. A configuração preparada usa PostgreSQL 16 nativo no Windows para o desenvolvimento, com as bases `ralab5_beta` e `ralab5_beta_test`, o porto local `54329` quando se usar o compose, e os schemas vazios `core`, `qsse`, `security` e `reference`. A revisão Alembic `0001_beta_schemas` só cria esses schemas. Nenhuma linha SQLite foi transferida e o Alembic não foi executado.

Verificação: `http://127.0.0.1:8010/api/status` e o proxy Vite `http://127.0.0.1:5174/api/status` responderam `version=0.1.0-beta.1`, `frontend_built=true`, `auth_mode=passwordless`. A página em `8010` serve o HTML `RaLab5`. A instalação original em `8000` continuou em `version=0.3.1` e `auth_mode=proxy`. Os pedidos observados no browser foram para `127.0.0.1:5174`, e a API Beta registou esses pedidos em `8010`.

## PostgreSQL 16.15 local

Não existia outra instância PostgreSQL. O serviço Windows `ralab5-beta-pg16` está registado com arranque automático. A ligação local `127.0.0.1:54329` responde. Esta revisão não voltou a registar nem reiniciou o serviço. O cluster da Beta está em `%LOCALAPPDATA%\RaLab5-Beta\postgres\data` e escuta apenas `127.0.0.1:54329`.

Bases `ralab5_beta` (oid 16385) e `ralab5_beta_test` (oid 16386). Utilizador `ralab5_beta`, sem superutilizador e sem permissão para criar bases ou papéis. Credenciais em `backend/current_fastapi/.env.postgres`, ignorado pelo Git.

Alembic `0001_beta_schemas` foi aplicado às duas bases. Cada uma tem os schemas `core`, `qsse`, `security` e `reference`. A única tabela é `public.alembic_version`. Nenhum dado SQLite foi transferido.

Uma ligação sem palavra-passe é recusada. A ligação a `192.168.1.18:54329` não abre. A API Beta voltou a arrancar com SQLite e foi parada depois do teste. O ponto Git `03ee774` e a etiqueta `beta-isolation-2026-11-10` mantêm-se. A origem continua em `4e726ec` com 86 alterações locais.

## Preparação da migração PostgreSQL

Ponto anterior a esta fase: `8df0063`, etiqueta `beta-postgres-ready-2026-11-10`. O inventário só de leitura cobre 222 tabelas nas oito bases. 128 têm linhas. A revisão Alembic `0002_beta_structures` cria as tabelas vazias apenas em `ralab5_beta_test`. A base `ralab5_beta` permanece em `0001_beta_schemas`, sem tabelas de negócio. A transferência SQLite não foi executada. A origem continua em `4e726ec`.

## Revisão da estrutura antes da importação

O schema `qsse` fica com 11 tabelas: as seis do runtime (`qsse_import_runs`, `qsse_records`, `qsse_documents`, `qsse_rex_drafts`, `qsse_analysis_documents`, `qsse_meetings`) e cinco catálogos históricos que têm linhas e diferem de `core` (`agences`, `laboratoires`, `org_regions`, `campaign_type_catalog`, `intervention_type_catalog`). As 63 tabelas LIMS vazias de `qsse.db` não são criadas no PostgreSQL. O ficheiro SQLite permanece intacto e as tabelas operacionais homónimas continuam em `core`.

As 79 referências sem pai ficam nas tabelas `qualite_metrology_check_item` (66) e `qualite_norme_document_familles` (13). Não há chave estrangeira na estrutura inicial. `postgres/post_import_invalid_fks.sql` acrescenta as duas restrições `NOT VALID` só depois da importação. Essa forma não revê as linhas já gravadas e passa a recusar inserções novas. `VALIDATE CONSTRAINT` não deve ser executado.

Contagem PostgreSQL prevista: `core` 129, `qsse` 11, `security` 14, `reference` 5.

## Primeira importação para ralab5_beta_test

A cópia consistente das oito bases SQLite está em `%LOCALAPPDATA%\RaLab5-Beta\sqlite-backups\20261110-234017`. A importação escreveu só em `ralab5_beta_test`: 159 tabelas e 19 163 registos, com o mesmo conteúdo e os mesmos identificadores. As 79 referências sem pai foram conservadas e as duas chaves `NOT VALID` foram criadas depois da carga. A base `ralab5_beta` continua na revisão `0001_beta_schemas`, sem dados de negócio. A origem continua em `4e726ec`. O relatório está em `backend/current_fastapi/postgres/import_report.json`.

## Fase 3 — persistência e módulos transversais

Ponto de recuperação anterior às alterações de código: `5fb121f`, etiqueta `beta-postgres-import-2026-11-10`. O motor predefinido continua a ser SQLite. `RALAB_DB_ENGINE=postgres` exige `RALAB_DB_PURPOSE` e, nesta fase, só aceita `ralab5_beta_test`. `connect_db()` recusa abrir SQLite nesse modo. As escritas de teste foram revertidas. A base `ralab5_beta` continua sem tabelas de negócio. As 79 referências sem pai continuam 66 + 13. Os 29 `employment_levels` coincidem com o SQLite. A origem continua em `4e726ec` com 86 alterações locais.

`tests/test_postgres_domain.py`: 4 testes aprovados. Leituras iguais ao SQLite para utilizadores activos, papéis, regiões, agências, laboratórios, catálogos de campanha e de intervenção, affaires e estudos de referência, e contagem DST. Escritas comprovadas e depois ausentes: presença de utilizador, região `ZZTEST`, notas de laboratório e tipo de campanha `ZZTST`. O repositório legado `demandes` e `competency_repository` não entram nesta prova.

A auditoria documental, só de leitura, está em `backend/current_fastapi/postgres/document_path_audit.json`. Nenhum caminho foi alterado.

## Competências, segurança restante e referenciais

Ponto anterior a esta fase: `41fdf5d`, etiqueta `beta-postgres-transversal-2026-11-11`. O motor predefinido continua SQLite. As provas correram só em `ralab5_beta_test`, com reversão das escritas e reposição das sequências. `tests/test_postgres_domain.py` e `tests/test_postgres_security_reference.py`: 6 testes aprovados.

Competências e o repositório legado de demandes ficaram validados em leitura, criação, alteração e eliminação. A segurança ficou parcialmente validada: falta exercitar a mudança de email. Affaires, estudos, DST e sincronização ficaram parcialmente validados. A substituição integral dessas tabelas está bloqueada no PostgreSQL. A matriz está em `backend/current_fastapi/postgres/matriz_migracao.json`.

O certificado de metrologia em falta é o documento 2 da operação 95, equipamento `RA CV/CA 001`, série 160697, calibração Thuel de 2016-09-08. O nome original é `CE - RA CV_PL 001 - Cale 1mm N°160697 - 080916.PDF`. Não há cópia na Beta nem na árvore original pesquisada. Os outros 47 documentos de metrologia existem localmente. Nada foi alterado.

## Fase 4 — QSSE, qualidade e metrologia

Ponto de recuperação anterior a esta fase: `57906b2`, etiqueta `beta-postgres-referentiels-2026-11-11`. O motor predefinido continua SQLite. As provas correram só em `ralab5_beta_test`. As escritas foram revertidas e as sequências repostas. `tests/test_postgres_qsse_qualite.py` tem 6 testes aprovados. Com os 6 testes PostgreSQL das fases anteriores, o conjunto imediato fica em 12 testes aprovados.

O schema `qsse` serve os registos, a importação, os rascunhos REX, as análises e as reuniões. As 63 tabelas LIMS vazias não foram criadas. A leitura coincide com o SQLite, incluindo 3 435 registos. Uma importação de uma linha, a atualização de um estado e a criação e eliminação de uma reunião foram revertidas. Os mesmos caminhos do frontend foram chamados pela API.

A qualidade e a metrologia leem os 1 076 equipamentos e as tabelas associadas com os mesmos identificadores. Foram criados e revertidos um equipamento, um plano, uma operação, um modelo, uma sessão com resultado, um procedimento e uma NC. A eliminação de um equipamento com sessão continua recusada. O documento 2 da operação 95 permanece, sem ficheiro e sem certificado substituto. Um certificado de teste foi carregado numa pasta temporária, associado à operação criada e revertido na base. Um ficheiro de metrologia já presente foi descarregado a partir de `storage`. As 66 e as 13 referências sem pai não foram modificadas. A aplicação confirmada da reprise histórica de inventário fica bloqueada, porque a sua salvaguarda é uma cópia de ficheiro SQLite.

As consultas `SELECT 1 FROM sqlite_master` passam a consultar `information_schema`. Os parâmetros `:nome` do importador passam a `%(nome)s`. As pesquisas de equipamento, procedimento, norma interna e NC usam `LOWER` nos dois motores. A base `ralab5_beta` não foi usada. A origem não foi alterada.

## Fase 5 — núcleo operacional

Ponto de recuperação anterior a esta fase: `69fc80a`, etiqueta `beta-postgres-qsse-qualite-2026-11-11`. O motor predefinido continua SQLite. As provas correram só em `ralab5_beta_test`. As escritas foram revertidas, as sequências repostas e não ficou nenhum registo `2099-ZZ-9001` nem `ZZ-BETA`. A base `ralab5_beta` continua sem tabelas de negócio. As 79 referências sem pai continuam 66 + 13. As fórmulas científicas não foram executadas.

`tests/test_postgres_operational.py` tem 3 testes aprovados. Com os testes PostgreSQL anteriores, o conjunto imediato fica em 15 testes aprovados.

Affaires RST, contactos, demandes RST, passations e campagnes leem os mesmos identificadores que o SQLite: 53 affaires, 74 contactos, 70 demandes, 7 passations e 16 campagnes. A pesquisa ignora a caixa ASCII. Affaire, demande e campagne foram criadas, alteradas e eliminadas no repositório e pela API. O contacto e a passation foram criados, alterados e eliminados no repositório; pela API foram criados e eliminados. A alteração da passation pela API pede um plano de situação e não foi repetida. Dois documentos de demande foram criados a partir do texto e retirados, sem ficheiro. A preparação e as prestações ficaram ligadas ao PostgreSQL e ainda não foram percorridas.

As três vistas operacionais existem em `core`. `v_affaires_synthese` e `v_demandes_synthese` coincidem com o SQLite. A vista de candidatos do SQLite falha em 2 observações com JSON inválido. A vista PostgreSQL conserva essas linhas e deixa o campo extraído vazio, que é o resultado de `json_extract` quando o texto não é JSON. Essas 2 linhas não foram alteradas.

Intervenções, amostras, prelevamentos, ensaios, folhas, relatórios, estudos G3, ALIZÉ, PMT, os restantes cálculos e o dashboard continuam por adaptar. A migração global não está concluída.

## Fase 6 — contactos, documentos, preparação e intervenções

Ponto de recuperação anterior a esta fase: `cedf3c0`, etiqueta `beta-postgres-operacao-2026-11-11`. O motor predefinido continua SQLite. As provas correram só em `ralab5_beta_test`. As escritas foram revertidas. Não ficou affaire `2099-ZZ-9001` nem intervenção `ZZ-BETA`. A base `ralab5_beta` continua sem tabelas de negócio. As 79 referências sem pai continuam 66 + 13.

`tests/test_postgres_phase6.py` tem 2 testes aprovados. Com os testes PostgreSQL anteriores, o conjunto imediato fica em 17 testes aprovados. São testes de API, pelos mesmos caminhos que o frontend chama. A interface no browser não foi aberta.

O contacto foi criado, alterado, tocado e eliminado pela API. A passation foi alterada com PATCH, com endereço da affaire e um documento do tipo Plan de situation. O ficheiro foi carregado para uma pasta temporária, associado à demande, visto na navegação e descarregado. A preparação, o módulo de intervenções e uma prestação foram gravados e lidos na mesma navegação. A intervenção foi criada na demande e na campagne, passou a En cours, apareceu no planeamento, teve a data alterada por esse feed e foi eliminada. As 100 intervenções existentes coincidem com o SQLite.

O feed de planeamento lê também amostras, prelevamentos e ensaios, mas as rotas próprias desses módulos continuam em SQLite. As escritas de planeamento desses outros objetos e as operações concorrentes não foram executadas. Folhas, relatórios, G3, cálculos e dashboard continuam por adaptar.

## Fase 7 — amostras e prelevamentos

O motor predefinido continua SQLite. As provas correram só em `ralab5_beta_test`. As escritas foram revertidas. Não ficou affaire `2099-ZZ-9001`, amostra `ZZ-BETA` nem prelevamento `ZZ-BETA`. A base `ralab5_beta` continua sem tabelas de negócio. As 79 referências sem pai continuam 66 + 13.

`tests/test_postgres_phase7.py` tem 2 testes aprovados. Com os testes PostgreSQL anteriores, o conjunto imediato fica em 19 testes aprovados. São testes de API, pelos caminhos que o frontend chama. A interface no browser não foi aberta.

As 23 amostras e os 9 prelevamentos coincidem com o SQLite. A lista de amostras devolve as 23 já visíveis pelo módulo ativo. O prelevamento foi criado a partir da intervenção da demande e da campagne, passou a En cours com rececionista, recebeu e largou uma segunda intervenção. Sem rececionista, a passagem a En cours foi recusada. A amostra foi criada nessa ligação, alterada e eliminada. Com um ensaio filho, a eliminação da amostra é recusada. A demande também não se elimina enquanto a intervenção existe. Não há rota para eliminar um prelevamento. As folhas de terreno e as rotas de ensaios continuam em SQLite. O feed de planeamento mostrou os dois registos e aceitou a alteração das datas. Operações concorrentes não foram provadas.

## Fase 7B — ensaios, folhas e fotografias

Ponto de recuperação anterior a esta fase: `d9aab31`, etiqueta `beta-postgres-amostras-2026-11-11`. O motor predefinido continua SQLite. As provas correram só em `ralab5_beta_test`. As escritas foram revertidas. Não ficou affaire `2099-ZZ-9001` nem registo `ZZ-BETA`. A base `ralab5_beta` continua sem tabelas de negócio. As 79 referências sem pai continuam 66 + 13. As 23 amostras e os 9 prelevamentos permanecem.

`tests/test_postgres_phase7b.py` tem 2 testes aprovados. Com os testes PostgreSQL anteriores, o conjunto imediato fica em 21 testes aprovados. São testes de API. A interface no browser não foi aberta.

Os 60 ensaios, as 48 folhas, as 50 séries, os 62 pontos e as 11 camadas coincidem com o SQLite. A primeira página de cada lista coincide. O ensaio de teor de água foi criado na amostra, gravou `w = 12,50 %`, passou a 13,25 % em En cours com operador, teve a data alterada no planeamento e foi eliminado. Sem operador, En cours foi recusado. A sincronização da intervenção sem observações importáveis devolveu uma lista vazia. A folha SO foi criada na intervenção, com ponto, camada e prelevamento, o título foi alterado e a folha foi eliminada. Uma imagem temporária foi carregada e descarregada no ensaio e na folha, fora do armazenamento real.

Os outros códigos de resultado, os outros códigos de folha, as listas personalizadas, PMT, nivelamentos, planos de implantação, ALIZÉ e os relatórios continuam por validar. A pesquisa que ignora maiúsculas nestas listas não foi comparada. Operações concorrentes não foram provadas.

## Fase 7C — cobertura dos ensaios e das folhas

Ponto de recuperação anterior a esta fase: `e7df6d3`, etiqueta `beta-postgres-essais-feuilles-2026-11-11`. O motor predefinido continua SQLite. As provas correram só em `ralab5_beta_test`, com escrita revertida. Não ficou affaire `2099-ZZ-9001`, demande `ZZ-BETA` nem valor `zz_beta_texture`. A base `ralab5_beta` continua sem tabelas de negócio. As 79 referências sem pai continuam 66 + 13. As contagens permanecem 23 amostras, 9 prelevamentos, 60 ensaios, 48 folhas, 62 pontos, 50 séries e 11 camadas.

`tests/test_postgres_phase7c.py` tem 3 testes aprovados. Com os testes PostgreSQL anteriores, o conjunto imediato fica em 24 testes aprovados. São testes de API. As portas 8010 e 5174 não estavam à escuta, por isso a interface no browser não foi aberta.

Os 60 resultados armazenados coincidem com o SQLite no identificador, no valor principal, na unidade e na etiqueta. As contagens por código de folha também coincidem. A mesma função de resumo, corrida numa base SQLite temporária com os mesmos parâmetros, devolveu os valores gravados pela API PostgreSQL: WE 12,34 %, GR 35,13 %, MB 1,23 g/kg, MBF 0,46 g/kg, VBS 0,10 g/100g, BM 1,00 g/kg, VB 1,25 g/100g, LCP Ip 17,25 %, EL 4,25 %, IPI 12,50 %, IM como CBRi 7,50 %, CBR 90,00 %, ID GTR B4 (h), MVA 2450,4 kg/m3, CFE 4,25 % herdado do EL irmão, e PLD sem resumo de servidor. As fórmulas não foram alteradas. A adaptação limitou-se à pesquisa sem distinção de maiúsculas, à citação da cadeia vazia no filtro do código de folha, ao tipo do parâmetro nulo na procura do ensaio irmão e ao incremento qualificado das listas personalizadas.

Foram criadas as folhas SC, SO, VC, PLD, PL, DF, FWD, DE e PMT. O ponto SC ficou com o tipo SONDAGE_CAROTTE. A pesquisa do título em minúsculas e maiúsculas encontrou cada folha, incluindo « Sondage carotté ». A lista `zz_beta_texture` / `ZZ-Beta` passou a dois usos e foi eliminada. A data do ensaio WE passou a 2099-01-10. Duas atualizações concorrentes do mesmo ensaio foram revertidas e o texto original manteve-se. A eliminação da amostra com ensaios filhos foi recusada.

Os códigos já presentes nos dados e não recriados nesta fase são, nos ensaios, CA, CBRI, DF, MO, PH, PN, SO e TX, e, nas folhas, PA e PER. Os seus valores armazenados foram comparados; as respetivas folhas de cálculo não foram repetidas. Continuam por validar os ramos de rascunho, volumes, massa húmida, lista de testes, temperatura, os formulários de cliente, `pmt_essais`, nivelamentos, planos de implantação, ALIZÉ, G3, o painel e os relatórios. A diferença de acentos entre `lower` do SQLite e do PostgreSQL não foi comparada nos dois motores.

## Fase 7D — percursos restantes e política de dados

Ponto de recuperação anterior a esta fase: `8729f89`, etiqueta `beta-postgres-essais-couverture-2026-11-11`. O motor predefinido continua SQLite. As escritas correram em `ralab5_beta_test` e foram revertidas. A base `ralab5_beta` não foi modificada. As fórmulas não foram alteradas.

`tests/test_postgres_phase7d.py` tem 1 teste aprovado. Com os testes PostgreSQL anteriores, o conjunto imediato fica em 25 testes aprovados, sem falhas. São testes de API, por `POST` e `PUT /api/essais` e `PUT /api/feuilles-terrain`. O resumo do servidor foi comparado com a mesma função numa base SQLite temporária. Esta igualdade é informática. Não valida uma norma nem confirma os dados de desenvolvimento como resultados reais.

Os ramos pedidos devolveram, nos dois motores: teor de água do formulário 25,00 %; teor de água só pelo rascunho 11,26 %; azul por volumes 5,00 g/kg; VBS com massa húmida 0,25 g/100g; máximo da lista IPI 9,88 %; máximo da lista CBR 70,04 %; CBRI do formulário 20,00 %; CFE com temperatura e sem EL irmão `T = 142,5 °C · Liant = 5,55 %`. CA 2,3 %, MO 20 %, pH 7,46, Proctor wOPN 11,78 % e densidade 1,786, textura « Limon argilo-sableux », equivalente de areia 80 e deflexão com média de eixo 21 e taxa 67 ficaram gravados. O servidor não resume CA, MO, PH, PN, TX, ES, SO, DF nem PLD. SO ficou ligado à intervenção. PA e PER foram criadas, encontradas em minúsculas e maiúsculas, renomeadas e eliminadas. Sem operador, En cours foi recusado.

O CFE com um EL na mesma amostra continua a resumir o liant externo desse EL, como na fase 7C. Esse comportamento está registado em `docs/POLITICA_DADOS_PRODUCAO.md` e não foi modificado.

Os ecrãs React não foram abertos. CS existe no catálogo e não tem módulo de cálculo. Os calculadores de PL, PLD, FWD, DE e do motor PMT, bem como nivelamentos, planos, ALIZÉ, G3 e relatórios, continuam por executar. A política de dados de produção foi escrita e nenhuma base de produção foi criada nem limpa.

## Fase 8A — calculadores de terreno

Ponto de recuperação anterior a esta fase: `406dcc1`, etiqueta `beta-postgres-essais-restants-2026-11-11`. O motor predefinido continua SQLite. As escritas correram em `ralab5_beta_test` e foram revertidas. A base `ralab5_beta` não foi modificada. As fórmulas não foram alteradas. Os dados de desenvolvimento não foram tratados como resultados aprovados.

PL, PLD, FWD e DE não têm cálculo no servidor. Os formulários `FeuillePlPage`, `FeuillePldPage`, `FeuilleFwdPage` e `ModeleDEPage` calculam no browser e gravam com `PUT /api/feuilles-terrain/{uid}`, caminho já em PostgreSQL. O PMT calcula no browser em `lib/pmt/compute.js` e grava em `pmt_essais` por `GET /api/pmt-essais`, `GET /api/pmt-essais/{id}`, `GET /api/pmt-essais/by-reference` e `PUT /api/pmt-essais/{id}/runtime-values`. Essa API passou de `sqlite3.connect` para `connect_domain("core")`. A importação Excel de PMT e de DE, os nivelamentos e os planos de implantação continuam em SQLite.

Os módulos existentes devolveram: PL, EV2 médio 50 MPa e taxa 50 %; PLD, EV2 médio 40 MPa; FWD, deflexão média 0,60 mm e taxa 50 %; DE, massa volúmica média 2,350, compacidade 96 % e vazios 4 %; PMT, 0,80 mm para diâmetro 200 mm e volume 25 000 mm³. Sem diâmetro, o PMT fica vazio. Sem critério completo, a conformidade DE fica « pour_info ». A folha PL sem valores ficou com média vazia. A folha inexistente, o PMT 0 e a referência ausente foram recusados. Os identificadores PMT coincidem com o SQLite. A gravação runtime de um PMT existente foi vista pela API e revertida; uma ligação exterior não viu a alteração. Uma fotografia temporária ficou associada à folha PL. O planeamento não tem tipo para estes cinco.

`tests/test_postgres_phase8a.py` tem 1 teste aprovado. Com os anteriores, o conjunto fica em 26 testes aprovados, sem falhas. São testes de API. As portas 8010 e 5174 não estavam à escuta, por isso os ecrãs não foram abertos. A migração dos ensaios não fica completa: importações, nivelamentos, planos, ALIZÉ, G3 e relatórios continuam por validar.

## Fase 8B — importações Excel PMT/DE e resultados históricos

Ponto de recuperação anterior a esta fase: `f62622b`, etiqueta `beta-postgres-calculadores-terreno-2026-11-11`. Esse commit contém a fase 8A. O `406dcc1` não a continha. O motor predefinido continua SQLite. As escritas correram em `ralab5_beta_test` e foram revertidas. A base `ralab5_beta` não foi modificada. As fórmulas e o mapeamento das colunas Excel não foram alterados.

`import_essais_pmt.py` e `import_essais_de.py` passaram de `sqlite3.connect` para `connect_domain("core")`. Os endpoints usados pela página de ferramentas continuam `POST /api/import-essais-pmt/preview-upload`, `POST /api/import-essais-pmt/import-upload`, `POST /api/import-essais-de/preview`, `POST /api/import-essais-de/preview-upload`, `POST /api/import-essais-de/import-sheet` e `POST /api/import-essais-de/import-sheet-upload`. A importação SC, os nivelamentos e os planos de implantação continuam em SQLite.

Os ficheiros de teste foram gerados em memória. Nenhum Excel original foi aberto nem modificado. O leitor existente produziu, para o PMT, média 1,0 mm, mínimo 0,80 mm, máximo 1,20 mm e limiar 0,40 mm. A linha PostgreSQL guardou os mesmos números, dois pontos, a referência de affaire e a campanha operacional. Para o DE, a folha guardou massa volúmica 2,345, compacidade 96 % e vazios 4 %. O SQLite de desenvolvimento não foi escrito. Os 9 PMT e o texto dos seus `resultats_json` continuam iguais nos dois motores.

A repetição do mesmo ficheiro PMT atualiza o mesmo registo e substitui um resultado que tenha sido alterado entretanto. A repetição do mesmo ficheiro DE encontra a série já criada e não substitui o JSON. Uma folha marcada « Validé technique » recusou a gravação. A consulta de uma folha e de um PMT não alterou o JSON. A consulta de um ensaio de laboratório reescreveu o rótulo de resumo e deixou as medições `{}` no lugar. Não há versão de fórmula: o campo `version` do DE identifica o formato da importação.

`tests/test_postgres_phase8b.py` tem 1 teste aprovado. Com os anteriores, o conjunto fica em 27 testes aprovados, sem falhas, em 24,72 segundos. São testes de API e de persistência. Os ecrãs não foram abertos. A proteção dos resultados históricos não fica garantida. A migração dos ensaios não fica completa.

## Fase 8C — proteção dos resultados históricos

Ponto de recuperação anterior a esta fase: `3e762be`, etiqueta `beta-postgres-import-excel-2026-11-11`. Esse commit contém a fase 8B. O `f62622b` não a continha. O motor predefinido continua SQLite. As fórmulas não foram alteradas.

A escrita durante a consulta vinha de `_backfill_summary_if_missing` em `api/essais.py`. Apesar do nome, a função calculava sempre o resumo e fazia `UPDATE` de `resultat_principal`, `resultat_unite` e `resultat_label`. Era chamada por `GET /api/essais` e `GET /api/essais/{uid}`, que depois confirmavam a transação. `resultats` não era reescrito por essa função, mas o rótulo gravado era substituído pelo cálculo atual. Essas leituras passaram a devolver o resumo gravado. Quando as três colunas estão vazias, o cálculo serve só a resposta e não é gravado.

A reimportação PMT identifica o registo por ficheiro e folha. Se o estado ou o `rapport_status` estiver em « Validé technique », « Émis » ou « Refusé », um Excel idêntico não escreve e a resposta traz `action: unchanged`. Um Excel diferente responde 409 e não altera média, pontos nem `updated_at`. Um PMT « Importé » continua a ser atualizado. A gravação runtime de um PMT protegido também responde 409. A importação DE do mesmo ficheiro já não substituía a folha. Um ficheiro diferente, perante uma folha protegida com o mesmo nome, passa a responder 409 e não cria uma segunda folha. « Correction demandée » continua a reabrir a edição, como já estava definido. Os estados « Émis » e « Refusé » usam o mesmo conjunto de bloqueio; o percurso executado foi « Validé technique ».

Os formulários PL, PLD, FWD e DE carregam o JSON e voltam a serializá-lo com o cálculo do browser. Uma gravação sem mudar as medições pode persistir esse rascunho recalculado. O PMT faz o mesmo em `normalizePmtRuntimeValues` antes de `PUT /api/pmt-essais/{id}/runtime-values`. Esta fase não alterou os formulários. A proposta é manter o resumo gravado no carregamento e só recalcular por uma ação explícita.

A importação SC continua em SQLite. Quando reconhece uma folha já importada, reutiliza a hierarquia existente; esta fase não a alterou. A sincronização explícita `POST /api/essais/interventions/{id}/sync` ainda pode recalcular o resumo de um ensaio de intervenção. Não é uma consulta.

`tests/test_postgres_phase8c.py` tem 1 teste aprovado. Com os 27 anteriores, o conjunto fica em 28 testes aprovados, sem falhas, em 53,31 segundos. São testes de API sobre `ralab5_beta_test`, com reversão. Os ecrãs não foram abertos. A proteção histórica no servidor cobre a consulta e as reimportações PMT e DE protegidas. Não cobre a gravação feita pelo browser depois de recalcular o rascunho. A migração dos ensaios não fica completa.

## Fase 8D — formulários, sincronização e importação SC

Ponto de recuperação anterior a esta fase: `c963d96`. Esse commit contém a fase 8C. O `3e762be` não a continha. O motor predefinido continua SQLite. As fórmulas não foram alteradas.

PL, PLD, FWD e DF deixam de serializar o cálculo ao abrir a folha. O ecrã mostra as médias gravadas. Se o utilizador guarda sem alterar medições ou parâmetros, a folha não é reescrita. Uma alteração continua a passar pelo calculador da própria folha. DE e PMT conservam o resumo gravado na abertura e só o voltam a calcular numa gravação com alterações. A identificação GTR e o azul de metileno deixam de reenviar o cálculo ao abrir quando o resultado já está gravado. A teor de água não reenviava o cálculo ao abrir.

`POST /api/essais/interventions/{id}/sync` continua a criar um ensaio em falta. Se o ensaio já tem resultados, o resumo gravado fica no lugar. Uma repetição sem alteração não muda `updated_at`. Um ensaio com relatório « Validé technique » não é alterado pela sincronização. A gravação normal desse ensaio responde 409. « Correction demandée », pelo endpoint de validação, reabre a edição e acrescenta uma entrada ao histórico. A gravação seguinte volta a calcular. A ligação desse endpoint passou para `connect_domain`, para não escrever no SQLite quando o motor é PostgreSQL.

A importação SC usa a mesma ligação. A pré-visualização e a materialização do livro foram executadas. O mesmo ficheiro responde `action: unchanged` e não cria outra folha. Um ficheiro diferente, com a folha em « Validé technique », responde 409 e conserva o vazio 7,77. O caminho do livro não definia o nome de armazenamento da fotografia; passou a usar a mesma regra da folha individual. Um SC ainda editável, importado com outro ficheiro, pode continuar a criar outra folha.

O auxiliar de apresentação foi executado em Node: 7,77 permanece visível enquanto não há edição, e o cálculo novo aparece depois da edição. Os ecrãs React não foram abertos. Uma interface ligada a PostgreSQL teria de escrever fora de uma transação revertida, e `ralab5_beta` tem de permanecer vazia.

`tests/test_postgres_phase8d.py` tem 1 teste aprovado. Com os 28 anteriores, o conjunto fica em 29 testes aprovados, sem falhas, em 58,54 segundos. A proteção histórica não fica completa: os ecrãs não foram percorridos, um SC editável com outro ficheiro pode criar outra folha, e não há versão de fórmula. A migração dos ensaios não fica completa.

## Fase 9 — nivelamentos e planos de implantação

Ponto de recuperação anterior a esta fase: `d4906e3`, etiqueta `beta-postgres-formulaires-sync-sc-2026-11-11`. Esse commit contém a fase 8D. O `c963d96` contém a fase 8C e não contém a 8D. O ramo é `beta/0.1.0-postgresql`. O RaLab5 original não foi modificado. O motor predefinido continua SQLite.

Os dois módulos não têm fórmula no servidor. A base guarda a ficha, o JSON e as cotas. A consulta de um nivelamento e de um plano não altera `payload_json` nem `updated_at`. A cota 7,77 permanece depois da consulta e só muda para 8,25 num PATCH explícito. Repetir a criação automática para a mesma intervenção devolve a mesma ficha. Não foi acrescentado um estado protegido: estas fichas nascem em « Brouillon » e o código existente não aplica « Validé technique », « Émis » nem « Refusé ».

As rotas usadas pelo frontend passaram para `connect_domain("core")`: listar, consultar, criar, atualizar e eliminar nivelamentos; atualizar a cota; criar a ficha em falta para uma intervenção; e, nos planos, listar, consultar, criar, atualizar, eliminar, gravar o canvas e listar as imagens. A verificação de existência das tabelas passou a usar a consulta já traduzida para PostgreSQL. Não há importação nem exportação Excel nestes dois módulos.

A comparação só de leitura mostrou os mesmos identificadores, referências e `payload_json` no SQLite e no PostgreSQL. A escrita correu em `ralab5_beta_test`, dentro de uma transação revertida, sobre uma cadeia descartável affaire, demande, campanha, intervenção e folha PL. A lista de imagens do plano de prova veio vazia. Nenhum ficheiro em `storage` foi criado nem alterado.

A página do canvas contém uma migração legado que pode gravar ao abrir, quando a folha selecionada ainda não tem canvas próprio. Essa página não foi aberta. A pesquisa de pontos e a ligação de um ponto real no canvas também não foram executadas. Por isso o módulo fica parcialmente validado.

`tests/test_postgres_phase9.py` tem 1 teste aprovado. Com os 29 anteriores, o conjunto fica em 30 testes aprovados, sem falhas, em 53,01 segundos. São testes de API. Os ecrãs não foram abertos. ALIZÉ, G3, relatórios e dashboard continuam por migrar e não foram iniciados.

## Fase 10 — ALIZÉ

Ponto de recuperação anterior a esta fase: `2042c42`, etiqueta `beta-postgres-nivellements-plans-2026-11-11`. Esse commit contém a fase 9. O `d4906e3` contém a fase 8D e não contém a 9. O ramo é `beta/0.1.0-postgresql`. O RaLab5 original não foi modificado. O motor predefinido continua SQLite.

O ALIZÉ que funciona hoje passa por `CalculsPage` e `CalculAlizePage`, e pela API `/api/calculs`. O repositório `calculs_repository.py` era a única ligação SQLite. Os serviços `alize_*.py` calculam em memória e não abrem base. Gel-Dégel e Talren aparecem na lista como fases seguintes e partilham a tabela `calculations`; não têm motor próprio exercido. A ficha de cálculo Allyze/Talren em preparação é interface local. G3 só cria um cálculo pela mesma API e não foi migrado.

A consulta não altera `results_json` nem `updated_at`. O valor 7,77 permanece depois de `GET`. A abertura da página não dispara o cálculo: o recálculo automático só corre depois de uma alteração da impressão digital dos parâmetros. Uma gravação explícita continua a reescrever o JSON já reconciliado em memória. Não foi criado um bloqueio por estado: « Vérifié » e « Validé » são etiquetas gravadas, e o código existente não as impede de ser alteradas. As fórmulas, os coeficientes e os modelos não foram alterados. Três colunas de catálogo com maiúsculas passaram a ser citadas, porque o PostgreSQL não as encontrava sem aspas. O cálculo executado no teste é o serviço já existente; a igualdade obtida é de migração e não é uma validação científica.

Não há importação Excel nesta API. As referências já importadas são lidas em `ref_alize_etudes`, `ref_alize_couches` e `ref_alize_criteres`. A ficha PDF é gerada em memória. Nenhum ficheiro foi escrito.

Os estudos existentes ficam por confirmar: 69 cálculos, todos do tipo ALIZÉ, dos quais 4 em « Brouillon », 1 em « Calcul en cours », 4 com « Résultats importés » e 60 em « À vérifier ». Há 69 projetos, 65 com resultado gravado, 216 camadas, 127 critérios e 59 referências Excel primárias. Não foram classificados como dados reais aprovados e não serão transportados automaticamente para a produção.

`tests/test_postgres_phase10.py` tem 1 teste aprovado. Com os 30 anteriores, o conjunto fica em 31 testes aprovados, sem falhas, em 34,04 segundos. São testes de API. Os ecrãs não foram abertos. Continuam por abrir a carga especial, a migração legado do canvas, a pesquisa de pontos reais e a proteção histórica ainda parcial. G3, relatórios e dashboard não foram iniciados.

## Fase 11 — G3

Ponto de recuperação anterior a esta fase: `f5e60d8`, etiqueta `beta-postgres-alize-2026-11-11`. Esse commit contém a fase 10. O `2042c42` contém a fase 9 e não contém a 10. O ramo é `beta/0.1.0-postgresql`. O RaLab5 original não foi modificado. O motor predefinido continua SQLite.

O G3 que funciona hoje é uma missão ligada a uma demande. As páginas são `G3MissionListPage`, `G3MissionPage` e os separadores de ficha, zonas, programa, intervenções, documentos, objetivos, ensaios, fotografias, avisos, pontos de paragem, planeamento e livrables. A persistência está em `g3_repository.py`. Os serviços de referência, documento, aviso, planeamento e livrable trabalham sobre a missão já lida e não abrem base. Não há fórmula geotécnica neste módulo. A ficha geral só grava quando o utilizador carrega em guardar.

A consulta não altera a missão. O resultado 7,77 de um ensaio G3 permanece depois de `GET` e depois de uma alteração só do rótulo. A listagem agrupava só pelo identificador da missão; as referências da affaire e da demande passaram a entrar no agrupamento, para o PostgreSQL aceitar a mesma consulta. A ligação a um cálculo ALIZÉ reutiliza a API já migrada. O G3002 devolve HTML e não altera a missão. A pré-visualização de um livrable, no código existente, marca esse livrable como gerado; essa rota não foi chamada. Não foi criado um bloqueio por estado.

Os documentos de prova guardam só uma referência textual. Nenhum ficheiro foi escrito. Os scripts de sementeira e de migração pontual em `tools` continuam em SQLite e não são chamados pela API.

As missões existentes ficam por confirmar: 13 missões, 6 em « À préparer », 3 em « Analyse en cours », 2 em « Programme à valider », 1 em « Reconnaissances planifiées » e 1 em « En attente documents ». Há 81 zonas, 245 documentos, 119 intervenções, 113 objetivos, 96 pontos de paragem, 8 livrables e 632 entradas de histórico. Ensaios G3, avisos e fotografias estão a zero. Não foram classificadas como estudos reais aprovados e não serão transportadas automaticamente para a produção.

`tests/test_postgres_phase11.py` tem 1 teste aprovado. Com os 31 anteriores, o conjunto fica em 32 testes aprovados, sem falhas, em 34,31 segundos. São testes de API. Os ecrãs não foram abertos. Programa, avisos, pontos de paragem, fotografias, livrables e G3008 não foram executados. Continuam pendentes o canvas legado, a pesquisa de pontos reais e a proteção histórica parcial. Relatórios e dashboard não foram iniciados.

## Fase 12 — relatórios e notas técnicas

Ponto de recuperação anterior a esta fase: `ac1502c`, etiqueta `beta-postgres-g3-2026-11-11`. Esse commit contém a fase 11. O `f5e60d8` contém a fase 10 e não contém a 11. O ramo é `beta/0.1.0-postgresql`. O RaLab5 original permanece em `4e726ec`. O motor predefinido continua SQLite. Esta fase ainda não foi gravada no Git.

Não existe um módulo separado de comptes rendus. O compte rendu de visita de obra é uma folha de terreno apresentada na lista de validação. As páginas `Rapport*` não têm base própria: leem ensaios, folhas, PMT, amostras, fotografias, affaires, demandes, campanhas, intervenções e planos já migrados. A lista e o estado dos relatórios estão em `api/rapports_validation.py`, já ligado a `connect_domain("core")` desde a fase 8D. As notas técnicas estão em `avis_technique_repository.py` e `avis_technique_bindings.py`. Os livrables G3 e o HTML G3002/G3008 reutilizam o repositório G3 já migrado. A ficha PDF ALIZÉ já era gerada em memória na fase 10.

A listagem e a pré-visualização da validação não escrevem. O resultado gravado de um ensaio permanece depois de `GET /api/rapports/validation` e depois de `POST /preview`. Uma decisão « À valider » escreve o estado e o histórico no JSON existente e conserva o valor 7,77. A nota técnica criada com o conteúdo 7,77 mantém esse conteúdo ao abrir, ao mudar só o título e ao descarregar o docx. O docx é construído em memória e nenhum ficheiro foi escrito no repositório nem no armazenamento. A consulta das ligações não substitui o conteúdo. A pré-visualização de um livrable G3, `GET /api/g3/deliverables/{id}/preview`, continua a chamar `mark_deliverable_generated`. Esse comportamento já existia, marca o livrable como gerado e não foi alterado nem chamado sobre dados persistentes. Não foi criado um sistema de versões.

Os identificadores e o JSON de modelos, notas, ensaios, folhas e PMT coincidem entre SQLite e PostgreSQL. Depois da suite: 60 ensaios, 48 folhas, 9 PMT, 69 cálculos ALIZÉ, 2 modelos de nota, 3 notas, 13 missões G3, 81 zonas, 245 documentos, 119 intervenções, 113 objetivos, 96 pontos de paragem, 8 livrables, 632 entradas de histórico, 0 ensaios G3, 0 avisos G3 e 0 fotografias G3. O marcador `2099-ZZ-9001` está a zero. As 79 relações históricas mantêm-se: 66 e 13. `ralab5_beta` continua sem tabelas de negócio. As notas e os documentos gerados a partir de ensaios e estudos de desenvolvimento ficam por confirmar e não serão transportados automaticamente para a produção.

`tests/test_postgres_phase12.py` tem 1 teste aprovado. Com os 32 anteriores, o conjunto fica em 33 testes aprovados, sem falhas, em 37,79 segundos, com 41 avisos já conhecidos de depreciação. São testes de API. Não houve teste de componente nem de navegador. G3008, a pré-visualização G3, a emissão por correio e os ecrãs de relatório não foram executados. Os scripts `tools` de reconstrução de avisos e de G3 continuam em SQLite e não são chamados pela API. O dashboard não foi iniciado.

## Fase 13 — dashboard e indicadores

Ponto de recuperação anterior a esta fase: `eb887db`, etiqueta `beta-postgres-rapports-2026-11-11`. Esse commit contém a fase 12. O `ac1502c` contém a fase 11 e não contém a 12. O ramo é `beta/0.1.0-postgresql`. O RaLab5 original permanece em `4e726ec`. O motor predefinido continua SQLite. Esta fase ainda não foi gravada no Git.

O dashboard principal, o do laboratório, o do técnico, o do responsável de laboratório e a análise QSSE não têm tabelas próprias. Calculam os indicadores no browser a partir de listas já migradas: affaires, demandes, planeamento, passações, intervenções, amostras, ensaios, qualidade, metrologia, procedimentos, normas, NC e laboratórios. As dependências que ainda abriam SQLite eram a caixa de trabalho, a folha de missão do dia e a lista de estudos de referência. Essas três passaram a `connect_domain`. As colunas camelCase de `reference.etudes` ficam entre aspas, como já acontecia na leitura usada pelas affaires. Não foi criada nenhuma métrica nova.

As contagens coincidem nos dois motores: 18 affaires em curso, 62 demandes ativas, 17 à qualifier, 45 ensaios com data de fim, 0 ensaios em curso sem data de fim, 6 amostras recebidas, 92 intervenções ativas, 1076 equipamentos, 843 em serviço, 0 NC abertas, 514 FNC e 1527 estudos. A urgência do planeamento das demandes e o número de alertas de metrologia a 60 dias também coincidem. Uma contagem sobre um resultado inexistente dá zero nos dois motores. A pesquisa de um estudo inexistente devolve uma lista vazia. Não apareceu diferença numérica a corrigir. Estes totais misturam ensaios de desenvolvimento com dados operacionais e não serão transportados automaticamente para a produção.

A consulta da caixa de trabalho continua a sincronizar atribuições e a gravar essa sincronização. É o comportamento existente: materializa as tarefas abertas. Não altera resultados, estados científicos nem `updated_at` dos ensaios. A sincronização feita no teste ficou dentro da transação revertida. As restantes consultas do dashboard só leem. A pré-visualização G3 que marca o livrable, o G3008, a emissão por correio, a proteção histórica parcial, o canvas legado, a pesquisa de pontos e a carga especial ALIZÉ continuam por resolver.

`tests/test_postgres_phase13.py` tem 1 teste aprovado. Com os 33 anteriores, o conjunto fica em 34 testes aprovados, sem falhas, em 56,18 segundos, com 41 avisos de depreciação já conhecidos. São testes de API. Não houve teste de componente nem de navegador. Continuam em SQLite, e não são chamados por estes ecrãs: `api/audits.py`, a criação de laboratório em `api/admin.py`, a pré-visualização Excel das normas e os scripts `tools` e importadores históricos. O dashboard não fica declarado completo. Deployment e auditoria global não foram iniciados.

## Fase 14A — auditoria dos acessos SQLite operacionais

O ponto de recuperação anterior a esta fase é `79284d8`, etiqueta `beta-postgres-dashboard-2026-11-11`. Esse commit contém a fase 13. O `eb887db` contém a fase 12 e não contém a 13. O ramo é `beta/0.1.0-postgresql`. O RaLab5 original permanece em `4e726ec`. O motor predefinido continua SQLite.

As alterações desta fase 14A foram gravadas em `8b58c21`, etiqueta `beta-postgres-audit-sqlite-2026-11-11`, antes de qualquer alteração da fase 14B. A auditoria percorreu routers, repositórios, serviços, scripts e importadores. Uma ocorrência de SQLite só foi tratada como erro quando o percurso operacional a abria com PostgreSQL selecionado. `connect_db()` já recusa PostgreSQL. `sqlite3.connect` direto não recusa, por isso os percursos operacionais que ainda o usavam passaram a `connect_domain` ou passaram a responder 409 antes de abrir o ficheiro.

Percursos operacionais adaptados: auditorias (`api/audits.py`), criação, eliminação, renomeação e contagem de laboratório (`api/admin.py` e `laboratoire_code_service.py`), lista de normas e pré-visualização Excel (`norme_referentiel_repository.py` e `api/qualite.py`), DST (`dst_repository.py`, schema `reference`). Os repositórios de estudos, affaires, demandes legadas, pré-preenchimento e sincronização de referências deixaram de reutilizar uma transação de outro schema: com o núcleo vinculado, `GET /api/dst/status` procurava `dst` no schema errado. Competências, organização, laboratórios e catálogos de campanha e intervenção só reutilizam a transação vinculada quando o domínio coincide.

Importadores e reprises que escrevem ficheiros SQLite ficam recusados em PostgreSQL, com o corpo SQLite intacto para o motor SQLite: importação histórica do laboratório, regularização de affaires, correção manual histórica, importação Excel DST, reprise de inventário, aplicação de grupos de equipamento e modo de plano de metrologia. Os scripts `tools`, `migrate_*.py`, `import_liste_ars.py`, `postgres/catalog.py` e `sqlite_to_postgres.py` continuam a ser ferramentas explícitas de migração ou administração. Não foram executados.

`tests/test_postgres_phase14a.py` compara as contagens de audits, não conformidades, normas e DST. Dentro de uma transação revertida no núcleo: a lista e as estatísticas de audits coincidem; a criação de um audit `ZZ-BETA` responde 201; a segunda consulta da caixa de trabalho mantém o mesmo número de tarefas abertas; o G3008 devolve HTML e não altera `updated_at` da missão; a pesquisa de uma norma inexistente devolve uma lista vazia; a pré-visualização Excel responde 200; o laboratório `ZZBETA` é criado e eliminado; `GET /api/dst/status` devolve a mesma contagem do SQLite; o estado do importador histórico responde 409. O resultado e o `updated_at` do ensaio lido no início permanecem iguais. As assinaturas das tabelas tocadas foram restauradas.

A suite completa, já com estas correções gravadas, tem 35 testes aprovados, sem falhas, em 54,68 segundos, com 41 avisos de depreciação já conhecidos. Depois dela: 60 ensaios, 48 folhas, 9 PMT, 69 projetos ALIZÉ, 13 missões G3, 3 notas, 18 affaires em curso, 62 demandes ativas, 17 à qualifier, 45 ensaios com data de fim, 0 ensaios em curso sem data de fim, 6 amostras recebidas, 92 intervenções ativas, 1076 equipamentos, 843 em serviço, 0 NC abertas, 1527 estudos, 514 FNC, 15 utilizadores e 20 linhas DST. O marcador `2099-ZZ-9001`, o laboratório `ZZBETA` e o audit `ZZ-BETA` estão a zero. As 79 relações históricas mantêm-se: 66 e 13. `ralab5_beta` continua sem tabelas de negócio.

Os testes que comparam os dois motores abrem os ficheiros SQLite de propósito quando voltam o motor a SQLite. Essa comparação atualizou a data de `security.db` através da garantia de schema já existente; a contagem de utilizadores ficou 15 nos dois lados. `ralab5.db` e `qsse.db` não foram reescritos. Com PostgreSQL selecionado, os percursos auditados usam `connect_domain` e `connect_db()` continua a recusar SQLite.

A consulta das normas continua a chamar `ensure_ready`, que pode gravar sincronizações. A consulta da caixa continua a sincronizar atribuições. A pré-visualização G3 continua a marcar o livrable como gerado e não foi chamada. A emissão por correio, o canvas legado, a pesquisa e associação de pontos reais e a carga especial ALIZÉ não foram executados. Não foi enviado correio. Os ecrãs não foram abertos. A migração global não está concluída.

A campanha de navegador fica preparada e não foi iniciada. O lançador `scripts/start_ralab5_test.ps1` usa a porta 8010 e o Vite a 5174, força a versão `0.1.0-beta.1` e não define `RALAB_DB_ENGINE`, pelo que continua em SQLite. Uma sessão de interface que escreva deve usar uma base `ralab5_beta_tmp_*`, restaurável a partir de `ralab5_beta_test`, com armazenamento documental num diretório temporário dentro da árvore Beta, os utilizadores já presentes nessa cópia e a autenticação local sem palavra-passe. A reposição é apagar essa base temporária e retirar `RALAB_DB_ENGINE`, para o motor voltar a SQLite. `ralab5_beta` e o RaLab5 original, nas portas 8000 e 5173, ficam de fora. Não houve deployment nem transferência de dados de produção.

## Fase 14B — campanha de navegador e classificação dos importadores

O ponto de recuperação anterior a esta campanha é `8b58c21`, etiqueta `beta-postgres-audit-sqlite-2026-11-11`. Esse commit contém a fase 14A. O `79284d8` contém a fase 13 e não contém a 14A. O ramo continua `beta/0.1.0-postgresql`. O RaLab5 original continua em `4e726ec`. Não houve push nem deployment.

A interface foi aberta sobre uma cópia PostgreSQL descartável, `ralab5_beta_tmp_14b`, criada a partir de `ralab5_beta_test`. O motor da sessão era PostgreSQL, com finalidade de teste. A API escutou em `127.0.0.1:8010` e o Vite em `127.0.0.1:5174`. `ralab5_beta` permaneceu sem tabelas de negócio. O relatório dos ecrãs, das escritas, dos erros e da integridade está em `docs/RELATORIO_CAMPANHA_NAVEGADOR_14B.md`.

Os importadores Excel de PMT, DE, SC e dos restantes ensaios, bem como os scripts de migração e de importação inicial, ficam classificados como ferramentas históricas. Permanecem no repositório, fora do âmbito operacional futuro. Não foram eliminados, adaptados nem executados nesta fase. A interface ainda os mostra em Ferramentas: « Import terrain (DE/SC/PMT) », « Initialiser ou resynchroniser security.db » e o catálogo de vistas históricas. Na página DST também aparece « Importer Excel », que pertence a outro grupo.

As atualizações permanentes que continuam necessárias são Affaires, Études, DST e FNC/QSSE. As atualizações de Affaires e de Études, e a atualização viva QSSE, já passam por `connect_domain`. A importação Excel DST continua a recusar PostgreSQL em `dst_import_service.py`, porque ainda escreve `dst.db`. Não foi executada e não foi reescrita nesta campanha. Competências, equipamentos, metrologia, utilizadores, laboratórios, campanhas, intervenções, amostras, prélèvements, ensaios e folhas continuam a ser geridos na aplicação. Não foi criado nenhum importador novo. As futuras importações de medições ou de ficheiros de equipamentos ficam para a arquitetura definitiva.

A suite anterior foi repetida: 35 testes aprovados, sem falhas, em 37,84 segundos, com 41 avisos de depreciação já conhecidos. A comparação com SQLite voltou a reescrever `security.db`; o ficheiro foi reposto a partir da cópia feita antes da suite e a assinatura coincidiu com o manifesto inicial. `ralab5_beta_test` manteve 53 affaires, 70 demandes, 60 ensaios, 13 missões G3, 15 utilizadores, 20 linhas DST, 1527 estudos, 159 tabelas de negócio e as 79 relações históricas, 66 e 13. O laboratório `ZZBETA` existia só na cópia temporária. O armazenamento da Beta não recebeu ficheiros. A cópia temporária foi eliminada no fecho. O motor predefinido, sem `RALAB_DB_ENGINE`, continua SQLite. A migração global não está concluída.

## Fase 14C — atualizações permanentes e correções da campanha

O ponto de recuperação da fase 14B é `df6453a`, etiqueta `beta-postgres-navigateur-2026-11-11`. Esse commit contém os documentos da campanha de navegador. O `8b58c21` continua a ser só a fase 14A. O ramo é `beta/0.1.0-postgresql`. O RaLab5 original permanece em `4e726ec`. As alterações de código desta fase ficam por gravar até haver um pedido explícito de commit. Não houve push nem deployment.

A sessão de interface usou a cópia `ralab5_beta_tmp_14c`, criada a partir de `ralab5_beta_test`. A API escutou em `127.0.0.1:8010` e o Vite em `127.0.0.1:5174`. As escritas de prova ficaram nessa cópia. `ralab5_beta` não recebeu tabelas de negócio.

Affaires e Études, em PostgreSQL, passam a atualizar pela chave de negócio já usada pelo serviço: inserem chaves novas, atualizam só colunas presentes no ficheiro quando o valor muda e não apagam linhas que o ficheiro não traz. O percurso SQLite mantém a substituição integral. A importação Excel DST deixa de recusar PostgreSQL: corresponde por `N° chrono`, não cria nem altera a tabela, e não abre SQLite. A atualização FNC/QSSE já usava o domínio `qsse`; a repetição com substituição do mesmo ficheiro mantém um registo. O teste `tests/test_postgres_phase14c.py` cobriu estes quatro percursos com ficheiros descartáveis, dentro de transações revertidas, e impediu `sqlite3.connect`.

Uma chamada de teste que ainda esperava a recusa antiga executou a atualização real de Affaires sobre `ralab5_beta_test` e acrescentou 13 linhas. Essas linhas e o estado de sincronização foram repostos a partir do SQLite de origem. As sequências avançadas por testes revertidos foram recolocadas no máximo importado. Depois dessa reposição, a comparação volta a dar 19163 linhas, zero diferenças, 79 relações históricas e zero sequências divergentes.

No navegador, o cartão da affaire distingue a contagem de intervenções das folhas SC, SO e DE. O estado histórico `Importé` permanece selecionável numa folha já gravada e não é substituído por `Terminé` quando existe uma data de fim. Uma gravação sem edição de medição deixa de reescrever `resultats`. O fundo do plano `Fond topographique IGN 1/500` é uma legenda, não um ficheiro, e a página deixa de o pedir a `/api/storage`. A rota `/g3/notes-techniques/1` explica que espera o identificador de uma intervenção. A primeira pintura vazia do aviso técnico não voltou a aparecer e não teve correção de código.

Não existe ensaio em `Brouillon`. A medição de prova foi gravada na folha WE `1010`, em estado `Programmé`, só na cópia temporária. A consulta e a gravação da folha ID `959` conservaram o estado `Importé` e a assinatura das medições. Os ecrãs de atualização foram abertos; os botões de pré-visualização e de atualização ficam inativos sem ficheiro. Não foi carregado nenhum Excel pela interface, porque esse carregamento escreveria em `storage/references` da Beta.

A suite PostgreSQL reunida, 48 testes, teve 47 aprovações. O teste de integridade falhou apenas quando correu depois de testes que avançam sequências dentro de reversões. Isolado, depois da reposição, passou em conjunto com o teste da fase 14C. Não há testes de componentes novos. A migração global não está concluída.

## Fase 14D — isolamento dos testes e validação das atualizações

O ponto de recuperação da fase 14C é `1265b68`, etiqueta `beta-postgres-permanentes-2026-11-11`, no ramo `beta/0.1.0-postgresql`. A mensagem desse commit ficou com uma linha `EOF` residual; o conteúdo gravado é o da fase 14C e não foi reescrito. `df6453a` continua a ser apenas a fase 14B. O RaLab5 original permanece em `4e726ec`. As alterações desta fase 14D ficam por gravar até haver um pedido explícito de commit. Não houve push nem deployment.

A importação acidental das 13 linhas de Affaires veio de um teste antigo que pedia a recusa de substituição integral. A fase 14C tinha retirado essa recusa, e a chamada encontrou o Excel real em `storage/references`, fez a fusão pela chave de negócio e gravou em `ralab5_beta_test`. A correção deixou de depender de reposição posterior: com a finalidade de teste, as escritas usam `ralab5_beta_tmp_suite` ou `ralab5_beta_tmp_14d`, as comparações SQLite usam uma cópia temporária, e um teste é recusado se apontar para `ralab5_beta`, `ralab5_beta_test`, para um ficheiro em `storage` ou `data`, ou para o armazenamento de referências sem um diretório temporário.

As sequências da base preservada são verificadas à parte dos testes que consomem identificadores. Uma sequência avançada por `nextval` e depois revertida mantém a contagem de linhas e fica classificada como avanço, não como corrupção. As duas execuções consecutivas da suite, já com esta separação, terminaram em 52 aprovações, 41 avisos, 54,46 s e 54,08 s, sem reposição manual.

As atualizações Affaires, Études, DST e FNC/QSSE foram repetidas pelos mesmos pedidos que a interface envia, numa base e num armazenamento descartáveis: seleção do ficheiro, pré-visualização quando existe, atualização, mensagem devolvida, repetição, duplicados, ficheiro inválido, conservação dos campos cujo cabeçalho não vem no ficheiro e ausência de eliminação das linhas que o ficheiro não traz. Não houve acesso SQLite nesses pedidos. Os ficheiros carregados ficaram no diretório temporário do teste. `storage/references` e o armazenamento QSSE da Beta não foram alterados.

A gravação da folha ID 959 com o mesmo estado e sem novas medições não altera `updated_at`, `resultats` nem o resumo calculado. A alteração de `updated_at` vista na fase 14C não correspondia a uma mudança de campo persistente. O pedido passa a terminar sem `UPDATE` quando nenhum campo comparável mudou. As fórmulas e os estados históricos não foram redesenhados.

G3, nivelamentos, planos de implantação, folhas de ensaio e relatórios continuam em desenvolvimento. O cartão de auditorias pode permanecer « À connecter ». Os importadores históricos e os scripts de carga inicial permanecem como arquivo. A migração global não está concluída: a consulta da caixa de trabalho ainda sincroniza atribuições, a lista de normas ainda prepara o referencial e a pré-visualização G3 ainda marca o livrable. Não foi iniciada limpeza de dados, importação de produção nem deployment. O relatório de testes está em `docs/RELATORIO_TESTES_FASE_14D.md`.

## Fase 15 — preparação do deployment

O trabalho da fase 14D ficou gravado em `c410816`, etiqueta `beta-postgres-isolation-2026-11-12`. A preparação da instalação está em `docs/PREPARACAO_DEPLOYMENT_OVHCLOUD.md`. Não foi criado VPS, túnel, domínio nem base de produção. Não foram transferidos dados. O desenho previsto é um VPS Linux com PostgreSQL 16 e a API em `127.0.0.1:8010`, publicado por Cloudflare Tunnel e Cloudflare Access, com documentos fora da pasta do código. A transferência futura segue `docs/POLITICA_DADOS_PRODUCAO.md` e continua por autorizar.
