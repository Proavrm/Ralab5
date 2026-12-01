# Fase 15 — preparação do deployment OVHcloud

Este documento prepara a instalação. Não cria o VPS, não abre contas, não configura domínio nem Cloudflare, não transfere dados e não altera as bases locais.

Os scripts e a ordem executável estão em `deploy/ovhcloud/ORDEM.md`. Nenhum deles corre nesta fase.

A aplicação publicada é a RaLab5 Beta tal como está. G3, nivelamentos, planos de implantação, folhas de ensaio e relatórios continuam em desenvolvimento e não precisam de estar terminados para o deployment.

O ponto de recuperação anterior é `c410816`, etiqueta `beta-postgres-isolation-2026-11-12`, no ramo `beta/0.1.0-postgresql`. O RaLab5 original permanece em `4e726ec`.

## 1. Arquitetura OVHcloud e Cloudflare

O utilizador chega pelo navegador, em HTTPS, sem VPN. O VPS não publica a aplicação nem o PostgreSQL na Internet. O `cloudflared` no servidor abre a ligação de saída para a Cloudflare.

```text
navegador
    |
    | HTTPS
    v
Cloudflare
    |
    | Cloudflare Tunnel, ligação de saída do VPS
    v
cloudflared no VPS
    |
    | HTTP apenas em 127.0.0.1:8010
    v
uvicorn
    |-- frontend já construído em frontend/react/dist
    |-- API FastAPI /api
    |-- ficheiros em /var/lib/ralab5/storage
    |
    | PostgreSQL apenas em 127.0.0.1:5432
    v
base de produção, vazia até à transferência seletiva
```

Três árvores no disco, separadas:

| Caminho | Conteúdo | Sobrevive a uma nova versão |
| --- | --- | --- |
| `/opt/ralab5/releases/<commit>` | código, ambiente Python e `dist` | não; cada versão tem a sua pasta |
| `/opt/ralab5/current` | ligação para a versão em serviço | passa a apontar para a versão nova ou para a anterior |
| `/var/lib/ralab5/storage` | documentos, fotografias, planos, referenciais e QSSE | sim |
| `/var/lib/postgresql` | dados PostgreSQL | sim |
| `/var/lib/ralab5/backups` | cópias locais antes de saírem do servidor | sim, e depois copiadas para fora do VPS |

O código atual monta `/storage` e grava fotografias em `PROJECT_ROOT/storage`. Não há uma variável que desloque essa raiz. Na instalação, `storage` dentro da versão em serviço é uma ligação para `/var/lib/ralab5/storage`. Assim a aplicação não muda e os ficheiros não ficam dentro da pasta que uma atualização substitui.

As variáveis que já existem completam essa separação:

- `RALAB_REFERENCE_STORAGE=/var/lib/ralab5/storage/references`
- `RALAB_QSSE_STORAGE=/var/lib/ralab5/storage/documents/qsse`
- `RALAB5_METROLOGY_STORAGE=/var/lib/ralab5/storage/qualite/metrology`

O túnel, quando for criado numa fase posterior, usa um ficheiro só do servidor, com valores reais no lugar dos exemplos:

```yaml
tunnel: <uuid-do-tunnel>
credentials-file: /etc/cloudflared/<uuid-do-tunnel>.json

ingress:
  - hostname: <nome-publico>
    service: http://127.0.0.1:8010
  - service: http_status:404
```

O guia Windows já existente em `docs/DEPLOY_CLOUDFLARE_WINDOWS_README.md` descreve o posto atual. Não é o procedimento do VPS e não deve reutilizar o túnel nem a porta 8000 da instalação original.

A autenticação pública é o modo `proxy`, com o cabeçalho de identidade da Cloudflare Access. O modo `passwordless` permanece válido só no posto de desenvolvimento. O aviso do lançador atual aplica-se na nuvem: esse modo atrás de um proxy não pode ficar exposto.

## 2. Inventário de dependências

Uma só porta de aplicação serve a interface e a API. O frontend de desenvolvimento, Vite na porta 5173 ou 5174, não faz parte do serviço.

