function Grid() {
  return (
    <>
      {[40, 80, 120, 160, 200, 240, 280].map((x) => (
        <line key={`x${x}`} x1={x} y1="8" x2={x} y2="142" stroke="#dbe1ea" strokeWidth="1" />
      ))}
      {[30, 60, 90, 120].map((y) => (
        <line key={`y${y}`} x1="8" y1={y} x2="312" y2={y} stroke="#dbe1ea" strokeWidth="1" />
      ))}
    </>
  )
}

function Dot({ x, y, label, fill = '#ffcc00' }) {
  return (
    <>
      <circle cx={x} cy={y} r="7" fill={fill} stroke="#003170" strokeWidth="2" />
      {label ? <text x={x + 10} y={y + 4} fill="#003170" fontSize="12" fontFamily="Segoe UI, sans-serif">{label}</text> : null}
    </>
  )
}

const SCHEMES = {
  point() {
    return (
      <>
        <Dot x="70" y="48" label="P01" />
        <Dot x="150" y="42" label="P02" fill="#003170" />
        <Dot x="118" y="96" label="P03" />
        <Dot x="230" y="78" label="P04" fill="#003170" />
      </>
    )
  },
  line() {
    return (
      <>
        <polyline points="36,108 90,78 150,86 210,48 276,40" fill="none" stroke="#003170" strokeWidth="3" />
        {[[36, 108], [90, 78], [150, 86], [210, 48], [276, 40]].map(([x, y]) => <Dot key={`${x}-${y}`} x={x} y={y} />)}
      </>
    )
  },
  profile() {
    return (
      <>
        <line x1="28" y1="78" x2="292" y2="78" stroke="#003170" strokeWidth="2" strokeDasharray="5 4" />
        {[['PR1', 70], ['PR2', 150], ['PR3', 240]].map(([label, x]) => (
          <g key={label}>
            <line x1={x} y1="58" x2={x} y2="98" stroke="#003170" strokeWidth="2" />
            <Dot x={x} y="78" />
            <text x={x - 12} y="48" fill="#003170" fontSize="12" fontFamily="Segoe UI, sans-serif">{label}</text>
          </g>
        ))}
      </>
    )
  },
  surface() {
    return (
      <>
        <polygon points="48,96 70,46 150,40 168,100" fill="#003170" fillOpacity="0.12" stroke="#003170" strokeWidth="2" />
        <polygon points="150,48 250,36 276,96 168,108" fill="#ffcc00" fillOpacity="0.35" stroke="#003170" strokeWidth="2" />
        <text x="78" y="78" fill="#003170" fontSize="13" fontFamily="Segoe UI, sans-serif">Z01</text>
        <text x="196" y="78" fill="#003170" fontSize="13" fontFamily="Segoe UI, sans-serif">Z02</text>
      </>
    )
  },
  mesh() {
    return Array.from({ length: 20 }, (_, index) => (
      <circle key={index} cx={58 + (index % 5) * 48} cy={36 + Math.floor(index / 5) * 28} r="4" fill="#003170" />
    ))
  },
  structure() {
    return (
      <>
        <rect x="36" y="58" width="248" height="28" fill="none" stroke="#003170" strokeWidth="2" />
        <rect x="70" y="86" width="18" height="36" fill="none" stroke="#003170" strokeWidth="2" />
        <rect x="230" y="86" width="18" height="36" fill="none" stroke="#003170" strokeWidth="2" />
        <Dot x="79" y="72" />
        <Dot x="160" y="72" />
        <Dot x="239" y="108" />
      </>
    )
  },
  section() {
    return (
      <>
        <path d="M28 108 H120 L150 48 H230 L260 108 H292" fill="none" stroke="#003170" strokeWidth="2" />
        <line x1="150" y1="48" x2="150" y2="120" stroke="#dbe1ea" strokeWidth="2" />
        <Dot x="150" y="48" />
        <Dot x="190" y="48" />
      </>
    )
  },
  free() {
    return <path d="M36 100 C 80 20, 140 130, 190 60 S 270 30, 292 88" fill="none" stroke="#003170" strokeWidth="3" />
  },
}

export default function ToolPictogram({ id }) {
  const Scheme = SCHEMES[id] || SCHEMES.free
  return (
    <svg viewBox="0 0 320 150" className="h-28 w-full" role="img" aria-hidden="true">
      <rect width="320" height="150" rx="12" fill="#f4f7fb" />
      <Grid />
      <Scheme />
    </svg>
  )
}
