// FILE: RapportPageShell.jsx
// Common layout shell for all report pages.

import { useSearchParams } from 'react-router-dom'
import { readRapportEmbedParams } from '@/lib/rapportEmbedParams'

function RapportPageShell({ managementHeader, toolbar, children, embedded, hideToolbar }) {
    const [searchParams] = useSearchParams()
    const urlEmbed = readRapportEmbedParams(searchParams)
    const isEmbed = embedded != null ? embedded : urlEmbed.isEmbed
    const isHideToolbar = hideToolbar != null ? hideToolbar : urlEmbed.hideToolbar

    return (
        <div className={`rapport-page-shell${isEmbed ? ' rapport-page-shell-embedded' : ''}`}>
            <div className="rapport-page-shell-inner">
                {!isEmbed ? (
                    <div className="rapport-page-interface">
                        {managementHeader}
                    </div>
                ) : null}

                <section className="rapport-work-block">
                    {!isEmbed ? (
                        <div className="rapport-work-block-header">
                            <div>
                                <div className="rapport-work-block-title">
                                    Édition du rapport
                                </div>
                                <p className="rapport-work-block-description">
                                    Prévisualisation, impression, validation et diffusion du rapport.
                                </p>
                            </div>
                        </div>
                    ) : null}

                    {toolbar && !isHideToolbar ? (
                        <div className="rapport-toolbar-frame">
                            {toolbar}
                        </div>
                    ) : null}

                    <div className="rapport-paper-frame">
                        {children}
                    </div>
                </section>
            </div>
        </div>
    )
}

export default RapportPageShell