| Peça | Requisito visto no código | Serviço no VPS |
| --- | --- | --- |
| Frontend | React 18 e Vite 5; `npm run build` produz `frontend/react/dist` | ficheiros estáticos servidos pelo FastAPI |
| Backend | FastAPI, uvicorn, Python 3.12 | `ralab5.service`, escuta `127.0.0.1:8010` |
| PostgreSQL | imagem e instalação local já usadas na Beta: PostgreSQL 16; `psycopg`, SQLAlchemy e Alembic | escuta `127.0.0.1:5432`; papel sem superutilizador |
| Documentos | `storage/documents`, `plans`, `qualite`, `references`, `qsse`, `essais_photos`, `feuilles_photos` | `/var/lib/ralab5/storage` |
| Autenticação | `passwordless`, `proxy` ou `access_key` em `api/auth.py` | `proxy` com Cloudflare Access |
| Affaires e Études | fusão pela chave de negócio; Excel em `storage/references` | o mesmo código; `.xls` de Affaires pede `xlrd` |
| DST | importação por `N° chrono` para `reference.dst`; o Excel fica num ficheiro temporário | sem pasta permanente própria |
| FNC/QSSE | livro em `storage/documents/qsse`, limite de 40 MB | a mesma pasta persistente |
| Documentos gerados | `python-docx`, `python-pptx`, PyMuPDF e Pillow no servidor; no browser, `pptxgenjs`, `html-to-image`, `jsbarcode` e `qrcode` | sem LibreOffice e sem serviço de correio |
| Cálculos | `numpy` e `scipy`, mais `pandas` e `openpyxl` | o mesmo processo da API |
| Mapa de localização | chamada de saída a `nominatim.openstreetmap.org` | facultativa; a aplicação funciona se essa chamada falhar |
| Correio | não há servidor SMTP no código atual | não se instala |

Dependências Python de execução: `requirements.txt` e `requirements-postgres.txt`. O `xlrd` está em `requirements.txt` porque a leitura dos ficheiros `.xls` de Affaires e Études o usa em execução. O frontend fica fixado por `frontend/react/package-lock.json`.

Variáveis do serviço, num ficheiro fora do Git, por exemplo `/etc/ralab5/ralab5.env`:

```text
RALAB_ENV=beta
RALAB_APP_VERSION=0.1.0-beta.1
RALAB_DB_ENGINE=postgres
RALAB_DB_PURPOSE=production
RALAB_PRODUCTION_DATABASE_URL=postgresql+psycopg://ralab5:<segredo>@127.0.0.1:5432/ralab5
RALAB_PG_SCHEMAS=core,qsse,security,reference
RALAB_AUTH_MODE=proxy
RALAB_REQUIRE_PROXY_IDENTITY=1
RALAB_PROXY_AUTH_HEADERS=Cf-Access-Authenticated-User-Email
RALAB_ACCESS_TEAM=<nome-da-equipa-cloudflare>
RALAB_ACCESS_AUD=<audiencia-da-aplicacao-de-producao>
RALAB_JWT_SECRET=<segredo-com-pelo-menos-32-bytes>
RALAB_ALLOWED_HOSTS=<nome-publico>
RALAB_ALLOWED_ORIGINS=https://<nome-publico>
RALAB_DOSSIER_MODE=pending
RALAB_STORAGE_ROOT=/var/lib/ralab5/storage
RALAB_AFFAIRES_ROOT=/var/lib/ralab5/storage/affaires
RALAB_DEMANDES_ROOT=/var/lib/ralab5/storage/demandes
RALAB_REFERENCE_STORAGE=/var/lib/ralab5/storage/references
RALAB_QSSE_STORAGE=/var/lib/ralab5/storage/documents/qsse
RALAB5_METROLOGY_STORAGE=/var/lib/ralab5/storage/qualite/metrology
RALAB_NORMES_DEPOT=/var/lib/ralab5/storage/qualite/normes-depot
```

`RALAB_DATABASE_URL` não fica no serviço. O Alembic, no momento da instalação, recebe essa variável só no processo que aplica a estrutura. `RALAB_DB_PURPOSE=production` lê `RALAB_PRODUCTION_DATABASE_URL` e só aceita a base chamada `ralab5`.

