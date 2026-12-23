export const CORRECTION_REQUESTED_STATUS = 'Correction demandée'

export const FEUILLE_RAPPORT_LOCKED_STATUSES = [
    'À valider',
    'Validé technique',
    'Émis',
    'Refusé',
]

export const CORRECTION_REASON_LABELS = {
    wrong_calculations: 'Valeurs / calculs erronés',
    data_entry_error: 'Erreur de saisie',
    missing_data: 'Données manquantes ou incomplètes',
    model_mismatch: 'Incohérence avec le modèle / la procédure',
    photo_document: 'Photo, coupe ou document à corriger',
    layout_format: 'Mise en forme du rapport',
    identification_layers: 'Identification des couches / matériaux',
    lab_results: 'Résultats de laboratoire à revoir',
    affaire_chantier: 'Identification de l’affaire ou du chantier',
    date_conditions: 'Date ou conditions de réalisation',
    materiel_metrologie: 'Matériel ou métrologie',
    criteres: 'Critères de conformité',
    implantation: 'Implantation des points',
    conclusion: 'Conclusion ou interprétation',
    norme: 'Référence normative ou documentaire',
    other: 'Autre motif',
}

export function normalizeValidationStatus(status) {
    const value = String(status || '').trim()
    if (!value) return ''
    const lower = value.toLowerCase()
    if (lower === 'correction demandée' || lower === 'correction demandee') {
        return CORRECTION_REQUESTED_STATUS
    }
    return value
}

export function isCorrectionRequested(status) {
    return normalizeValidationStatus(status) === CORRECTION_REQUESTED_STATUS
}

export function getRapportStatusLabel(status) {
    return normalizeValidationStatus(status) || 'Brouillon'
}

export function isFeuilleRapportLocked(validationInfo) {
    if (!validationInfo) return false
    if (validationInfo.isCorrection) return false

    const status = getRapportStatusLabel(validationInfo.status)
    if (!status || status === 'Brouillon') {
        return false
    }

    return FEUILLE_RAPPORT_LOCKED_STATUSES.includes(status)
}

export function formatCorrectionReasons(reasonIds = []) {
    if (!Array.isArray(reasonIds) || !reasonIds.length) return []
    return reasonIds
        .map((id) => CORRECTION_REASON_LABELS[id] || String(id || '').trim())
        .filter(Boolean)
}

function resolveCommentFromHistory(history = []) {
    if (!Array.isArray(history)) return ''
    for (const item of history) {
        const comment = String(item?.comment || '').trim()
        if (comment) return comment
    }
    return ''
}

export function buildValidationInfo({
    status = '',
    comment = '',
    reasons = [],
    history = [],
    requestedBy = '',
    requestedAt = '',
    technicianReply = '',
    technicianRepliedAt = '',
    technicianRepliedBy = '',
    reportId = '',
    writeGeneration = '',
} = {}) {
    const normalizedStatus = normalizeValidationStatus(status)
    const resolvedComment = String(comment || '').trim() || resolveCommentFromHistory(history)
    const resolvedReasons = formatCorrectionReasons(reasons)
    const isCorrection = isCorrectionRequested(normalizedStatus)
    const requestedByLabel = String(requestedBy || '').trim()
    const requestedAtValue = String(requestedAt || '').trim()
    const technicianReplyValue = String(technicianReply || '').trim()
    // Pedidos do circuito de lifecycle (autor/data/resposta). Comentários
    // históricos em validation_comment não ativam um pedido visual.
    const hasLifecycleRequest = Boolean(requestedByLabel || technicianReplyValue)
    const hasNote = isCorrection || hasLifecycleRequest

    return {
        status: normalizedStatus,
        comment: hasNote ? resolvedComment : '',
        reasons: hasNote ? resolvedReasons : [],
        isCorrection,
        hasNote,
        isCompletedCorrection: hasLifecycleRequest && !isCorrection,
        requestedBy: requestedByLabel,
        requestedAt: requestedAtValue,
        technicianReply: technicianReplyValue,
        technicianRepliedAt: String(technicianRepliedAt || '').trim(),
        technicianRepliedBy: String(technicianRepliedBy || '').trim(),
        reportId: String(reportId || '').trim(),
        writeGeneration: writeGeneration === '' || writeGeneration == null ? '' : Number(writeGeneration) || '',
        write_generation: writeGeneration === '' || writeGeneration == null ? '' : Number(writeGeneration) || '',
    }
}

export function getFeuilleValidationInfo(data) {
    const payload = data?.payload && typeof data.payload === 'object' ? data.payload : {}
    const resultats = (() => {
        if (data?.resultats && typeof data.resultats === 'object') return data.resultats
        try {
            const parsed = JSON.parse(data?.resultats || '')
            return parsed && typeof parsed === 'object' ? parsed : {}
        } catch {
            return {}
        }
    })()
    const history = Array.isArray(payload.validation_history)
        ? payload.validation_history
        : (Array.isArray(resultats.validation_history) ? resultats.validation_history : [])

    return buildValidationInfo({
        status: data?.lifecycle_status
            || payload.rapport_status
            || payload.validation_status
            || payload.report_status
            || resultats.rapport_status
            || data?.rapport_status
            || data?.validation_status
            || data?.statut
            || '',
        comment: payload.validation_comment || resultats.validation_comment || data?.validation_comment || '',
        reasons: payload.correction_reasons || resultats.correction_reasons || data?.correction_reasons || [],
        history,
        requestedBy: payload.correction_requested_by || resultats.correction_requested_by || data?.correction_requested_by || '',
        requestedAt: payload.correction_requested_at || resultats.correction_requested_at || data?.correction_requested_at || '',
        technicianReply: payload.technician_reply || resultats.technician_reply || data?.technician_reply || '',
        technicianRepliedAt: payload.technician_replied_at || resultats.technician_replied_at || data?.technician_replied_at || '',
        technicianRepliedBy: payload.technician_replied_by || resultats.technician_replied_by || data?.technician_replied_by || '',
    })
}

