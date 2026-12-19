/** Bibliothèque V18.7 figée. Identifiants, tracés, catégories et préfixes. */
export const BIBLIOTHEQUE_VERSION = 'V18.7'

export const SYMBOL_CATALOG = [
  {
    "id": "pmt",
    "name": "Pressiomètre",
    "group": "Géotechnique",
    "shape": "<circle r=\"16\" fill=\"@background\"/><path d=\"M0 0V-16A16 16 0 0 1 16 0ZM0 0V16A16 16 0 0 1 -16 0Z\" fill=\"@fill\"/><path d=\"M-16 0H16M0 -16V16\"/>",
    "color": "#002C77"
  },
  {
    "id": "sc",
    "name": "Sondage carotté",
    "group": "Géotechnique",
    "shape": "<circle r=\"16\" fill=\"@background\"/><circle r=\"9\"/><path d=\"M-21 0H21M0 -21V21\"/>",
    "color": "#002C77"
  },
  {
    "id": "sd",
    "name": "Sondage destructif",
    "group": "Géotechnique",
    "shape": "<circle r=\"16\" fill=\"@background\"/><path d=\"M0 -16A16 16 0 0 1 0 16Z\" fill=\"@fill\"/><path d=\"M-20 0H20\"/>",
    "color": "#002C77"
  },
  {
    "id": "pd",
    "name": "Pénétromètre dynamique",
    "group": "Géotechnique",
    "shape": "<path d=\"M-14 -7H14L0 19Z\"/><path d=\"M0 -21V9M-8 -15H8\"/>",
    "color": "#002C77"
  },
  {
    "id": "cpt",
    "name": "Pénétromètre statique",
    "group": "Géotechnique",
    "shape": "<path d=\"M-14 -7H14L0 19Z\" fill=\"@fill\"/><path d=\"M0 -21V-7M-8 -15H8\"/>",
    "color": "#002C77"
  },
  {
    "id": "panda",
    "name": "PANDA",
    "group": "Géotechnique",
    "shape": "<path d=\"M-14 -7H14L0 19Z\"/><path d=\"M0 -22V10M-9 -16H9M-6 -11H6\"/><path d=\"M-4 -22H4V-17H-4Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "fouille",
    "name": "Fouille mécanique",
    "group": "Géotechnique",
    "shape": "<rect x=\"-16\" y=\"-16\" width=\"32\" height=\"32\" fill=\"@background\"/><path d=\"M-16 -16L16 16M-16 16L16 -16\"/><path d=\"M-4 -4H4V4H-4Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "tariere",
    "name": "Tarière",
    "group": "Géotechnique",
    "shape": "<circle r=\"16\"/><path d=\"M0 -21V21M-10 -12L10 -4L-10 4L10 12\"/>",
    "color": "#002C77"
  },
  {
    "id": "piezo",
    "name": "Piézomètre",
    "group": "Géotechnique",
    "shape": "<circle r=\"16\"/><rect x=\"-4\" y=\"-21\" width=\"8\" height=\"36\"/><path d=\"M-10 6H10M-10 12H10\"/>",
    "color": "#002C77"
  },
  {
    "id": "matsuo",
    "name": "Matsuo",
    "group": "Perméabilité",
    "shape": "<rect x=\"-16\" y=\"-16\" width=\"32\" height=\"32\" fill=\"@background\"/><rect x=\"-10\" y=\"-10\" width=\"20\" height=\"20\"/><path d=\"M0 -9V7M-5 2L0 7L5 2M-16 -16L-10 -10M16 -16L10 -10M-16 16L-10 10M16 16L10 10\"/>",
    "color": "#008BCC"
  },
  {
    "id": "lefranc",
    "name": "Lefranc",
    "group": "Perméabilité",
    "shape": "<circle r=\"16\" fill=\"@background\"/><rect x=\"-4\" y=\"-21\" width=\"8\" height=\"30\"/><path d=\"M-4 0H-19M-14 -5L-19 0L-14 5M4 0H19M14 -5L19 0L14 5M0 9V20M-5 15L0 20L5 15\"/>",
    "color": "#008BCC"
  },
  {
    "id": "lugeon",
    "name": "Lugeon",
    "group": "Perméabilité",
    "shape": "<circle r=\"16\" fill=\"@background\"/><path d=\"M-4 -22V22M4 -22V22M-9 -10H9M-9 10H9M-4 0H-19M-14 -5L-19 0L-14 5M4 0H19M14 -5L19 0L14 5\"/>",
    "color": "#008BCC"
  },
  {
    "id": "porchet",
    "name": "Porchet",
    "group": "Perméabilité",
    "shape": "<circle r=\"16\"/><circle r=\"8\"/><path d=\"M0 -8V8M-4 4L0 8L4 4M-16 0H-8M8 0H16\"/>",
    "color": "#008BCC"
  },
  {
    "id": "anneaux",
    "name": "Double anneau",
    "group": "Perméabilité",
    "shape": "<circle r=\"19\"/><circle r=\"11\"/><path d=\"M0 -9V9M-5 4L0 9L5 4\"/>",
    "color": "#008BCC"
  },
  {
    "id": "nasberg",
    "name": "Nasberg",
    "group": "Perméabilité",
    "shape": "<circle r=\"16\"/><path d=\"M-6 -17V5Q0 16 6 5V-17M-6 -3H6M0 10V21M-5 16L0 21L5 16\"/>",
    "color": "#008BCC"
  },
  {
    "id": "ev2",
    "name": "Plaque EV2",
    "group": "Terrassements, chaussées et béton",
    "shape": "<circle r=\"16\" fill=\"@background\"/><path d=\"M0 -4A4 4 0 1 1 0 4A4 4 0 1 1 0 -4\" fill=\"@fill\"/><path d=\"M-21 0H21M0 -21V21\"/>",
    "color": "#D86018"
  },
  {
    "id": "evd",
    "name": "Plaque EVd",
    "group": "Terrassements, chaussées et béton",
    "shape": "<circle r=\"16\"/><path d=\"M0 -21V2M-6 -4L0 2L6 -4M-9 7H9M-9 12H9\"/>",
    "color": "#D86018"
  },
  {
    "id": "densite",
    "name": "Densité",
    "group": "Terrassements, chaussées et béton",
    "shape": "<rect x=\"-16\" y=\"-16\" width=\"32\" height=\"32\" fill=\"@background\"/><path d=\"M-16 -16H0V0H-16ZM0 0H16V16H0Z\" fill=\"@fill\"/><path d=\"M-16 0H16M0 -16V16\"/>",
    "color": "#D86018"
  },
  {
    "id": "car",
    "name": "Carottage chaussée",
    "group": "Terrassements, chaussées et béton",
    "shape": "<circle r=\"18\" fill=\"@background\"/><circle r=\"10\"/><path d=\"M0 -18A18 18 0 0 1 0 18V10A10 10 0 0 0 0 -10Z\" fill=\"@fill\"/>",
    "color": "#D86018"
  },
  {
    "id": "def",
    "name": "Déflexion",
    "group": "Terrassements, chaussées et béton",
    "shape": "<path d=\"M-21 -10H21M-21 -10Q0 24 21 -10M0 -21V4M-6 -2L0 4L6 -2\"/>",
    "color": "#D86018"
  },
  {
    "id": "prl",
    "name": "Prélèvement",
    "group": "Terrassements, chaussées et béton",
    "shape": "<path d=\"M0 -19L19 0L0 19L-19 0ZM-19 0H19M0 -19V19\"/><path d=\"M-3 -3H3V3H-3Z\" fill=\"@fill\"/>",
    "color": "#D86018"
  },
  {
    "id": "cb",
    "name": "Carottage béton",
    "group": "Terrassements, chaussées et béton",
    "shape": "<circle r=\"18\"/><circle r=\"11\"/><path d=\"M-7 -7L-3 -3M5 -8L9 -4M-8 6L-4 10M4 4L8 8\"/>",
    "color": "#D86018"
  },
  {
    "id": "scl",
    "name": "Scléromètre",
    "group": "Terrassements, chaussées et béton",
    "shape": "<rect x=\"-16\" y=\"-16\" width=\"32\" height=\"32\"/><path d=\"M-8 10L8 -10M0 -10H8V-2M-8 10L-13 5\"/>",
    "color": "#D86018"
  },
  {
    "id": "ep",
    "name": "Épaisseur",
    "group": "Terrassements, chaussées et béton",
    "shape": "<path d=\"M-19 -13H19M-19 13H19M0 -13V13M-5 -8L0 -13L5 -8M-5 8L0 13L5 8\"/>",
    "color": "#D86018"
  },
  {
    "id": "repere",
    "name": "Repère terrain",
    "group": "Repères topographiques",
    "shape": "<circle r=\"11\" fill=\"@background\"/><path d=\"M-21 0H21M0 -21V21\"/><path d=\"M0 -3A3 3 0 1 1 0 3A3 3 0 1 1 0 -3\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "borne",
    "name": "Borne",
    "group": "Repères topographiques",
    "shape": "<rect x=\"-16\" y=\"-16\" width=\"32\" height=\"32\"/><path d=\"M-5 -5H5V5H-5Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "topo",
    "name": "Point topographique",
    "group": "Repères topographiques",
    "shape": "<path d=\"M-21 0H21M0 -21V21\"/>",
    "color": "#002C77"
  },
  {
    "id": "regard_r",
    "name": "Regard circulaire",
    "group": "Repères topographiques",
    "shape": "<circle r=\"18\"/><circle r=\"11\"/><path d=\"M-8 -8L8 8M-8 8L8 -8\"/>",
    "color": "#002C77"
  },
  {
    "id": "regard_c",
    "name": "Regard carré",
    "group": "Repères topographiques",
    "shape": "<rect x=\"-16\" y=\"-16\" width=\"32\" height=\"32\"/><rect x=\"-11\" y=\"-11\" width=\"22\" height=\"22\"/><path d=\"M-11 -11L11 11M-11 11L11 -11\"/>",
    "color": "#002C77"
  },
  {
    "id": "angle",
    "name": "Angle remarquable",
    "group": "Repères topographiques",
    "shape": "<path d=\"M0 -21V0H21\"/><circle r=\"6\"/>",
    "color": "#002C77"
  },
  {
    "id": "poteau",
    "name": "Poteau",
    "group": "Repères topographiques",
    "shape": "<circle r=\"16\"/><path d=\"M0 -8A8 8 0 1 1 0 8A8 8 0 1 1 0 -8\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "alti",
    "name": "Repère altimétrique",
    "group": "Repères topographiques",
    "shape": "<path d=\"M0 -18L14 12H-14ZM-21 12H21\"/>",
    "color": "#002C77"
  },
  {
    "id": "station",
    "name": "Station topographique",
    "group": "Repères topographiques",
    "shape": "<path d=\"M0 -20L19 17H-19Z\"/><circle r=\"7\"/>",
    "color": "#002C77"
  },
  {
    "id": "cross",
    "name": "Croix",
    "group": "Géométrie",
    "shape": "<path d=\"M-20 0H20M0 -20V20\"/>",
    "color": "#002C77"
  },
  {
    "id": "crossx",
    "name": "Croix oblique",
    "group": "Géométrie",
    "shape": "<path d=\"M-15 -15L15 15M-15 15L15 -15\"/>",
    "color": "#002C77"
  },
  {
    "id": "circle",
    "name": "Cercle",
    "group": "Géométrie",
    "shape": "<circle r=\"16\" fill=\"@background\"/>",
    "color": "#002C77"
  },
  {
    "id": "circlefull",
    "name": "Cercle plein",
    "group": "Géométrie",
    "shape": "<path d=\"M0 -16A16 16 0 1 1 0 16A16 16 0 1 1 0 -16\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "half",
    "name": "Cercle divisé",
    "group": "Géométrie",
    "shape": "<circle r=\"16\" fill=\"@background\"/><path d=\"M0 -16A16 16 0 0 1 0 16Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "quadrant",
    "name": "Cercle quadrant",
    "group": "Géométrie",
    "shape": "<circle r=\"16\" fill=\"@background\"/><path d=\"M0 0V-16A16 16 0 0 1 16 0ZM0 0V16A16 16 0 0 1 -16 0Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "square",
    "name": "Carré",
    "group": "Géométrie",
    "shape": "<rect x=\"-16\" y=\"-16\" width=\"32\" height=\"32\" fill=\"@background\"/>",
    "color": "#002C77"
  },
  {
    "id": "squarefull",
    "name": "Carré plein",
    "group": "Géométrie",
    "shape": "<path d=\"M-16 -16H16V16H-16Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "squarecross",
    "name": "Carré croisé",
    "group": "Géométrie",
    "shape": "<rect x=\"-16\" y=\"-16\" width=\"32\" height=\"32\"/><path d=\"M-16 -16L16 16M-16 16L16 -16\"/>",
    "color": "#002C77"
  },
  {
    "id": "squarehalf",
    "name": "Carré divisé",
    "group": "Géométrie",
    "shape": "<rect x=\"-16\" y=\"-16\" width=\"32\" height=\"32\"/><path d=\"M-16 -16H16V16Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "triangle",
    "name": "Triangle",
    "group": "Géométrie",
    "shape": "<path d=\"M0 -19L18 15H-18Z\" fill=\"@background\"/>",
    "color": "#002C77"
  },
  {
    "id": "trianglefull",
    "name": "Triangle plein",
    "group": "Géométrie",
    "shape": "<path d=\"M0 -19L18 15H-18Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "inverse",
    "name": "Triangle inversé",
    "group": "Géométrie",
    "shape": "<path d=\"M-14 -7H14L0 19Z\" fill=\"@background\"/>",
    "color": "#002C77"
  },
  {
    "id": "inversefull",
    "name": "Triangle inversé plein",
    "group": "Géométrie",
    "shape": "<path d=\"M-14 -7H14L0 19Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "diamond",
    "name": "Losange",
    "group": "Géométrie",
    "shape": "<path d=\"M0 -20L20 0L0 20L-20 0Z\" fill=\"@background\"/>",
    "color": "#002C77"
  },
  {
    "id": "diamondfull",
    "name": "Losange plein",
    "group": "Géométrie",
    "shape": "<path d=\"M0 -20L20 0L0 20L-20 0Z\" fill=\"@fill\"/>",
    "color": "#002C77"
  },
  {
    "id": "diamondcross",
    "name": "Losange croisé",
    "group": "Géométrie",
    "shape": "<path d=\"M0 -20L20 0L0 20L-20 0ZM-20 0H20M0 -20V20\"/>",
    "color": "#002C77"
  },
  {
    "id": "water",
    "name": "Niveau d’eau",
    "group": "Observations et logs",
    "shape": "<path d=\"M-21 -9H21M-8 -9H8L0 5ZM-8 10H8M-4 15H4\"/>",
    "color": "#008BCC"
  },
  {
    "id": "waterstable",
    "name": "Niveau stabilisé",
    "group": "Observations et logs",
    "shape": "<path d=\"M-21 -9H21M-8 10H8M-4 15H4\"/><path d=\"M-8 -9H8L0 5Z\" fill=\"@fill\"/>",
    "color": "#008BCC"
  },
  {
    "id": "waterin",
    "name": "Venue d’eau",
    "group": "Observations et logs",
    "shape": "<path d=\"M-21 0H19M10 -8L19 0L10 8M-19 -9Q-14 -14 -9 -9T1 -9M-19 9Q-14 4 -9 9T1 9\"/>",
    "color": "#008BCC"
  },
  {
    "id": "waterloss",
    "name": "Perte d’eau",
    "group": "Observations et logs",
    "shape": "<path d=\"M-21 -9H21M0 -9V19M-7 12L0 19L7 12\"/>",
    "color": "#008BCC"
  },
  {
    "id": "piezolevel",
    "name": "Niveau piézométrique",
    "group": "Observations et logs",
    "shape": "<path d=\"M-6 -21V21M6 -21V21M-21 -4H21\"/><path d=\"M-6 -4H6V21H-6Z\" fill=\"@fill\"/>",
    "color": "#008BCC"
  },
  {
    "id": "dry",
    "name": "Absence d’eau",
    "group": "Observations et logs",
    "shape": "<path d=\"M0 -19Q-20 5 -10 14Q0 22 10 14Q20 5 0 -19ZM-18 -18L18 18\"/>",
    "color": "#008BCC"
  },
  {
    "id": "refus",
    "name": "Refus",
    "group": "Observations et logs",
    "shape": "<path d=\"M0 -20V4M-7 -3L0 4L7 -3M-18 10H18M-18 15H18\"/>",
    "color": "#002C77"
  },
  {
    "id": "sample_dist",
    "name": "Prélèvement remanié",
    "group": "Observations et logs",
    "shape": "<rect x=\"-11\" y=\"-19\" width=\"22\" height=\"38\"/><path d=\"M-11 -9L-1 -19M-11 3L11 -19M-11 15L11 -7M-3 19L11 5M9 19L11 17\"/>",
    "color": "#002C77"
  },
  {
    "id": "sample_intact",
    "name": "Prélèvement intact",
    "group": "Observations et logs",
    "shape": "<rect x=\"-11\" y=\"-19\" width=\"22\" height=\"38\"/><rect x=\"-7\" y=\"-14\" width=\"14\" height=\"28\"/>",
    "color": "#002C77"
  },
  {
    "id": "layerlimit",
    "name": "Limite de couche",
    "group": "Observations et logs",
    "shape": "<path d=\"M-21 0H21\" stroke-dasharray=\"6 2 1 2\"/>",
    "color": "#002C77"
  },
  {
    "id": "endbore",
    "name": "Fin de sondage",
    "group": "Observations et logs",
    "shape": "<path d=\"M-10 -20V10M10 -20V10M-20 10H20M-20 16H20M-10 10L-16 16M0 10L-6 16M10 10L4 16M20 10L14 16\"/>",
    "color": "#002C77"
  },
  {
    "id": "unknown",
    "name": "Zone non reconnue",
    "group": "Observations et logs",
    "shape": "<rect x=\"-12\" y=\"-18\" width=\"24\" height=\"36\" stroke-dasharray=\"3 3\"/><text x=\"0\" y=\"7\" text-anchor=\"middle\" font-size=\"21\" fill=\"@stroke\" stroke=\"none\">?</text>",
    "color": "#002C77"
  }
]

