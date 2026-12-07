# IMP12 — Lot B1 — Schéma atelier et installation

7 décembre 2026, 21h39, Europe/Paris. Le contrôle de schéma ci-dessous a précédé l'installation.

## Installation du 7 décembre 2026, 22h02, Europe/Paris

La migration a été appliquée sur `ralab5_beta` par `scripts\ralab5_officiel.ps1 -Action Migrate -Revision 0037_atelier_plans_b1`. Alembic a exécuté seulement `0029_impl_spatial -> 0037_atelier_plans_b1`. `0028_core_point_metier` n'est pas appliquée. Le lot B2 n'est pas commencé. Le VPS n'a pas été modifié. La recette fonctionnelle manuelle reste à faire : le lot n'est pas déclaré validé.

Sauvegarde hors dépôt, avant la migration :

`%LOCALAPPDATA%\RaLab5-atelier-b1-2026-12-07-2200\ralab5_beta-avant-0037.dump`

- 3 633 178 octets.
- SHA-256 `bcf81fee60f7aec9c0e7f36e2139add810d2d8766126c035301f59795ba7c528`.
- Restauration vérifiée dans `ralab5_beta_tmp_atelier_b1_avant` : révisions `0029_impl_spatial`, `0035_ftp_catalogue_informations` et `0036_pin_security`, mêmes comptes et mêmes contraintes du schéma `implantation`. Cette base a été supprimée. `ralab5_beta` n'a pas été écrasée par la restauration.

Révisions après installation : `0035_ftp_catalogue_informations`, `0036_pin_security`, `0037_atelier_plans_b1`. Les huit tables `atelier` sont présentes, avec 43 contraintes et 23 index. Les comptes `implantation` sont inchangés : point 36, restitution 1, restitution_point 11, plan_general 1, calque 35, referentiel 5, representation 7, revision 14, groupe 5, calage 15, repere 14. `implantation.calque` conserve `revision_id`.

Commit du lot : `e26003c3fd185d00c429ab12a21eeb9ef7e933a4`. Le serveur officiel a été reconstruit puis redémarré. `GET /api/status` au démarrage de 22h02, Europe/Paris : commit `e26003c3fd18`, empreinte frontend `10f83f9233212372`, empreinte backend `999cc212f454fc67`. L'indicateur de modifications locales reste vrai à cause de fichiers hors lot, non commités. L'atelier servi est `https://ralab5-test.ralaboratory.com/atelier/plans`. L'ancien menu Plans & Calage et le PMT restent dans l'interface.

## Séparation du schéma

Le module nouveau occupe le schéma `atelier`. Les instructions créent les objets ; elles n'utilisent pas `CREATE TABLE IF NOT EXISTS`.

- `atelier.espace`
- `atelier.source_image`
- `atelier.referentiel_spatial`
- `atelier.plan`
- `atelier.plan_revision`
- `atelier.calque`
- `atelier.calage_valide`
- `atelier.vue_travail`

Les fonctions, triggers, contraintes et clés du module pointent vers ce schéma. `atelier.espace.affaire_rst_id` référence `core.affaires_rst(id)`. Un index unique partiel n'autorise qu'un espace métier par affaire. Les espaces libres restent sans affaire.

Les tables du schéma `implantation` ne sont ni créées, ni modifiées, ni lues par le nouveau DDL. Les comptes historiques du service continuent de lire `implantation.point` et `implantation.restitution`.

## Protections ajoutées

Une révision `publiee` refuse les mises à jour et les suppressions. Elle refuse aussi l'ajout d'un calque ou d'un calage dans une transaction ultérieure. La constitution et la publication restent une seule transaction : le service insère la révision publiée, puis ses calques et ses calages, avant le commit. La connexion applicative entoure chaque instruction d'un point de sauvegarde ; la protection reconnaît cette transaction encore en cours, y compris ses points de sauvegarde. Après le commit, la révision et les fichiers sources qu'elle utilise deviennent immuables. Le nom d'une source peut encore changer. Son empreinte, son chemin, ses dimensions, son type et son espace ne le peuvent plus dès qu'une révision publiée s'en sert.

