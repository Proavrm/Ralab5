import { useNavigate } from "react-router-dom";
import { printRapportDossier } from "@/lib/rapportDossierExport";
import { photosPendingInDocument } from "@/components/rapports/AuthorizedReportPhoto";

export default function RapportToolbar({
    reportReference = "",
    feuilleTarget = "",
    dossierPrint = false,
    printDisabled = false,
}) {
    const navigate = useNavigate();

    function handlePrint() {
        if (photosPendingInDocument()) {
            window.alert("Les photographies ne sont pas encore chargées. Attendez la fin du chargement avant d'imprimer ou d'enregistrer le PDF.");
            return;
        }
        if (dossierPrint) {
            printRapportDossier();
            return;
        }
        window.print();
    }

    function handleOpenFeuille() {
        const target = String(feuilleTarget || "").trim();
        if (target) {
            navigate(target);
        }
    }

    function handleValidate() {
        const ref = String(reportReference || "").trim();
        if (ref) {
            navigate(`/rapports/validation?report=${encodeURIComponent(ref)}`);
            return;
        }
        if (window.confirm("Aller à la page de validation sans rapport pré-sélectionné ?")) {
            navigate("/rapports/validation");
        }
    }

    return (
        <div className="rapport-toolbar no-print">
            {feuilleTarget ? (
                <button type="button" onClick={handleOpenFeuille}>Feuille essai</button>
            ) : null}
            <button
                type="button"
                onClick={handlePrint}
                disabled={printDisabled}
                title={printDisabled
                    ? "Aucun document à imprimer"
                    : (dossierPrint ? "Imprime le résumé et toutes les annexes d’essais" : "Imprimer")}
            >
                Imprimer
            </button>
            <button
                type="button"
                onClick={handlePrint}
                disabled={printDisabled}
                title={printDisabled
                    ? "Aucun document à exporter"
                    : (dossierPrint
                    ? "Ouvre la boîte d’impression du navigateur — résumé TV + annexes, sans menu RaLab"
                    : "Export PDF via dialogue d’impression du navigateur")}
            >
                Exporter PDF
            </button>
            <button type="button" disabled title="Bientôt disponible">Envoyer en relecture</button>
            <button type="button" onClick={handleValidate} className="rapport-toolbar-btn-primary">Valider</button>
            <button type="button" disabled title="Bientôt disponible">Préparer mail</button>
        </div>
    );
}