export const PREFIX18 = {
  "pmt": "PMT",
  "sc": "SC",
  "sd": "SD",
  "pd": "PD",
  "cpt": "CPT",
  "panda": "PANDA",
  "fouille": "F",
  "tariere": "T",
  "piezo": "PZ",
  "matsuo": "MAT",
  "lefranc": "LEF",
  "lugeon": "LUG",
  "porchet": "POR",
  "double_ring": "DI",
  "nasberg": "NAS",
  "ev2": "EV2",
  "evd": "EVd",
  "density": "D",
  "roadcore": "C",
  "deflection": "DEF",
  "sampling": "PR",
  "concretecore": "CB",
  "sclerometer": "SCL",
  "thickness": "EP"
}

export const PREFIX18_SYMBOLE = {
  "pmt": "pmt",
  "sc": "sc",
  "sd": "sd",
  "pd": "pd",
  "cpt": "cpt",
  "panda": "panda",
  "fouille": "fouille",
  "tariere": "tariere",
  "piezo": "piezo",
  "matsuo": "matsuo",
  "lefranc": "lefranc",
  "lugeon": "lugeon",
  "porchet": "porchet",
  "double_ring": "anneaux",
  "nasberg": "nasberg",
  "ev2": "ev2",
  "evd": "evd",
  "density": "densite",
  "roadcore": "car",
  "deflection": "def",
  "sampling": "prl",
  "concretecore": "cb",
  "sclerometer": "scl",
  "thickness": "ep"
}