Un référentiel `fixe` exige une origine. Cette origine est un calque du plan général du même espace. La suppression de ce calque est refusée tant que le lien existe. L'annulation autorisée retire l'état fixé et l'origine ensemble, puis peut supprimer le calque. L'identifiant du référentiel et son origine ne sont pas réattribués lors de la publication.

Un plan spécifique publié exige une révision générale publiée du même espace. Un plan général n'a pas de référence vers une autre révision. Le calque mobile et le calque de référence d'un calage appartiennent à la révision du calage. Une source appartient à l'espace du plan qui l'emploie.

Un recadrage est entièrement vide ou entièrement renseigné, à l'intérieur des dimensions natives. Les échelles nulles ou négatives, `NaN` et les infinis sont refusés sur les transformations, les recadrages et la vue. Les valeurs importées du JSON de Vienne sont conservées.

La vue de travail a pour clé le plan et l'utilisateur. Deux utilisateurs conservent chacun la leur. Elle ne modifie ni les calques ni la révision publiée. L'API prend l'identifiant dans le jeton de session.

## Migration Alembic

Le SQL est recopié dans `backend/current_fastapi/alembic/versions/0037_atelier_plans_b1.py`. La révision n'importe pas le service. Son parent reste `0029_impl_spatial`. `downgrade` lève `RuntimeError`.

Lecture de `alembic_version` sur `ralab5_beta`, le 7 décembre 2026 à 21h39, Europe/Paris, avant l'installation. La base officielle portait trois têtes, et `atelier.calque` y était absent :

| Révision appliquée | Parent dans les fichiers |
| --- | --- |
| `0029_impl_spatial` | `0026_impl_rev_nom` |
| `0035_ftp_catalogue_informations` | `0034_ftp_dossier_documentaire` |
| `0036_pin_security` | `0018_signature_pin` |

`0028_core_point_metier` reste dans les fichiers, parent `0017_ftp_extraction_documentaire`, et n'est pas appliquée.

## Recette sur une restauration de ralab5_beta

La base officielle a été copiée avec `pg_dump` puis `pg_restore` dans `ralab5_beta_tmp_atelier_b1_mig`. Cette copie contient les tables et les données du module Implantation. Alembic a ensuite exécuté `upgrade 0037_atelier_plans_b1` sur cette copie seule. La base temporaire a été supprimée à la fin de l'essai.

Avant la migration, la copie portait les mêmes têtes que la base officielle. Après :

| Révision | Présence |
| --- | --- |
| `0035_ftp_catalogue_informations` | conservée |
| `0036_pin_security` | conservée |
| `0029_impl_spatial` | remplacée comme tête de sa branche par `0037_atelier_plans_b1` |
| `0037_atelier_plans_b1` | appliquée par Alembic |

Les colonnes, contraintes et index du schéma `implantation` sont identiques avant et après. Les comptes aussi :

| Table `implantation` | Compte |
| --- | --- |
| `point` | 36 |
| `restitution` | 1 |
| `restitution_point` | 11 |
| `plan_general` | 1 |
| `calque` | 35 |
| `referentiel` | 5 |
| `representation` | 7 |
| `revision` | 14 |
| `groupe` | 5 |
| `calage` | 15 |
| `repere` | 14 |

Le schéma `atelier` créé par Alembic porte 43 contraintes et 23 index. Les essais ont refusé, sur cette copie :

- un second espace pour la même affaire, et une affaire absente de `core.affaires_rst` ;
- une source portant le même nom dans le même espace ;
- une source ou une origine rattachée à un autre espace ;
- une échelle `NaN` ou infinie, un recadrage partiel, un recadrage plus grand que l'image ;
- un référentiel fixé sans origine, et la suppression du calque d'origine tant qu'il est lié ;
- l'ajout d'un calque, l'ajout d'un calage, la modification d'un calque et la suppression d'une révision déjà publiée ;
- la modification de l'empreinte d'une source utilisée par une révision publiée, et sa suppression ;
- un calage dont le calque mobile appartient à une autre révision ;
- une référence de plan général sur un plan général, une révision spécifique publiée sans référence générale publiée, et une référence vers un brouillon ;
- deux vues du même plan pour deux utilisateurs, qui restent distinctes et laissent la géométrie du calque inchangée.

