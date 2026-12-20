const icons = {
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  overview:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  activity:'M2 12h5l3-9 4 18 3-9h5',
  list:'M4 5h16M4 12h16M4 19h16',
  deal:'M3 6h13l-3-3m3 3-3 3M21 18H8l3 3m-3-3 3-3',
  advisor:'M4 20v-6h3v6z M11 20V4h3v16z M18 20V9h3v11z',
  sun:'M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',
  moon:'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12',
  arrow:'m9 6 6 6-6 6',
  back:'M20 12H4m7-7-7 7 7 7',
  close:'m5 5 14 14M5 19 19 5',
  search:'M18 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0m-2 6 5 5',
  filter:'M3 7h3m4 0h11M3 17h10m4 0h4M6 4v6h4V4zM13 14v6h4v-6z',
  clock:'M12 7v5l3 2M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
  source:'M3 4h18v6H3z M3 14h18v6H3z M6 7h1m-1 10h1',
  info:'M12 11v5m0-9v.2M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
  calendar:'M3 6h18v15H3z M3 10h18M8 3v5m8-5v5'
};
const icon = key=>`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[key]}"/></svg>`;
const logo = `<svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="9" fill="#397AF5"/><path d="M6 11h20M16 11v14" stroke="white" stroke-width="3"/><path d="M5 22l6-6 5 4 10-12" stroke="#88F6CE" stroke-width="2.5" fill="none"/></svg>`;
