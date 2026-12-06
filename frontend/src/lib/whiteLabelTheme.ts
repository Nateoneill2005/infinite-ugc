/** Apply partner branding as CSS variables on :root. */

export interface PublicWhiteLabelConfig {
  client_id: number;
  slug?: string | null;
  brand_name: string;
  logo_url: string | null;
  primary_color: string;
  secondary_color: string;
  custom_domain?: string | null;
  domain_verified?: boolean;
  active?: boolean;
}

const DEFAULT_PRIMARY = "#1e40af";
const DEFAULT_SECONDARY = "#764ba2";

function hexToRgbTriplet(hex: string): string | null {
  const h = hex.replace("#", "").trim();
  if (h.length === 3) {
    const r = parseInt(h[0] + h[0], 16);
    const g = parseInt(h[1] + h[1], 16);
    const b = parseInt(h[2] + h[2], 16);
    return `${r} ${g} ${b}`;
  }
  if (h.length === 6) {
    const r = parseInt(h.slice(0, 2), 16);
    const g = parseInt(h.slice(2, 4), 16);
    const b = parseInt(h.slice(4, 6), 16);
    if ([r, g, b].some(Number.isNaN)) return null;
    return `${r} ${g} ${b}`;
  }
  return null;
}

export function applyWhiteLabelTheme(config: PublicWhiteLabelConfig | null) {
  const root = document.documentElement;
  if (!config) {
    root.removeAttribute("data-whitelabel");
    root.style.removeProperty("--wl-primary");
    root.style.removeProperty("--wl-secondary");
    root.style.removeProperty("--accent-soft");
    return;
  }

  const primary = config.primary_color || DEFAULT_PRIMARY;
  const secondary = config.secondary_color || DEFAULT_SECONDARY;
  root.dataset.whitelabel = "true";
  root.style.setProperty("--wl-primary", primary);
  root.style.setProperty("--wl-secondary", secondary);
  const rgb = hexToRgbTriplet(primary);
  if (rgb) root.style.setProperty("--accent-soft", rgb);
}

export function clearWhiteLabelTheme() {
  applyWhiteLabelTheme(null);
}

export const DEFAULT_BRAND_NAME = "Infinite UGC";

export function resolveBrandName(config: PublicWhiteLabelConfig | null | undefined): string {
  return config?.brand_name?.trim() || DEFAULT_BRAND_NAME;
}

export function resolveBrandAccent(config: PublicWhiteLabelConfig | null | undefined): string {
  return config?.primary_color || DEFAULT_PRIMARY;
}