export function isRecordLocked(record, validation) {
    if (record && (record.lifecycle_locked === true || record.lifecycle_locked === 1)) {
        return true
    }
    return isFeuilleRapportLocked(validation)
}

export function getPmtValidationInfo(essai) {
    const history = Array.isArray(essai?.validation_history) ? essai.validation_history : []

    return buildValidationInfo({
        status: essai?.lifecycle_status || essai?.statut || essai?.status || essai?.rapport_status || '',
        comment: essai?.validation_comment || essai?.validationComment || '',
        reasons: essai?.correction_reasons || essai?.correctionReasons || [],
        history,
        requestedBy: essai?.correction_requested_by || '',
        requestedAt: essai?.correction_requested_at || '',
        technicianReply: essai?.technician_reply || '',
        technicianRepliedAt: essai?.technician_replied_at || '',
        technicianRepliedBy: essai?.technician_replied_by || '',
        writeGeneration: essai?.write_generation || essai?.writeGeneration || '',
    })
}

const CLOSED_CORRECTION_STATUSES = new Set(['Validé technique', 'Émis'])

export function correctionCircuitIsOpen(validation) {
    if (!validation) return false
    const status = normalizeValidationStatus(validation.status)
    if (CLOSED_CORRECTION_STATUSES.has(status)) return false
    return status === CORRECTION_REQUESTED_STATUS
}

export function canChooseReportModel(authorizations, { designatedRedacteur = '', actorEmail = '' } = {}) {
    if (!authorizations) return false
    if (authorizations.full_control) return true
    if (canAuthorizationsAction(authorizations, 'validate')) return true
    const actor = String(actorEmail || '').trim().toLowerCase()
    const redactor = String(designatedRedacteur || '').trim().toLowerCase()
    return Boolean(actor && redactor && actor === redactor && canAuthorizationsAction(authorizations, 'update'))
}

export function canAuthorizationsAction(authorizations, actionCode, modules = ['laboratoire', 'affaires_rst']) {
    if (!authorizations) return false
    if (authorizations.full_control) return true
    const cells = Array.isArray(authorizations.cells) ? authorizations.cells : []
    return cells.some((cell) => (
        Boolean(cell?.allowed)
        && modules.includes(String(cell.module_code || ''))
        && String(cell.action_code || '') === actionCode
    ))
}

export function buildEssaiTarget(report) {
    const type = String(report?.type || '').trim().toUpperCase()
    const sourceUid = String(report?.sourceUid || '').trim()
    const pointUid = String(report?.pointUid || '').trim()
    const echantillonId = String(report?.echantillonId || report?.echantillon_id || '').trim()

    if (type === 'TV') {
        const echId = echantillonId || sourceUid || String(report?.id || '').replace(/^TV[-:]?/i, '')
        if (!echId) return ''
        return `/echantillons/${encodeURIComponent(echId)}`
    }
    if (type === 'SC' && sourceUid) {
        const params = new URLSearchParams()
        params.set('source_family', 'terrain')
        params.set('source_uid', sourceUid)
        if (pointUid) params.set('point', pointUid)
        params.set('edit', '1')
        return `/modeles/sc?${params.toString()}`
    }
    if (type === 'DE' && sourceUid) {
        return `/modeles/de/${encodeURIComponent(sourceUid)}`
    }
    if (type === 'PLD' && sourceUid) {
        return `/modeles/pld/${encodeURIComponent(sourceUid)}`
    }
    if (type === 'WES' && sourceUid) {
        return `/modeles/wes/${encodeURIComponent(sourceUid)}`
    }
    if (type === 'PL' && sourceUid) {
        return `/modeles/pl/${encodeURIComponent(sourceUid)}`
    }
    if (type === 'DF' && sourceUid) {
        return `/modeles/df/${encodeURIComponent(sourceUid)}`
    }
    if (type === 'FWD' && sourceUid) {
        return `/modeles/fwd/${encodeURIComponent(sourceUid)}`
    }
    if (type === 'PMT' && sourceUid) {
        return `/modeles/pmt/${encodeURIComponent(sourceUid)}`
    }
    if (type === 'SO' && sourceUid) {
        const params = new URLSearchParams()
        if (pointUid) params.set('point', pointUid)
        params.set('edit', '1')
        return `/feuilles-terrain/${encodeURIComponent(sourceUid)}?${params.toString()}`
    }
    if (type === 'VC' && sourceUid) {
        return `/feuilles-terrain/vc/${encodeURIComponent(sourceUid)}`
    }
    // Feuilles labo dédiées (TX, PH, MO, CA, WE, …)
    if (sourceUid && /^\d+$/.test(sourceUid) && type && type !== 'RPT') {
        return `/modeles/${encodeURIComponent(type.toLowerCase())}/${encodeURIComponent(sourceUid)}`
    }
    return ''
}

export function buildScEssaiRoute(sourceUid, pointUid = '', edit = true) {
    const params = new URLSearchParams()
    params.set('source_family', 'terrain')
    params.set('source_uid', String(sourceUid))
    if (String(pointUid || '').trim()) params.set('point', String(pointUid))
    if (edit) params.set('edit', '1')
    return `/modeles/sc?${params.toString()}`
}