Não definir `RALAB_DB_PURPOSE=test`, `RALAB_TEST_DATABASE_URL`, `RALAB_ALLOW_DEV_DATABASE` nem `RALAB_ALLOW_PERSISTENT_TEST_DATABASE`. Não apontar `RALAB_AFFAIRES_ROOT` nem `RALAB_DEMANDES_ROOT` para pastas do posto Windows. A aplicação não lê `.env.postgres` sozinha: a unidade systemd é que fornece o ambiente.

O arranque confirma-se com `GET /api/status`. A resposta já inclui `status`, `frontend_built` e `auth_mode`.

## 3. PostgreSQL de produção

A base de produção é nova, no VPS, e nasce vazia. Não é `ralab5_beta` nem `ralab5_beta_test`, e essas bases locais não são alteradas.

Ordem, quando a instalação for autorizada:

1. Instalar PostgreSQL 16 e limitá-lo a `127.0.0.1:5432`.
2. Criar o papel `ralab5`, sem superutilizador, e a base `ralab5`. O serviço usa `RALAB_DB_PURPOSE=production`.
3. Aplicar Alembic até `0003_install_objects`. A revisão `0001` cria os schemas. A revisão `0002` cria as tabelas a partir de `postgres/structure.sql`. A revisão `0003` cria as três vistas operacionais, os índices das normas e as duas restrições `NOT VALID` já presentes na Beta. Nenhuma revisão copia linhas.
4. Correr a semente `app.services.install_reference_seed`. Ela insere níveis de posto, competências, papéis, a organização inicial, as famílias normativas e os tipos de campanha e de intervenção quando essas chaves ainda não existem. Não cria utilizadores nem affaires.
5. Confirmar que `core.affaires_rst` e `security.users` estão a zero e que os níveis de posto existem.
6. Só depois, e por uma decisão separada, executar a transferência seletiva.

As duas restrições históricas entram como `NOT VALID`, tal como na Beta. Não são validadas e não reconstroem as 79 referências sem pai. O `downgrade` do Alembic não apaga schemas nem tabelas.

O RaLab5 original, sem `RALAB_DB_ENGINE`, continua em SQLite. Na Beta e no VPS a variável fica explícita em `postgres`.

## 4. Transferência seletiva

A classificação já está em `docs/POLITICA_DADOS_PRODUCAO.md`. Esta fase não a altera e não move dados.

Entram quando estiverem confirmados como reais e aprovados:

- affaires e demandes operacionais, com os contactos e os dossiês necessários ao funcionamento;
- utilizadores, níveis de posto e permissões;
- equipamentos, metrologia e o respetivo histórico aprovado;
- QSSE/FNC aprovado;
- referenciais aprovados, através do mecanismo permanente de Affaires, Études, DST e FNC/QSSE, e não por uma cópia cega das tabelas atuais;
- catálogos, modelos, parâmetros e a estrutura de tabelas exigidos pela aplicação;
- documentos cujo registo selecionado aponta para eles.

Ficam de fora enquanto não houver uma confirmação explícita:

- ensaios, amostras, prélèvements, folhas e medições de desenvolvimento;
- campanhas e intervenções, que a política manda avaliar uma a uma;
- estudos ALIZÉ e missões G3 ainda não classificados;
- relatórios, notas e livrables gerados a partir desses ensaios e estudos;
- as 79 relações históricas sem pai;
- linhas de teste `ZZ-BETA` e ficheiros usados só pelos testes.

A transferência futura lê a Beta, escreve na base nova e não apaga a origem. Antes dela, `tools/audit_document_paths.py` classifica os caminhos em leitura. Caminhos absolutos do Windows têm de ser reescritos para `/var/lib/ralab5/storage` no momento da cópia; até lá continuam válidos só neste computador.

### Operação do próximo deployment — affaire 2026-RA-076

Esta operação fica para o deployment seguinte. Nesta fase não há script de migração e o VPS não é contactado. Os cálculos RANDAN continuam na Beta.

Origem: PostgreSQL local `ralab5_beta`, em `127.0.0.1:54329`, schema `core`. Destino: base de produção `ralab5` no VPS, só depois de a base vazia e a semente de instalação existirem. A origem não é apagada. A produção não é substituída por um `pg_dump` da Beta.

