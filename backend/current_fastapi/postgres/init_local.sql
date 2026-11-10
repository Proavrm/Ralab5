-- PostgreSQL local da RaLab5 Beta, para uma instalação Windows nativa.
-- Executar com psql como superutilizador, depois de definir a palavra-passe local.
-- Não copia dados SQLite. Os schemas ficam vazios.
-- A base de desenvolvimento é ralab5_beta. A base de testes é ralab5_beta_test.

CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS qsse;
CREATE SCHEMA IF NOT EXISTS security;
CREATE SCHEMA IF NOT EXISTS reference;
