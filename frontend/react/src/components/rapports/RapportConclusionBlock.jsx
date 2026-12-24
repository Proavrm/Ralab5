// RapportConclusionBlock.jsx
import React from "react";

function valueOrEmpty(value) {
    if (value === null || value === undefined) {
        return "";
    }

    return value;
}

function VisaValue({ visa }) {
    const value = String(visa || "").trim();
    if (value.startsWith("data:image/")) {
        return <img alt="" src={value} style={{ maxHeight: "12mm", maxWidth: "42mm", objectFit: "contain" }} />;
    }
    return value;
}

export function RapportSignatureBlock({
    name = "",
    functionName = "",
    visa = "",
}) {
    return (
        <div className="rapport-signature-block">
            <div className="rapport-signature-row">
                <span>Nom</span>
                <strong>{valueOrEmpty(name)}</strong>
            </div>
            <div className="rapport-signature-row">
                <span>Fonction</span>
                <strong>{valueOrEmpty(functionName)}</strong>
            </div>
            <div className="rapport-signature-row rapport-signature-visa">
                <span>Visa</span>
                <strong><VisaValue visa={visa} /></strong>
            </div>
        </div>
    );
}

export function RapportSignatureReserve({
    name = "",
    functionName = "",
    visa = "",
    compact = false,
}) {
    return (
        <section className={compact ? "rapport-signature-reserve rapport-signature-reserve-compact" : "rapport-signature-reserve"}>
            <RapportSignatureBlock name={name} functionName={functionName} visa={visa} />
        </section>
    );
}

function firstSigner(list) {
    const rows = Array.isArray(list) ? list : [];
    return rows.find((item) => item && typeof item === "object") || {};
}

export function reportResponsibilityNames({ signatures = null, revisionNo = 1 } = {}) {
    const applicable = signatures?.applicable && typeof signatures.applicable === "object" ? signatures.applicable : {};
    const realisation = firstSigner(applicable.realisation);
    const redaction = firstSigner(applicable.redaction);
    const validation = firstSigner(applicable.validation);
    const indice = Number(revisionNo) > 1 ? Number(revisionNo) : 1;
    return {
        realisation: String(realisation.signature_display_name || realisation.email || "").trim(),
        redaction: String(redaction.signature_display_name || redaction.email || "").trim(),
        validation: String(validation.signature_display_name || validation.email || "").trim(),
        redactionLabel: indice > 1 ? "Révisé par" : "Rédigé par",
    };
}

export default function RapportConclusionBlock({
    controlLabel = "Contrôle",
    conformityLabel = "Conforme",
    name = "",
    functionName = "",
    comments = "",
    conclusionTitle = "4/ CONCLUSIONS",
    commentsTitle = "6/ COMMENTAIRES",
    showSignature = true,
    visa = "",
    signatures = null,
    revisionNo = 1,
}) {
    const conclusionHeading = String(conclusionTitle || "4/ CONCLUSIONS");
    const commentsHeading = String(commentsTitle || "6/ COMMENTAIRES");
    const [conclusionPrefix, ...conclusionRest] = conclusionHeading.split(" ");
    const [commentsPrefix, ...commentsRest] = commentsHeading.split(" ");

    return (
        <section className="rapport-final-block">
            <div className="rapport-conclusion-comments">
                <div className="rapport-conclusion-block">
                    <h2>{conclusionPrefix} <span>{conclusionRest.join(" ") || "CONCLUSIONS"}</span></h2>
                    <div className="rapport-conclusion-lines">
                        <strong>{valueOrEmpty(controlLabel)}</strong>
                        <strong>{valueOrEmpty(conformityLabel)}</strong>
                    </div>
                </div>

                <div className="rapport-comments-block">
                    <h2>{commentsPrefix} <span>{commentsRest.join(" ") || "COMMENTAIRES"}</span></h2>
                    <div>{valueOrEmpty(comments)}</div>
                </div>
            </div>

            {showSignature ? (
                <>
                    {signatures ? (
                        <div className="rapport-signature-block">
                            <div className="rapport-signature-row">
                                <span>Réalisé par</span>
                                <strong>{valueOrEmpty(reportResponsibilityNames({ signatures, revisionNo }).realisation)}</strong>
                            </div>
                            <div className="rapport-signature-row">
                                <span>{reportResponsibilityNames({ signatures, revisionNo }).redactionLabel}</span>
                                <strong>{valueOrEmpty(reportResponsibilityNames({ signatures, revisionNo }).redaction)}</strong>
                            </div>
                            <div className="rapport-signature-row">
                                <span>Validé par</span>
                                <strong>{valueOrEmpty(reportResponsibilityNames({ signatures, revisionNo }).validation || name)}</strong>
                            </div>
                        </div>
                    ) : null}
                    <RapportSignatureBlock name={name} functionName={functionName} visa={visa} />
                </>
            ) : null}
        </section>
    );
}