export const PALETTE_NGE = ['#002C77','#F6BE00','#008BCC','#D86018','#5560A4','#C8102E','#9EA700','#A20067','#00A5BD','#7C878E','#6068B2','#A09074','#D0D0CE','#000000','#FFFFFF']

export function symbolById(id) {
  return SYMBOL_CATALOG.find((item) => item.id === id) || SYMBOL_CATALOG[0]
}

export function styleFor(id, stored) {
  const symbol = symbolById(stored?.symbol || id)
  return {
    symbol: symbol.id,
    stroke: symbol.color,
    fill: symbol.color,
    background: '#FFFFFF',
    filled: true,
    size: 24,
    thickness: 2,
    rotation: 0,
    label: true,
    text: symbol.color,
    font: 12,
    offset: 5,
    pos: 'NE',
    labelRotation: 0,
    ...(stored || {}),
  }
}

export function refStyle(stored) {
  return styleFor('repere', stored)
}

export function glyphMarkup(style) {
  const st = styleFor(style?.symbol || 'repere', style)
  const shape = symbolById(st.symbol).shape
    .replaceAll('@stroke', st.stroke)
    .replaceAll('@fill', st.filled ? st.fill : 'none')
    .replaceAll('@background', st.filled ? st.background : 'none')
  return { style: st, shape }
}

export function methodologiesV187() {
  return Object.keys(PREFIX18).map((cle) => {
    const symbole = symbolById(PREFIX18_SYMBOLE[cle])
    return {
      id: cle,
      symbole_id: symbole.id,
      name: symbole.name,
      prefix: PREFIX18[cle],
    }
  })
}
