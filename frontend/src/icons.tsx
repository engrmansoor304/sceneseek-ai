const glyphs={
  picture:"M4 3h16q1 0 1 1v16q0 1-1 1H4q-1 0-1-1V4q0-1 1-1ZM3 17l5-5 4 4 4-6 5 6M10 8a1.5 1.5 0 1 1-3 0 1.5 1.5 0 1 1 3 0",
  ground:"M9 3H4q-1 0-1 1v5m12-6h5q1 0 1 1v5M3 15v5q0 1 1 1h5m6 0h5q1 0 1-1v-5M7 7h10v10H7Z",
  spatial:"M3 4h7v7H3zm11 9h7v7h-7zM14 7h6m-2-2 2 2-2 2M9 17H3m2-2-2 2 2 2",
  segment:"M12 3 3 8l9 5 9-5zM3 12l9 5 9-5M3 16l9 5 9-5",
  track:"M3 5h12q1 0 1 1v12q0 1-1 1H3q-1 0-1-1V6q0-1 1-1Zm13 5 6-4v12l-6-4",
  history:"M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v6l3 2",
  plug:"m14 5 3-3m2 8 3-3M5 13l6 6m-3-3-6 6M8 10l6 6 6-6-6-6zM5 13l3-3m3 9 3-3",
  upload:"M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5",
  minus:"M5 12h14",plus:"M5 12h14M12 5v14",fit:"M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5M8 9h8v6H8z",
  expand:"M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5",
  close:"m6 6 12 12M18 6 6 18", left:"m15 5-7 7 7 7",right:"m9 5 7 7-7 7",
  down:"m6 9 6 6 6-6",play:"M6 4v16l13-8Z", stop:"M6 6h12v12H6z",
  model:"m12 2 9 5v10l-9 5-9-5V7zm0 10 9-5M3 7l9 5v10M8 5l9 5",
  language:"M2 5h12M8 2v3m3 0q0 8-8 12m2-9q2 5 6 7m1 6 5-13 5 13m-8-5h6",
  controls:"M3 6h4m4 0h10M3 17h10m4 0h4M11 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  results:"M4 3h16v18H4zM8 8h8m-8 4h8m-8 4h4",
  tag:"M3 3h10l9 9-10 10-9-9zM8 8h.1",
  lock:"M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3m-4 5v2",
  info:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 11v5m0-9v.5",
  text:"M3 6h18M3 12h11M3 18h8m6-4 4 4-4 4m-3-4h7",
  check:"m4 12 5 5L20 6",download:"M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5",
  layers:"M4 5h16v14H4zM8 5v14m4-9h5m-5 4h3",
  eye:"M2 12q10-15 20 0-10 15-20 0Zm13 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
  spark:"m9 5 2 6 6 2-6 2-2 6-2-6-6-2 6-2zm9-3v6m-3-3h6"
}
export type Glyph=keyof typeof glyphs
export function Icon({name,size=18}:{name:Glyph;size?:number}){
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={glyphs[name]}/></svg>
}
export function Logo(){
  return <svg viewBox="0 0 40 40" width="36" height="36" fill="none" aria-hidden="true">
    <path d="M14 4H8Q4 4 4 8v6m22-10h6q4 0 4 4v6M4 26v6q0 4 4 4h6m12 0h6q4 0 4-4v-6" stroke="#58e4ca" strokeWidth="3.2" strokeLinecap="round"/>
    <path d="M7 20q13-18 26 0-13 18-26 0Z" fill="#58e4ca"/><circle cx="20" cy="20" r="6" fill="#0e171b"/><circle cx="20" cy="20" r="3.1" fill="#a8fff0"/>
  </svg>
}

export function Illustration(){
  return <svg className="scene" viewBox="0 0 300 168" fill="none" aria-hidden="true">
    <defs>
      <linearGradient id="sky" x2="0" y2="1"><stop stopColor="#183038"/><stop offset="1" stopColor="#142027"/></linearGradient>
      <linearGradient id="peak" x2=".2" y2="1"><stop stopColor="#52d9c1" stopOpacity=".7"/><stop offset="1" stopColor="#1e4749" stopOpacity=".2"/></linearGradient>
      <linearGradient id="beam"><stop stopColor="#69f6df" stopOpacity="0"/><stop offset=".5" stopColor="#69f6df"/><stop offset="1" stopColor="#69f6df" stopOpacity="0"/></linearGradient>
      <clipPath id="edge"><rect x="65" y="31" width="170" height="106" rx="8"/></clipPath>
    </defs>
    <g stroke="#335158"><rect x="65" y="31" width="170" height="106" rx="8" fill="#13262c" transform="rotate(-10 150 84)"/>
    <rect x="65" y="31" width="170" height="106" rx="8" fill="#173036" transform="rotate(8 150 84)"/>
    <rect x="65" y="31" width="170" height="106" rx="8" fill="url(#sky)"/></g>
    <g clipPath="url(#edge)">
      <circle cx="186" cy="62" r="13" fill="#66dcc9"/><circle cx="186" cy="62" r="19" stroke="#366760" strokeDasharray="2 5"/>
      <path d="m63 109 32-31 12 9 26-30 47 52 25-24 32 26v28H63Z" fill="url(#peak)" stroke="#508984"/>
      <path d="m86 137 47-80-7 37 13-9 45 52M65 129l30-51-6 29 11-3" fill="#153339"/>
      <path d="m65 125 34-17 29 10 38-24 40 19 30-6v33H65" fill="#13272e" stroke="#5aa49b"/>
      <path d="M90 32v106m120-106v106M65 52h170M65 117h170" stroke="#aaffed" strokeOpacity=".1" strokeDasharray="3 4"/>
    </g>
    <path d="M81 31H70q-5 0-5 5v11M219 31h11q5 0 5 5v11M65 121v11q0 5 5 5h11m138 0h11q5 0 5-5v-11" stroke="#65edd1" strokeWidth="2.3" strokeLinecap="round"/>
    <path d="M19 93h262" stroke="url(#beam)" strokeWidth="1.5"/>
    <path d="M34 53h8m-4-4v8m221 60h8m-4-4v8" stroke="#488c88"/>
  </svg>
}
