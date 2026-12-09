// Local stroke icons keep the workspace independent of remote fonts and assets.
const paths = {
  sidebar: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16m7-12-3 4 3 4"/>',
  inbox: '<path d="m3 14 3-9h12l3 9v5H3z"/><path d="M3 14h5l2 3h4l2-3h5"/>',
  flag: '<path d="M5 21V4c5-4 9 4 15 0v10c-6 4-10-4-15 0"/>',
  spark: '<path d="m12 3 2.2 6.8L21 12l-6.8 2.2L12 21l-2.2-6.8L3 12l6.8-2.2z"/>',
  person: '<circle cx="12" cy="8" r="3.5"/><path d="M5 21v-2a7 7 0 0 1 14 0v2"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  pin: '<path d="M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 0 1 14 0Z"/><circle cx="12" cy="10" r="2.2"/>',
  refresh: '<path d="M20 10a8 8 0 1 0-1.5 7M20 4v6h-6"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  filter: '<path d="M3 6h18M6 12h12M10 18h4"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 11h18m-13 4h3"/>',
  alert:
    '<path d="M10.4 4a1.8 1.8 0 0 1 3.2 0l8 14a2 2 0 0 1-1.7 3H4.1a2 2 0 0 1-1.7-3z"/><path d="M12 9v4m0 3v.2"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
  circlecheck: '<circle cx="12" cy="12" r="9"/><path d="m7.8 12 2.8 2.8 5.7-6"/>',
  car: '<path d="m4 11 2-6h12l2 6m-16 0h16l1 3v4H3v-4zM5 18v2m14-2v2M6 14h2m8 0h2"/>',
  chat: '<path d="M21 11.5a8.5 8.5 0 0 1-9 8.5 10 10 0 0 1-4-.8L3 21l1.4-5A8 8 0 0 1 3 11.5a9 9 0 0 1 18 0Z"/><path d="M8 11h.01m4 0h.01m4 0h.01"/>',
  sms: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m4 7 8 6 8-6"/>',
  details: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 9h8m-8 5h6"/>',
  arrow: '<path d="m9 5 7 7-7 7"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',
  tool: '<path d="M20 4a6 6 0 0 1-7.3 7.7l-7.1 7.2a2 2 0 0 1-2.8-2.8l7.2-7.2A6 6 0 0 1 17 2l-3.5 3.5 3 3Z"/>',
  hand: '<circle cx="10" cy="7.5" r="3"/><path d="M3 20v-2a6 6 0 0 1 10-4m4 0v6m-3-3h6"/>',
};
export function icon(name) {
  return (
    '<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
    (paths[name] || "") +
    "</svg>"
  );
}
