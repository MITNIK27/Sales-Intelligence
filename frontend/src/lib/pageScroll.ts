// The app frame scrolls inside one panel (layout/AppLayout.tsx), not the browser window, so
// `window.scrollTo` does nothing. Use these to move that panel instead.
export const PAGE_SCROLL_ID = "page-scroll";

export function scrollPageToTop(): void {
  const panel = document.getElementById(PAGE_SCROLL_ID);
  if (panel) panel.scrollTop = 0;
}
