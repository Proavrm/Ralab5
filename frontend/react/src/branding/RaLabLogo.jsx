import { RALAB_BRAND_NAME, RALAB_LOGO_ALT, RALAB_LOGO_SRC } from './ralabBrand'
import './ralabBrand.css'

const SIZES = {
  sidebar: { width: 148, height: 37 },
  login: { width: 220, height: 55 },
  loginCompact: { width: 132, height: 33 },
  loader: { width: 180, height: 45 },
}

/**
 * Affichage unique du logo RaLab NGE.
 * Dimensions adaptées à l’emplacement ; proportions du fichier conservées.
 */
export default function RaLabLogo({
  size = 'sidebar',
  className = '',
  decorative = false,
  src = RALAB_LOGO_SRC,
}) {
  const dims = SIZES[size] || SIZES.sidebar
  return (
    <img
      src={src}
      alt={decorative ? '' : RALAB_LOGO_ALT}
      title={RALAB_BRAND_NAME}
      width={dims.width}
      height={dims.height}
      className={`ralab-brand-logo ralab-brand-logo-${size} ${className}`.trim()}
      decoding="async"
      draggable={false}
    />
  )
}

export { RALAB_LOGO_SRC, RALAB_LOGO_ALT, RALAB_BRAND_NAME }