L'exercice de service, sur la même copie puis sur une base temporaire vide de l'ancien module, a fixé une image seule, conservé son recadrage, calé deux images à l'échelle 2, déplacé le groupe, lié un plan spécifique et importé le JSON de Vienne en conservant x, y, rotation, échelle et recadrage. La publication de cette révision s'est faite dans la transaction du service. Une vue enregistrée ensuite n'a pas déplacé le calque publié.

Pytest `tests/test_atelier_b1.py` : 5 essais réussis en 11,48 s. Le fichier de migration est comparé au SQL du service au moment de cette livraison ; Alembic exécute la copie figée dans la révision. Le parcours Chromium déjà enregistré n'a pas été rejoué : aucun écran n'a changé.

## SQL intégral figé dans `0037_atelier_plans_b1`

Les instructions ci-dessous sont celles exécutées par Alembic, dans cet ordre, chacune séparément.

```sql
CREATE SCHEMA atelier

CREATE FUNCTION atelier.valeur_finie(valeur double precision)
RETURNS boolean
LANGUAGE sql
IMMUTABLE
SET search_path = pg_catalog
AS $$
    SELECT CASE
        WHEN valeur <> 'NaN'::double precision
         AND valeur <> 'Infinity'::double precision
         AND valeur <> '-Infinity'::double precision
        THEN true
        ELSE false
    END
$$

CREATE TABLE atelier.espace (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    kind text NOT NULL,
    affaire_rst_id bigint,
    nom text NOT NULL,
    write_version bigint NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by text NOT NULL,
    CONSTRAINT espace_kind CHECK (kind IN ('libre', 'affaire')),
    CONSTRAINT espace_affaire CHECK (
        (kind = 'libre' AND affaire_rst_id IS NULL)
        OR (kind = 'affaire' AND affaire_rst_id IS NOT NULL)
    ),
    CONSTRAINT espace_affaire_reelle
        FOREIGN KEY (affaire_rst_id) REFERENCES core.affaires_rst (id) ON DELETE RESTRICT
)

CREATE UNIQUE INDEX espace_une_affaire
    ON atelier.espace (affaire_rst_id) WHERE affaire_rst_id IS NOT NULL

CREATE TABLE atelier.source_image (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    espace_id bigint NOT NULL REFERENCES atelier.espace (id) ON DELETE CASCADE,
    nom text NOT NULL,
    media_type text NOT NULL,
    largeur_native integer NOT NULL,
    hauteur_native integer NOT NULL,
    empreinte_sha256 text NOT NULL,
    stockage_chemin text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT source_media CHECK (media_type IN ('png', 'jpeg', 'webp', 'gif')),
    CONSTRAINT source_dimensions CHECK (largeur_native > 0 AND hauteur_native > 0),
    CONSTRAINT source_empreinte CHECK (empreinte_sha256 ~ '^[0-9a-f]{64}$')
)

CREATE UNIQUE INDEX source_image_nom_espace
    ON atelier.source_image (espace_id, lower(nom))

CREATE TABLE atelier.plan (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    espace_id bigint NOT NULL REFERENCES atelier.espace (id) ON DELETE CASCADE,
    kind text NOT NULL,
    nom text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT plan_kind CHECK (kind IN ('general', 'specifique'))
)

CREATE UNIQUE INDEX plan_nom_espace
    ON atelier.plan (espace_id, lower(nom))

CREATE UNIQUE INDEX plan_un_general
    ON atelier.plan (espace_id) WHERE kind = 'general'

CREATE TABLE atelier.plan_revision (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    plan_id bigint NOT NULL REFERENCES atelier.plan (id) ON DELETE CASCADE,
    numero integer NOT NULL,
    etat text NOT NULL,
    description text NOT NULL DEFAULT '',
    referentiel_fixe boolean NOT NULL DEFAULT false,
    plan_general_revision_id bigint REFERENCES atelier.plan_revision (id) ON DELETE RESTRICT,
    ref_visible boolean NOT NULL DEFAULT true,
    ref_opacite double precision NOT NULL DEFAULT 0.6,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by text NOT NULL,
    CONSTRAINT revision_etat CHECK (etat IN ('brouillon', 'publiee')),
    CONSTRAINT revision_numero CHECK (numero >= 0),
    CONSTRAINT revision_opacite CHECK (
        ref_opacite >= 0 AND ref_opacite <= 1 AND atelier.valeur_finie(ref_opacite)
    ),
    UNIQUE (plan_id, numero)
)

CREATE UNIQUE INDEX plan_revision_un_brouillon
    ON atelier.plan_revision (plan_id) WHERE etat = 'brouillon'

CREATE INDEX plan_revision_reference
    ON atelier.plan_revision (plan_general_revision_id)

CREATE TABLE atelier.referentiel_spatial (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    espace_id bigint NOT NULL UNIQUE REFERENCES atelier.espace (id) ON DELETE CASCADE,
    etat text NOT NULL DEFAULT 'non_fixe',
    origine_calque_id bigint,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT referentiel_etat CHECK (etat IN ('non_fixe', 'fixe')),
    CONSTRAINT referentiel_origine CHECK (
        etat = 'non_fixe' OR origine_calque_id IS NOT NULL
    )
)

CREATE TABLE atelier.calque (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    plan_revision_id bigint NOT NULL REFERENCES atelier.plan_revision (id) ON DELETE CASCADE,
    source_id bigint NOT NULL REFERENCES atelier.source_image (id) ON DELETE RESTRICT,
    ordre integer NOT NULL,
    nom text NOT NULL,
    x double precision NOT NULL DEFAULT 0,
    y double precision NOT NULL DEFAULT 0,
    rotation_deg double precision NOT NULL DEFAULT 0,
    scale double precision NOT NULL,
    crop_x double precision,
    crop_y double precision,
    crop_w double precision,
    crop_h double precision,
    opacity double precision NOT NULL DEFAULT 1,
    visible boolean NOT NULL DEFAULT true,
    locked boolean NOT NULL DEFAULT false,
    validated boolean NOT NULL DEFAULT false,
    origin boolean NOT NULL DEFAULT false,
    composante text,
    ancre boolean NOT NULL DEFAULT false,
    reprise boolean NOT NULL DEFAULT false,
    CONSTRAINT calque_scale CHECK (scale > 0 AND atelier.valeur_finie(scale)),
    CONSTRAINT calque_position CHECK (
        atelier.valeur_finie(x) AND atelier.valeur_finie(y) AND atelier.valeur_finie(rotation_deg)
    ),
    CONSTRAINT calque_opacity CHECK (
        opacity >= 0 AND opacity <= 1 AND atelier.valeur_finie(opacity)
    ),
    CONSTRAINT calque_crop CHECK (
        (crop_x IS NULL AND crop_y IS NULL AND crop_w IS NULL AND crop_h IS NULL)
        OR (
            crop_x >= 0 AND crop_y >= 0 AND crop_w > 0 AND crop_h > 0
            AND atelier.valeur_finie(crop_x) AND atelier.valeur_finie(crop_y)
            AND atelier.valeur_finie(crop_w) AND atelier.valeur_finie(crop_h)
        )
    )
)

CREATE UNIQUE INDEX calque_nom_revision
    ON atelier.calque (plan_revision_id, lower(nom))

CREATE INDEX calque_revision
    ON atelier.calque (plan_revision_id)

CREATE INDEX calque_source
    ON atelier.calque (source_id)

ALTER TABLE atelier.referentiel_spatial
    ADD CONSTRAINT referentiel_origine_calque
    FOREIGN KEY (origine_calque_id) REFERENCES atelier.calque (id) ON DELETE RESTRICT

CREATE INDEX referentiel_origine_calque_idx
    ON atelier.referentiel_spatial (origine_calque_id)

CREATE TABLE atelier.calage_valide (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    plan_revision_id bigint NOT NULL REFERENCES atelier.plan_revision (id) ON DELETE CASCADE,
    calque_mobile_id bigint NOT NULL REFERENCES atelier.calque (id) ON DELETE CASCADE,
    calque_reference_id bigint REFERENCES atelier.calque (id) ON DELETE RESTRICT,
    reference_plan_general boolean NOT NULL DEFAULT false,
    paires jsonb NOT NULL,
    x double precision NOT NULL,
    y double precision NOT NULL,
    rotation_deg double precision NOT NULL,
    scale double precision NOT NULL,
    rms double precision NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    created_by text NOT NULL,
    CONSTRAINT calage_scale CHECK (scale > 0 AND atelier.valeur_finie(scale)),
    CONSTRAINT calage_finie CHECK (
        atelier.valeur_finie(x) AND atelier.valeur_finie(y)
        AND atelier.valeur_finie(rotation_deg) AND atelier.valeur_finie(rms)
    ),
    CONSTRAINT calage_reference CHECK (
        (reference_plan_general AND calque_reference_id IS NULL)
        OR (NOT reference_plan_general AND calque_reference_id IS NOT NULL)
    )
)

CREATE INDEX calage_revision
    ON atelier.calage_valide (plan_revision_id)

CREATE INDEX calage_mobile
    ON atelier.calage_valide (calque_mobile_id)

CREATE INDEX calage_reference_calque
    ON atelier.calage_valide (calque_reference_id)

CREATE TABLE atelier.vue_travail (
    plan_id bigint NOT NULL REFERENCES atelier.plan (id) ON DELETE CASCADE,
    utilisateur text NOT NULL,
    zoom double precision NOT NULL DEFAULT 1,
    centre_x double precision NOT NULL DEFAULT 0,
    centre_y double precision NOT NULL DEFAULT 0,
    rotation_deg double precision NOT NULL DEFAULT 0,
    PRIMARY KEY (plan_id, utilisateur),
    CONSTRAINT vue_zoom CHECK (zoom > 0 AND atelier.valeur_finie(zoom)),
    CONSTRAINT vue_finie CHECK (
        atelier.valeur_finie(centre_x)
        AND atelier.valeur_finie(centre_y)
        AND atelier.valeur_finie(rotation_deg)
    )
)

CREATE FUNCTION atelier.proteger_revision_publiee()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $atelier$
DECLARE
    etat_revision text;
    meme_transaction boolean;
BEGIN
    IF TG_TABLE_NAME = 'plan_revision' THEN
        IF TG_OP = 'INSERT' THEN
            RETURN NEW;
        END IF;
        IF OLD.etat = 'publiee' THEN
            RAISE EXCEPTION 'révision publiée immuable';
        END IF;
        IF TG_OP = 'DELETE' THEN
            RETURN OLD;
        END IF;
        RETURN NEW;
    END IF;

    IF TG_OP = 'UPDATE' OR TG_OP = 'DELETE' THEN
        SELECT revision.etat, pg_xact_status(revision.xmin::text::xid8) = 'in progress'
          INTO etat_revision, meme_transaction
          FROM atelier.plan_revision AS revision
         WHERE revision.id = OLD.plan_revision_id;
        IF etat_revision = 'publiee' AND NOT COALESCE(meme_transaction, false) THEN
            RAISE EXCEPTION 'révision publiée immuable';
        END IF;
    END IF;

    IF TG_OP = 'INSERT' OR TG_OP = 'UPDATE' THEN
        SELECT revision.etat, pg_xact_status(revision.xmin::text::xid8) = 'in progress'
          INTO etat_revision, meme_transaction
          FROM atelier.plan_revision AS revision
         WHERE revision.id = NEW.plan_revision_id;
        IF etat_revision = 'publiee' AND NOT COALESCE(meme_transaction, false) THEN
            RAISE EXCEPTION 'ajout interdit sur une révision publiée';
        END IF;
    END IF;

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$atelier$

CREATE FUNCTION atelier.proteger_source_publiee()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $atelier$
DECLARE
    utilisee boolean;
BEGIN
    SELECT EXISTS (
        SELECT 1
          FROM atelier.calque AS calque
          JOIN atelier.plan_revision AS revision ON revision.id = calque.plan_revision_id
         WHERE calque.source_id = OLD.id
           AND revision.etat = 'publiee'
    ) INTO utilisee;
    IF utilisee THEN
        IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'source utilisée par une révision publiée';
        END IF;
        IF NEW.empreinte_sha256 IS DISTINCT FROM OLD.empreinte_sha256
           OR NEW.stockage_chemin IS DISTINCT FROM OLD.stockage_chemin
           OR NEW.largeur_native IS DISTINCT FROM OLD.largeur_native
           OR NEW.hauteur_native IS DISTINCT FROM OLD.hauteur_native
           OR NEW.media_type IS DISTINCT FROM OLD.media_type
           OR NEW.espace_id IS DISTINCT FROM OLD.espace_id
        THEN
            RAISE EXCEPTION 'source utilisée par une révision publiée';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$atelier$

CREATE FUNCTION atelier.controler_origine_referentiel()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $atelier$
DECLARE
    espace_origine bigint;
    kind_plan text;
BEGIN
    IF NEW.origine_calque_id IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT plan.espace_id, plan.kind
      INTO espace_origine, kind_plan
      FROM atelier.calque AS calque
      JOIN atelier.plan_revision AS revision ON revision.id = calque.plan_revision_id
      JOIN atelier.plan AS plan ON plan.id = revision.plan_id
     WHERE calque.id = NEW.origine_calque_id;
    IF espace_origine IS NULL
       OR espace_origine IS DISTINCT FROM NEW.espace_id
       OR kind_plan IS DISTINCT FROM 'general'
    THEN
        RAISE EXCEPTION 'origine hors de l''espace';
    END IF;
    RETURN NEW;
END;
$atelier$

CREATE FUNCTION atelier.controler_reference_plan()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $atelier$
DECLARE
    kind_plan text;
    espace_plan bigint;
    plan_cible bigint;
    kind_cible text;
    espace_cible bigint;
    etat_cible text;
BEGIN
    SELECT plan.kind, plan.espace_id
      INTO kind_plan, espace_plan
      FROM atelier.plan AS plan
     WHERE plan.id = NEW.plan_id;

    IF kind_plan = 'general' AND NEW.plan_general_revision_id IS NOT NULL THEN
        RAISE EXCEPTION 'plan général sans référence';
    END IF;

    IF NEW.plan_general_revision_id IS NULL THEN
        IF kind_plan = 'specifique' AND NEW.etat = 'publiee' THEN
            RAISE EXCEPTION 'référence publiée requise';
        END IF;
        RETURN NEW;
    END IF;

    IF NEW.plan_general_revision_id = NEW.id THEN
        RAISE EXCEPTION 'référence circulaire';
    END IF;

    SELECT revision.plan_id, plan.kind, plan.espace_id, revision.etat
      INTO plan_cible, kind_cible, espace_cible, etat_cible
      FROM atelier.plan_revision AS revision
      JOIN atelier.plan AS plan ON plan.id = revision.plan_id
     WHERE revision.id = NEW.plan_general_revision_id;

    IF plan_cible IS NULL
       OR plan_cible = NEW.plan_id
       OR kind_cible IS DISTINCT FROM 'general'
       OR espace_cible IS DISTINCT FROM espace_plan
    THEN
        RAISE EXCEPTION 'référence hors de l''espace';
    END IF;

    IF NEW.etat = 'publiee' AND etat_cible IS DISTINCT FROM 'publiee' THEN
        RAISE EXCEPTION 'référence publiée requise';
    END IF;
    RETURN NEW;
END;
$atelier$

CREATE FUNCTION atelier.controler_calque()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $atelier$
DECLARE
    espace_plan bigint;
    espace_source bigint;
    largeur integer;
    hauteur integer;
BEGIN
    SELECT plan.espace_id
      INTO espace_plan
      FROM atelier.plan_revision AS revision
      JOIN atelier.plan AS plan ON plan.id = revision.plan_id
     WHERE revision.id = NEW.plan_revision_id;
    SELECT source.espace_id, source.largeur_native, source.hauteur_native
      INTO espace_source, largeur, hauteur
      FROM atelier.source_image AS source
     WHERE source.id = NEW.source_id;
    IF espace_plan IS NULL OR espace_plan IS DISTINCT FROM espace_source THEN
        RAISE EXCEPTION 'source hors de l''espace';
    END IF;
    IF NEW.crop_w IS NOT NULL THEN
        IF NEW.crop_x + NEW.crop_w > largeur + 0.000001
           OR NEW.crop_y + NEW.crop_h > hauteur + 0.000001
        THEN
            RAISE EXCEPTION 'recadrage hors image';
        END IF;
    END IF;
    RETURN NEW;
END;
$atelier$

CREATE FUNCTION atelier.controler_calage()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $atelier$
DECLARE
    revision_mobile bigint;
    revision_reference bigint;
    kind_plan text;
    lien bigint;
BEGIN
    SELECT calque.plan_revision_id
      INTO revision_mobile
      FROM atelier.calque AS calque
     WHERE calque.id = NEW.calque_mobile_id;
    IF revision_mobile IS DISTINCT FROM NEW.plan_revision_id THEN
        RAISE EXCEPTION 'calque mobile hors révision';
    END IF;

    IF NEW.reference_plan_general THEN
        SELECT plan.kind, revision.plan_general_revision_id
          INTO kind_plan, lien
          FROM atelier.plan_revision AS revision
          JOIN atelier.plan AS plan ON plan.id = revision.plan_id
         WHERE revision.id = NEW.plan_revision_id;
        IF kind_plan IS DISTINCT FROM 'specifique' OR lien IS NULL THEN
            RAISE EXCEPTION 'référence générale absente';
        END IF;
    ELSE
        IF NEW.calque_reference_id = NEW.calque_mobile_id THEN
            RAISE EXCEPTION 'référence circulaire';
        END IF;
        SELECT calque.plan_revision_id
          INTO revision_reference
          FROM atelier.calque AS calque
         WHERE calque.id = NEW.calque_reference_id;
        IF revision_reference IS DISTINCT FROM NEW.plan_revision_id THEN
            RAISE EXCEPTION 'calque de référence hors révision';
        END IF;
    END IF;
    RETURN NEW;
END;
$atelier$

CREATE TRIGGER plan_revision_publiee_immuable
    BEFORE UPDATE OR DELETE ON atelier.plan_revision
    FOR EACH ROW EXECUTE FUNCTION atelier.proteger_revision_publiee()

CREATE TRIGGER plan_revision_reference_coherente
    BEFORE INSERT OR UPDATE ON atelier.plan_revision
    FOR EACH ROW EXECUTE FUNCTION atelier.controler_reference_plan()

CREATE TRIGGER calque_publie_immuable
    BEFORE INSERT OR UPDATE OR DELETE ON atelier.calque
    FOR EACH ROW EXECUTE FUNCTION atelier.proteger_revision_publiee()

CREATE TRIGGER calque_coherence
    BEFORE INSERT OR UPDATE ON atelier.calque
    FOR EACH ROW EXECUTE FUNCTION atelier.controler_calque()

CREATE TRIGGER referentiel_origine_coherente
    BEFORE INSERT OR UPDATE ON atelier.referentiel_spatial
    FOR EACH ROW EXECUTE FUNCTION atelier.controler_origine_referentiel()

CREATE TRIGGER source_publiee_protegee
    BEFORE UPDATE OR DELETE ON atelier.source_image
    FOR EACH ROW EXECUTE FUNCTION atelier.proteger_source_publiee()

CREATE TRIGGER calage_publie_immuable
    BEFORE INSERT OR UPDATE OR DELETE ON atelier.calage_valide
    FOR EACH ROW EXECUTE FUNCTION atelier.proteger_revision_publiee()

CREATE TRIGGER calage_coherence
    BEFORE INSERT OR UPDATE ON atelier.calage_valide
    FOR EACH ROW EXECUTE FUNCTION atelier.controler_calage()
```