No momento da cópia, reler o grafo vivo da referência `2026-RA-076`. Os identificadores abaixo são o estado de 25 de novembro de 2026. Linhas criadas depois na mesma affaire, na mesma demande ou nos mesmos cálculos entram com esse grafo. O resto da Beta fica de fora, incluindo o catálogo `core.alize_material_properties`.

| Registo | Tabela | Identificadores locais | Chave de negócio |
| --- | --- | --- | --- |
| Affaire | `core.affaires_rst` | 187 | `2026-RA-076` |
| Demande | `core.demandes` | 437, `affaire_rst_id` 187 | `2026-SP-D0067` |
| Prestation | `core.demande_prestations` | 10, `demande_id` 437 | `ETUDE_TECHNIQUE` |
| Calculs | `core.calculations` | 107 a 123, `affaire_rst_id` 187, `demande_id` 437 | `2026-CALC-AL-0106` a `2026-CALC-AL-0122` |
| Projetos Alizé | `core.alize_projects` | `calculation_id` 107 a 123 | o cálculo pai |
| Camadas | `core.alize_layers` | 1730, 1731, 1735, 1736, 1740, 1741, 1745, 1746, 1750, 1751 | `calculation_id` + ordem |
| Critérios | `core.alize_criteria` | 1468–1471, 1478–1481, 1488–1491, 1498–1501, 1508–1511 | `calculation_id` + critério |

As hipóteses de materiais estão nas colunas e no `meta_json` das camadas (`module` = Eθ, `e10`, `e_theta`, `eps6`, `b`, `sn`, `kc`, `poisson`). Não estão no catálogo permanente. O tráfego, a plataforma, os parâmetros e os resultados mecânicos estão no JSON de `core.alize_projects`. Os cálculos 107 a 119 continuam sem resultado de gel.

Os cálculos 120 a 123 são a verificação ao gel-dégel. O gel viaja com `gel_json` e com `results_json` do mesmo projeto. O varrimento das espessuras intermédias está em `results_json.gel_balayage`.

| Cálculo | Referência | Objeto | Camadas |
| --- | --- | --- | --- |
| 120 | `2026-CALC-AL-0119` | PL-DCE, camada de forma 60 cm | 1797, 1798 |
| 121 | `2026-CALC-AL-0120` | PL-VAR, camada de forma 60 cm | 1802, 1803 |
| 122 | `2026-CALC-AL-0121` | VL-DCE, camada de forma 60 cm | 1807, 1808 |
| 123 | `2026-CALC-AL-0122` | VL-VAR, camada de forma 47 cm | 1812, 1813 |

