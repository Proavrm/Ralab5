# Ordem da futura instalação OVHcloud

Este pacote prepara a instalação. Nenhum script foi executado no posto nem num servidor. Todos recusam arrancar sem `--confirm-future-install` e sem Linux. Não criam o VPS, não abrem túnel e não copiam dados da Beta.

A Beta local continua com `RALAB_DB_PURPOSE=development` e `RALAB_ALLOW_DEV_DATABASE=1`. Essa combinação não entra no servidor.

## Ordem, quando a instalação for autorizada

1. Criar o VPS Ubuntu 24.04, com acesso SSH por chave. Não publicar as portas 5432 nem 8010.
2. No servidor, correr `install-dependencies.sh --confirm-future-install`.
3. Colocar o commit em `/opt/ralab5/releases/<commit>` e apontar `/opt/ralab5/current` para essa pasta.
4. Criar o ambiente Python, instalar `requirements.txt` e `requirements-postgres.txt`, e construir o frontend com `npm ci` e `npm run build`.
5. Correr `layout-storage.sh --confirm-future-install`. A pasta da versão fica ligada a `/var/lib/ralab5/storage`.
6. Copiar `ralab5.env.example` para `/etc/ralab5/ralab5.env`, substituir os marcadores `CHANGE_ME` no servidor e deixar o ficheiro no modo `600`, dono `ralab5`.
7. Aplicar `postgres/listen-local.conf` para o PostgreSQL escutar só em `localhost:5432`.
8. Correr `init-postgres.sh --confirm-future-install`. O script lê a palavra-passe em `/etc/ralab5/ralab5.env` e não a escreve na linha de comandos nem nos registos. O Alembic aplica `0001`, `0002` e `0003`. A semente acrescenta os referenciais mínimos. `core.affaires_rst` e `security.users` ficam a zero.
9. Instalar `ralab5.service` e iniciar o serviço.
10. Correr `verify.sh --confirm-future-install` e, no servidor, `vps-acceptance.sh --confirm-future-install`.
11. Só numa autorização seguinte: criar o túnel com `cloudflared.config.example.yml` e a política Cloudflare Access. Até lá o serviço não tem nome público.

Não correr `tools/init_security_db.py` no servidor. Esse comando semeia utilizadores de demonstração.

## Base

| Camada | O que é | Quando entra |
| --- | --- | --- |
| Estrutura | Schemas, tabelas, índices, sequências, vistas e as duas restrições `NOT VALID` | `alembic upgrade heads`, sem linhas operacionais |
| Referenciais de instalação | Níveis de posto, níveis de competência, papéis, permissões, regiões, agências, laboratórios SP e PDC, famílias normativas, tipos de campanha e de intervenção | `install_reference_seed`, só quando a chave ainda não existe |
| Dados de referência a transferir mais tarde | Normas, equipamentos, metrologia, catálogos completos e parâmetros aprovados além dos valores de instalação | decisão separada, pela política de dados |
| Dados operacionais | affaires, demandes, utilizadores, equipamentos, metrologia e QSSE aprovados, com os documentos que esses registos apontam | decisão separada; a origem não é apagada |
| Desenvolvimento | ensaios, amostras, folhas, medições, campanhas e intervenções por avaliar, ALIZÉ, G3, relatórios gerados desses dados, linhas `ZZ-BETA` e ficheiros de teste | não entram |

`RALAB_DB_PURPOSE=production` só aceita a base chamada `ralab5`. Recusa `ralab5_beta`, `ralab5_beta_test` e `RALAB_ALLOW_DEV_DATABASE`.

## Cópias

Depois da entrada em serviço, `backup.sh` corre uma vez por dia:

1. `pg_dump --format=custom` da base `ralab5`, numa só fotografia.
2. Arquivo de `/var/lib/ralab5/storage`.
3. Cópia de `/etc/ralab5/ralab5.env` e, quando existir, da unidade `ralab5.service`.
4. `SHA256SUMS` desses ficheiros.
5. Apaga pastas locais com mais de 14 dias.

A verificação lê o índice do `pg_dump`, lista o arquivo e confirma as somas. A pasta da cópia fica no modo 700, dono `ralab5`, e o `postgres` não a percorre. `restore.sh` em modo `check` copia só o dump para um ficheiro temporário em `/tmp`, modo 600 e dono `postgres`, restaura `ralab5_restore_check`, abre os documentos numa pasta temporária e apaga o ficheiro temporário. A base `ralab5` só é substituída com o argumento `replace-service`.

Se `RALAB_BACKUP_OFFSITE` for uma pasta local, a mesma cópia é duplicada para lá. Um disco montado ou uma pasta sincronizada pode ocupar esse lugar mais tarde. Nenhum serviço externo fica configurado.

## Atualização

`update-release.sh --confirm-future-install <commit> <arquivo.tar.gz>` faz a cópia, instala a versão nova noutra pasta, mantém a mesma `storage`, aplica o Alembic, repete a semente sem substituir referenciais já gravados e reinicia o serviço. Se o Alembic ou a semente falharem, a ligação `current` volta à pasta anterior. Se a estrutura já tiver mudado, a recuperação dos dados é a cópia feita no início do comando.

## Autenticação

O serviço usa `proxy` e `RALAB_REQUIRE_PROXY_IDENTITY=1`. Em produção a identidade vem do JWT Cloudflare Access: a assinatura é verificada com as chaves de `https://<RALAB_ACCESS_TEAM>.cloudflareaccess.com` e a audiência tem de ser `RALAB_ACCESS_AUD`. Um cabeçalho de email sem esse JWT, ou um JWT de outra aplicação, não autentica. Estas duas variáveis ficam só em `/etc/ralab5/ralab5.env`. A Beta local não as define e continua a aceitar o cabeçalho do túnel de teste. O modo `passwordless` não entra no ficheiro de produção.

## O que está pronto

- Ordem, unidade systemd, exemplo de ambiente, escuta local do PostgreSQL e exemplo de túnel.
- Scripts de dependências, armazenamento, estrutura vazia, cópia, restauração, atualização e verificação.
- A aplicação distingue a base de produção `ralab5` das bases locais da Beta.

## O que falta antes de instalar

- Confirmar o commit que será o primeiro release.
- Decidir o nome público e a lista de emails da Cloudflare Access.
- Escolher a pasta de `RALAB_BACKUP_OFFSITE`, se a cópia tiver de sair do disco do VPS.
- Depois da base `ralab5` vazia, transferir só o grafo da affaire `2026-RA-076` descrito em `docs/PREPARACAO_DEPLOYMENT_OVHCLOUD.md`, secção 4. Sem script nesta fase, sem contactar o VPS agora, sem substituir dados já presentes em produção.

## O que só o VPS pode validar

- A instalação dos pacotes, a escuta em `127.0.0.1` e o arranque do systemd.
- O login real através da Cloudflare Access.
- O ensaio `restore.sh ... check` com os utilizadores reais `ralab5` e `postgres`, e a cópia para `RALAB_BACKUP_OFFSITE`.

A comparação da estrutura vazia com a Beta foi feita no PostgreSQL local. O script `vps-acceptance.sh` repete as verificações de serviço no futuro VPS.
