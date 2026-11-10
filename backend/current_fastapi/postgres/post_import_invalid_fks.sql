-- Aplicar uma única vez, depois da importação e antes da utilização operacional.
-- As 79 referências históricas permanecem. Não reconstruir associações.
-- Não executar VALIDATE CONSTRAINT: essa verificação rejeitaria os registos conservados.
ALTER TABLE "core"."qualite_metrology_check_item" ADD CONSTRAINT "fk_qualite_metrology_check_item_0" FOREIGN KEY ("template_id") REFERENCES "core"."qualite_metrology_check_template" ("id") ON DELETE CASCADE NOT VALID;
ALTER TABLE "core"."qualite_norme_document_familles" ADD CONSTRAINT "fk_qualite_norme_document_familles_0" FOREIGN KEY ("document_id") REFERENCES "core"."qualite_norme_documents" ("id") ON DELETE CASCADE NOT VALID;
