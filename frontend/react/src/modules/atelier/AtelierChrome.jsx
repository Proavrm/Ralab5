import { Icon, IconSprite } from './atelierIcons'

const MODES = [
  ['select', 'cursor', 'Sélection', 'Sélection (V)'],
  ['pan', 'hand', 'Déplacer la vue', 'Déplacer la vue (H)'],
]

export default function AtelierChrome({
  rootRef,
  fullscreen,
  isLibre,
  affaireSlot,
  planName,
  dirty,
  saved,
  stateNote,
  planFixed,
  mode,
  zoomLabel,
  canUndo,
  canRedo,
  canAct,
  readOnly = false,
  canCrop,
  canCalage,
  canLandmark = true,
  consultLocked = false,
  namesOn,
  gridOn,
  leftCollapsed,
  rightCollapsed,
  panelTitle,
  panelIcon,
  canvasIcon,
  canvasTitle,
  canvasTag,
  canvasHint,
  footerRef,
  footerMode,
  footerCoords,
  footerCoordRef,
  footerSelection,
  footerSaved,
  scaleText,
  scaleWidth,
  tree,
  canvas,
  panel,
  panelFoot,
  menu,
  dialog,
  toast,
  onMode,
  onFit,
  onZoomOut,
  onZoomIn,
  onFull,
  onViewMenu,
  onUndo,
  onRedo,
  onPlanMenu,
  onFree,
  onImportImage,
  onLayout,
  onSave,
  onPublish,
  onNewPlan,
  onOpenCatalog,
  onToggleLeft,
  onToggleRight,
  onResize,
  onNames,
  onGrid,
  onCloseMenu,
  onImplants,
  publishBusy = false,
}) {
  const leftTitle = isLibre ? 'Plans' : 'Plans de l’affaire'
  const importLabel = isLibre ? 'Importer des plans' : 'Importer une image'

  return (
    <div className={`atelier-root${fullscreen ? ' fullscreen' : ''}`} ref={rootRef} onClick={onCloseMenu}>
      <IconSprite />
      <div className="app" id="app">
        <header className="header">
          <div className="heading"><small>Implantation</small><h1>Plans &amp; Calage</h1></div>
          <div className="affaire">
            {affaireSlot}
          </div>
          <div className="spacer" />
          <div className="atelier-switch">
            <button type="button" className="active">Plans &amp; Calage</button>
            <button type="button" disabled={consultLocked} onClick={onImplants}>Implantations</button>
          </div>
          <div className="state">
            <strong className="ell">
              {planName || 'Aucun plan'}
              {planFixed ? <span className="tag ok" style={{ marginLeft: 8 }}>Référentiel fixé</span> : null}
            </strong>
            <small>{stateNote || (dirty ? 'Modifications en cours' : saved ? <span className="saved">✓ Enregistré</span> : (isLibre ? 'Plan libre' : 'Brouillon'))}</small>
          </div>
          <button type="button" className="btn outline" disabled={!canAct} onClick={onSave}><Icon name="save" /> Enregistrer</button>
          {!isLibre ? (
            <button type="button" className="btn gold" disabled={!canAct || publishBusy} title={publishBusy ? 'Publication en cours…' : 'Publier une révision'} onClick={onPublish}><Icon name="publish" /> {publishBusy ? 'Publication…' : 'Publier'}</button>
          ) : null}
        </header>
        <nav className="toolbar" aria-label="Outils graphiques">
          <div className="tool-group">
            {MODES.map(([id, icon, label, title]) => (
              <button key={id} type="button" className={`tool${mode === id ? ' active' : ''}`} title={title} onClick={() => onMode(id)}>
                <Icon name={icon} />{label}
              </button>
            ))}
          </div>
          <div className="tool-group">
            <button type="button" className="tool" title="Ajuster les calques visibles" onClick={onFit}><Icon name="fit" />Ajuster</button>
            <button type="button" className="tool icononly" title="Zoom arrière" onClick={onZoomOut}><Icon name="minus" /></button>
            <span className="zoomval">{zoomLabel}</span>
            <button type="button" className="tool icononly" title="Zoom avant" onClick={onZoomIn}><Icon name="plus" /></button>
            <button type="button" className="tool icononly" title="Plein écran de l'atelier" onClick={onFull}><Icon name="max" /></button>
          </div>
          <div className="tool-group">
            <button type="button" className="tool" title="Rotation de la vue" onClick={onViewMenu}>↻ Vue</button>
          </div>
          <div className="tool-group">
            <button type="button" className={`tool${mode === 'crop' ? ' active' : ''}`} disabled={!canCrop} onClick={() => onMode('crop')}><Icon name="crop" />Recadrer</button>
            <button type="button" className={`tool${mode === 'calage' ? ' active' : ''}`} disabled={!canCalage} onClick={() => onMode('calage')}><Icon name="calage" />Caler</button>
          </div>
          <div className="tool-group">
            <button type="button" className={`tool${mode === 'measure' ? ' active' : ''}`} disabled={readOnly} onClick={() => onMode('measure')}><Icon name="ruler" />Mesurer</button>
            <button type="button" className={`tool${mode === 'landmark' ? ' active' : ''}`} disabled={!canLandmark} onClick={() => onMode('landmark')}><Icon name="coord" />Repères terrain</button>
            <button type="button" className="tool hide"><Icon name="coord" />Implanter</button>
            <button type="button" className={`tool${mode === 'calibrate' ? ' active' : ''}`} disabled={readOnly} onClick={() => onMode('calibrate')}><Icon name="scale" />Calibration</button>
          </div>
          <div className="tool-group">
            <button type="button" className="tool icononly" title="Annuler la dernière modification" disabled={!canUndo || readOnly} onClick={onUndo}><Icon name="undo" /></button>
            <button type="button" className="tool icononly" title="Rétablir la dernière modification" disabled={!canRedo || readOnly} onClick={onRedo}><Icon name="redo" /></button>
          </div>
          <div className="tool-group">
            <button type="button" className="tool" onClick={onPlanMenu}>{isLibre ? 'Plan ▾' : 'Projet ▾'}</button>
            <button type="button" className="tool" disabled={readOnly} onClick={onImportImage}>{importLabel}</button>
            <button type="button" className="tool hide" onClick={onLayout}>Mise en page</button>
          </div>
        </nav>
        <main className="workspace">
          <aside className={`pane left${leftCollapsed ? ' collapsed' : ''}`}>
            <div className="pane-head">
              <span className="pane-title-text">{leftTitle}</span>
              <span className="spacer" />
              <div className="pane-actions">
                <button
                  type="button"
                  className="iconbtn"
                  title={isLibre ? 'Ouvrir ou ajouter un plan libre' : 'Créer un plan'}
                  disabled={readOnly && !isLibre}
                  onClick={isLibre && onOpenCatalog ? onOpenCatalog : onNewPlan}
                ><Icon name="plus" /></button>
              </div>
              <button type="button" className="iconbtn pane-toggle" title="Replier / déplier les plans" onClick={onToggleLeft}><Icon name="panel-left" /></button>
            </div>
            <div className="pane-body"><div className="tree">{tree}</div></div>
            <div className="pane-foot">
              <button type="button" className="btn wide" disabled={readOnly} onClick={onNewPlan}><Icon name="plus" /> Nouveau plan</button>
            </div>
          </aside>
          <div className="resize" title="Redimensionner le panneau" onPointerDown={(event) => onResize('left', event)} />
          <section className="canvas-wrap">
            <div className="canvas-top">
              <div className="canvas-title"><Icon name={canvasIcon} /><strong>{canvasTitle}</strong>{canvasTag}</div>
              {canvasHint ? <div className="canvas-hint">{canvasHint}</div> : null}
              <div className="canvas-tools">
                <button type="button" className={`iconbtn${namesOn ? ' active' : ''}`} title="Affichage — noms des calques" onClick={onNames}><Icon name="layer" /></button>
                <button type="button" className={`iconbtn${gridOn ? ' active' : ''}`} title="Grille graphique" onClick={onGrid}><Icon name="grid" /></button>
              </div>
            </div>
            {canvas}
            <div className="scale"><div className="scale-line" style={{ width: scaleWidth }} /><span>{scaleText}</span></div>
          </section>
          <div className="resize" title="Redimensionner le panneau" onPointerDown={(event) => onResize('right', event)} />
          <aside className={`pane right${rightCollapsed ? ' collapsed' : ''}`}>
            <div className="pane-head">
              <Icon name={panelIcon} />
              <span className="pane-title-text">{panelTitle}</span>
              <span className="spacer" />
              <button type="button" className="iconbtn pane-toggle" title="Replier / déplier les propriétés" onClick={onToggleRight}><Icon name="panel-right" /></button>
            </div>
            <div className="pane-body">{panel}</div>
            <div className={`pane-foot${panelFoot ? '' : ' hide'}`}>{panelFoot}</div>
          </aside>
        </main>
        <footer className="footer">
          <span className="foot-item"><Icon name="calage" />{footerRef}</span>
          <span className="foot-item"><Icon name={footerMode.icon} />{footerMode.label}</span>
          <span className="foot-item" ref={footerCoordRef}>{footerCoords}</span>
          <span className="spacer" />
          <span className="foot-item">{footerSelection}</span>
          <span className="foot-item last"><Icon name="save" />{footerSaved}</span>
        </footer>
      </div>
      {menu ? (
        <div className="menu" style={{ left: menu.x, top: menu.y }} onClick={(event) => event.stopPropagation()}>
          {menu.items.map((item) => (
            <button key={item.action} type="button" disabled={item.disabled} onClick={() => item.run()}>
              <Icon name={item.icon} />{item.label}
            </button>
          ))}
        </div>
      ) : null}
      {dialog}
      <div className={`toast${toast ? ' show' : ''}`} role="status">{toast}</div>
    </div>
  )
}