As folhas PDF e HTML não estão na base. Estão em `C:\Users\marco\AppData\Local\RaLab5-Beta\fiches\2026-RA-076\`: `2026-RA-076-DCE.pdf`, `2026-RA-076-VAR01.pdf` a `VAR04.pdf`, `2026-RA-076-DURON-A65.pdf`, `A75.pdf`, `B75.pdf`, `B85.pdf`, `C60.pdf`, `D60.pdf`, `D70.pdf`, `2026-RA-076-VARIANTE-RETENUE.pdf`, e as folhas de gel `2026-RA-076-GEL-PL-DCE`, `GEL-PL-VAR`, `GEL-VL-DCE`, `GEL-VL-VAR`, em PDF e em HTML. O `dossier_path` da affaire está vazio: o modo de dossier local continua `pending`.

Os cálculos 112 a 118 são as variantes do varrimento GB4 0/14 DURON SEC. O cálculo 119, referência `2026-CALC-AL-0118`, é a estrutura retida: 6 cm BBSG3 0/10 + 8 cm GB4 0/14 DURON SEC / PF2 50 MPa, camadas locais 1790 e 1791. E15 = Eθ = 14 024 MPa, E10 = 18 231,2 MPa, ε6 = 111 µdéf, fora do catálogo. A espessura de GB4 fica fixada em 8 cm. Estes registos permanecem no grafo da affaire 187, com os cálculos 107 a 111. Os resultados mecânicos do cálculo 119 não foram recalculados.

Regras da cópia, quando ela for executada:

- Copiar só este grafo e os documentos que estes registos apontam.
- Conservar as relações ao atribuir novos identificadores de produção: affaire, depois demande e prestation, depois cálculos, depois projetos, camadas e critérios.
- Recusar a cópia de uma chave de negócio que já exista em produção. Não atualizar nem apagar a linha de produção.
- Não reutilizar os identificadores locais como identificadores de produção e não repor as sequências da produção a partir da Beta.
- Não copiar `core.alize_material_properties`.
- Reescrever um caminho Windows de documento para `/var/lib/ralab5/storage` só no destino.

## 5. Armazenamento documental

Medição atual da árvore Beta, sem abrir nem copiar ficheiros:

| Pasta | Tamanho aproximado | Uso na produção |
| --- | --- | --- |
| `storage/documents` | 401 MB | documentos ligados aos registos selecionados |
| `storage/plans` | 59 MB | planos ligados aos registos selecionados |
| `storage/qualite` | 29 MB | metrologia e qualidade |
| `storage/references` | 28 MB | Excel de Affaires e Études depois de aprovados |
| `storage/qsse` | 14 MB | livros FNC/QSSE aprovados |
| `storage/feuilles_photos` | 2,5 MB | fotografias de folhas selecionadas |
| `storage/essais_photos` | 1,3 MB | fotografias de ensaios selecionados |
| `backend/current_fastapi/data/*.db` | 181 MB | origem SQLite local; não é a base do VPS |
| `storage/exports` e `storage/templates` | vazias | pastas da aplicação, criadas vazias no servidor |
| `storage/ralab3.db`, `ralab4.db`, `ralab5.db`, `ralab_rebuilt_final.db` | vazios | não vão para o servidor |

A cópia futura segue o registo, não a pasta inteira. Um ficheiro sem registo selecionado, um Excel de teste e um livrable gerado a partir de dados não confirmados ficam na Beta.

## 6. Cópias e recuperação

Antes de cada transferência e de cada atualização de estrutura:

1. `pg_dump --format=custom` da base de produção.
2. Cópia consistente de `/var/lib/ralab5/storage`.
3. Guardar as duas cópias em `/var/lib/ralab5/backups` e, no mesmo dia, fora do VPS.

Rotina depois da entrada em serviço: cópia diária, conservação local de 14 dias, e uma cópia fora do servidor. Um ensaio de restauração numa base temporária faz parte da aceitação; não se ensaia em cima da base de serviço.

A recuperação de uma versão da aplicação é voltar a ligação `current` para a pasta anterior e reiniciar o serviço. A recuperação dos dados é restaurar o `pg_dump` e a pasta `storage` feitos imediatamente antes da mudança. O `downgrade` do Alembic não substitui essa cópia, porque não remove tabelas.

## 7. Instalação, quando for autorizada

Ainda não é executada.

1. Criar o VPS Linux e entrar por SSH com chave. O acesso dos utilizadores ao RaLab5 não usa essa porta.
2. Instalar PostgreSQL 16, Python 3.12, Node.js 20, `cloudflared` e as bibliotecas de compilação necessárias ao `numpy` e ao `scipy`.
3. Criar o utilizador de sistema `ralab5`, sem acesso de superutilizador à base.
4. Criar `/opt/ralab5/releases`, `/var/lib/ralab5/storage` e `/var/lib/ralab5/backups`.
5. Colocar o commit escolhido em `/opt/ralab5/releases/<commit>` e apontar `/opt/ralab5/current` para ele.
6. Ligar `<release>/storage` a `/var/lib/ralab5/storage`.
7. Criar o ambiente virtual e instalar `requirements.txt`, `requirements-postgres.txt` e `xlrd`.
8. Construir o frontend com `npm ci` e `npm run build`.
9. Escrever `/etc/ralab5/ralab5.env` com os valores da secção 2. O ficheiro fica legível só pelo utilizador do serviço.
10. Criar a base vazia e aplicar Alembic, como na secção 3.
11. Instalar `ralab5.service` com `Restart=on-failure`, `User=ralab5`, diretório `/opt/ralab5/current/backend/current_fastapi` e o comando `uvicorn api_main:app --host 127.0.0.1 --port 8010 --proxy-headers --forwarded-allow-ips 127.0.0.1`.
12. Confirmar `GET http://127.0.0.1:8010/api/status` no próprio VPS: `frontend_built` verdadeiro e `auth_mode` igual a `proxy`.
13. Só então criar o túnel e a política Cloudflare Access. Até esse momento o serviço não tem nome público.

Nesta preparação não há unidade systemd instalada nem túnel criado.

## 8. Atualização de uma versão já instalada

1. Copiar a base e o armazenamento.
2. Colocar o commit novo numa pasta nova em `/opt/ralab5/releases`.
3. Repetir o ambiente Python, a instalação das dependências e `npm run build`.
4. Ligar a `storage` da pasta nova ao mesmo `/var/lib/ralab5/storage`.
5. Aplicar `alembic upgrade heads`. As revisões acrescentam estrutura. `0013` e `0014` removem só as tabelas históricas `pmt_*` e `core.essais_terrain`, se não restar uma dependência inesperada. Utilizadores, affaires, `core.essais` e documentos ficam.
6. Apontar `/opt/ralab5/current` para a pasta nova e reiniciar `ralab5.service`.
7. Verificar `/api/status` e um percurso real: login pela Cloudflare, uma affaire, uma demande e uma atualização permanente num ficheiro aprovado.

Se a aplicação nova falhar e a estrutura não tiver mudado, a ligação `current` volta à pasta anterior e o serviço reinicia. Se a estrutura tiver mudado, a recuperação dos dados é a cópia feita no passo 1. Os módulos G3, nivelamentos, planos, ensaios e relatórios podem evoluir nestes mesmos passos, sem serem condição para publicar a versão atual.

## 9. Checklist de segurança

- O RaLab5 original não entra no servidor e não é modificado no posto.
- As bases SQLite locais, `ralab5_beta` e `ralab5_beta_test` não são modificadas por esta preparação.
- A base do VPS escuta só em `127.0.0.1`.
- A API escuta só em `127.0.0.1`; o HTTPS termina na Cloudflare.
- `RALAB_AUTH_MODE` no servidor é `proxy`, nunca `passwordless`.
- O segredo JWT tem pelo menos 32 bytes e não fica no Git.
- A palavra-passe do papel PostgreSQL não fica no Git.
- `RALAB_DB_PURPOSE=test` não existe no servidor.
- A política Cloudflare Access limita os utilizadores antes da aplicação.
- Em produção, o cabeçalho de email só é aceite quando o JWT Cloudflare Access tem a assinatura, o emissor e a audiência da aplicação de produção.
- O armazenamento e as cópias pertencem ao utilizador `ralab5` e não são servidos fora dos caminhos que a aplicação já expõe.
- Não se apagam documentos nem registos para preparar o servidor.
- A primeira publicação pode entrar em serviço com as tabelas operacionais vazias. A transferência seletiva é uma decisão posterior.

## 10. Recursos do VPS

Medida atual a conservar: cerca de 530 MB de ficheiros em `storage` e 181 MB de SQLite. A base PostgreSQL correspondente, as cópias locais e o crescimento dos documentos pedem margem larga em relação a esse volume.

| Recurso | Mínimo para ensaiar o serviço | Recomendado para o uso atual |
| --- | --- | --- |
| Sistema | Debian 12 ou Ubuntu 24.04 LTS | Ubuntu 24.04 LTS |
| Processador | 2 vCPU | 4 vCPU |
| Memória | 4 GB | 8 GB |
| Disco | 40 GB | 80 GB SSD |
| Rede | saída para a Cloudflare | a mesma, sem portas públicas da aplicação |

Os 8 GB cobrem PostgreSQL 16, um processo uvicorn e as importações Excel com `pandas`, além de `numpy` e `scipy`, que já fazem parte da aplicação. O disco de 80 GB cobre o sistema, várias versões do código, a base, o armazenamento e duas semanas de cópias locais. O preço do catálogo OVHcloud fica para o momento em que a criação do VPS for autorizada.
