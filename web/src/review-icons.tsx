const paths = {
  file: 'M13 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V10Zm0 0v7h7M8 14h8m-8 3h5',
  copy: 'M8 8h12v12H8zM4 16V4h12',
  check: 'm5 12 4 4L19 6',
  clock: 'M12 8v4l3 2m6-2a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
  hash: 'M5 9h15M4 15h15M10 4 7 20M17 4l-3 16',
  history: 'M3 12a9 9 0 1 1 2.6 6.4M3 6v6h6m3-4v4l3 2',
  shield: 'M12 22s7-3.5 7-10V5l-7-3-7 3v7c0 6.5 7 10 7 10Zm-3-10 2 2 4-4',
  download: 'M12 3v12m-4-4 4 4 4-4M4 16v4h16v-4',
  arrow: 'M5 12h14m-5-5 5 5-5 5',
  layers: 'm12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5',
  chevron: 'm6 9 6 6 6-6',
  lock: 'M7 10V7a5 5 0 1 1 10 0v3M5 10h14v11H5zm7 4v3',
  refresh: 'M20 11a8 8 0 1 0-2.3 6M20 4v7h-7',
  logout: 'M9 4H4v16h5m3-8h9m-4-4 4 4-4 4',
  inbox: 'M3 13 6 5h12l3 8v6H3v-6Zm0 0h6l1 2h4l1-2h6',
  receipt: 'M5 3h14v18l-3-2-4 2-4-2-3 2V3Zm4 5h6m-6 4h6m-6 4h3',
  alert: 'M12 8v5m0 3h.01M10.3 4.5 2.8 18a1.3 1.3 0 0 0 1.1 2h16.2a1.3 1.3 0 0 0 1.1-2L13.7 4.5a2 2 0 0 0-3.4 0Z',
  x: 'm6 6 12 12M18 6 6 18',
  panel: 'M3 4h18v16H3zM15 4v16',
  plus: 'M12 5v14M5 12h14',
  search: 'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0ZM15.5 15.5 21 21',
  key: 'M14 13a5.5 5.5 0 1 0-3-3L3 18v3h4v-3h3v-2Zm2.5-5.5h.01',
  settings: 'M4 7h3m4 0h9M4 17h9m4 0h3M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm6 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
  database: 'M20 6a8 3 0 1 1-16 0 8 3 0 1 1 16 0ZM4 6v12a8 3 0 0 0 16 0V6M4 12a8 3 0 0 0 16 0',
  branches: 'M9 6a3 3 0 1 1-6 0 3 3 0 1 1 6 0Zm0 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0ZM6 9v6m0-2h7a5 5 0 0 0 5-5m3-3a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
  user: 'M15.5 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0ZM5 20v-2.5a4 4 0 0 1 4-4h6a4 4 0 0 1 4 4V20',
  ring: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0Zm-13 0 3 3 5-6',
  arrowLeft: 'M19 12H5m5 5-5-5 5-5',
  spark: 'M10 4c1.2 6 2 7 8 8-6 1-6.8 2-8 8-1.2-6-2-7-8-8 6-1 6.8-2 8-8Zm9-2v6m-3-3h6',
} as const;

export function ReviewIcon({name, size = 16}: {name: keyof typeof paths; size?: number}) {
  return <svg className="review-icon" aria-hidden="true" width={size} height={size} viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
    <path d={paths[name]}/>
  </svg>;
}
