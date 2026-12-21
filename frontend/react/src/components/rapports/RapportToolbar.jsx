import { useNavigate, useSearchParams } from "react-router-dom";
import { printRapportDossier } from "@/lib/rapportDossierExport";
import { photosPendingInDocument } from "@/components/rapports/AuthorizedReportPhoto";
import { resolveReturnTo } from "@/lib/detailNavigation";
import { requestOfficialReportPrint, useOfficialReportDistribution } from "@/lib/reportAutoPrint";

export default function RapportToolbar({
    reportReference = "",
    feuilleTarget = "",
    returnTarget = "",
    dossierPrint = false,
    printDisabled = false,
    distributionAllowed = false,
    modelChoices = [],
    model = "",
    onModelChange = null,
    modelLocked = false,
    context = "consultation",
    hideValidate = false,
    planOrientation = "",
    onPlanOrientationChange = null,
    printHint = "",
    draftCircuit = false,
}) {
    const navigate = useNavigate();
    const [searchParams] = useSearchParams();
    const origin = String(returnTarget || resolveReturnTo(searchParams, "")).trim();
    useOfficialReportDistribution(Boolean(distributionAllowed) && !printDisabled);

    function handlePrint() {
        if (photosPendingInDocument()) {
            window.alert("Les photographies ne sont pas encore chargées. Attendez la fin du chargement avant d'imprimer ou d'enregistrer le PDF.");
            return;
        }
        requestOfficialReportPrint(() => {
            if (dossierPrint) {
                printRapportDossier();
                return;
            }
            window.print();
        });
    }

    function handleOpenFeuille() {
        const target = String(feuilleTarget || "").trim();
        if (target) {
            navigate(target);
        }
    }

    function handleReturn() {
        if (origin) navigate(origin);
    }

    function handleValidate() {
        const ref = String(reportReference || "").trim();
        if (ref) {
            const modele = String(model || "").trim();
            navigate(`/rapports/validation?report=${encodeURIComponent(ref)}${modele ? `&modele=${encodeURIComponent(modele)}` : ""}`);
            return;
        }
        if (window.confirm("Aller à la page de validation sans rapport pré-sélectionné ?")) {
            navigate("/rapports/validation");
        }
    }

    return (
        <div className="rapport-toolbar no-print">
            {modelChoices.length > 1 ? (
                <label>
                    Modèle
                    <select
                        value={model || modelChoices[0].id}
                        disabled={modelLocked || !onModelChange}
                        onChange={(event) => onModelChange?.(event.target.value)}
                    >
                        {modelChoices.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
                    </select>
                </label>
            ) : null}
            {context !== "validation" && origin ? (
                <button type="button" onClick={handleReturn}>Retour</button>
            ) : null}
            {context !== "validation" && feuilleTarget ? (
                <button type="button" onClick={handleOpenFeuille}>Feuille essai</button>
            ) : null}
            <button
                type="button"
                onClick={handlePrint}
                disabled={printDisabled || !distributionAllowed}
                title={printHint || (!distributionAllowed
                    ? "Impression indisponible avant l'approbation technique du rapport consulté"
                    : (printDisabled
                    ? "Aucun document à imprimer"
                    : (dossierPrint ? "Imprime le résumé et toutes les annexes d’essais" : "Imprimer")))}
            >
                {draftCircuit ? "Imprimer le brouillon" : "Imprimer"}
            </button>
            <button
                type="button"
                onClick={handlePrint}
                disabled={printDisabled || !distributionAllowed}
                title={printHint || (!distributionAllowed
                    ? "Export PDF indisponible avant l'approbation technique du rapport consulté"
                    : (printDisabled
                    ? "Aucun document à exporter"
                    : (dossierPrint
                    ? "Ouvre la boîte d’impression du navigateur — résumé TV + annexes, sans menu RaLab"
                    : "Export PDF via dialogue d’impression du navigateur")))}
            >
                {draftCircuit ? "Exporter le brouillon PDF" : "Exporter PDF"}
            </button>
            {context !== "validation" && !hideValidate && !draftCircuit ? (
                <button type="button" onClick={handleValidate} className="rapport-toolbar-btn-primary">Valider</button>
            ) : null}
            {onPlanOrientationChange ? (
                <span className="rapport-toolbar-orientation" role="group" aria-label="Orientation du plan d'implantation">
                    <button
                        type="button"
                        className={planOrientation !== "landscape" ? "is-selected" : ""}
                        aria-pressed={planOrientation !== "landscape"}
                        onClick={() => onPlanOrientationChange("portrait")}
                    >
                        Portrait
                    </button>
                    <button
                        type="button"
                        className={planOrientation === "landscape" ? "is-selected" : ""}
                        aria-pressed={planOrientation === "landscape"}
                        onClick={() => onPlanOrientationChange("landscape")}
                    >
                        Paysage
                    </button>
                </span>
            ) : null}
            {printHint ? <span className="rapport-toolbar-note">{printHint}</span> : null}
        </div>
    );
}
