/** User-facing labels for brand workspaces (API still uses `clients`). */

export const BRAND_LABELS = {
  singular: "Brand",
  plural: "Brands",
  workspace: "Brand workspace",
  filterAll: "All",
  filterAllBrands: "All brands",
  personal: "Personal",
  personalProject: "Personal project",
  optionalLabel: "Brand (optional)",
  optionalHint: "Leave blank for personal projects",
  topBarAll: "All brands",
  sidebarHint: "Your brand or separate workspaces for agency clients",
  pageTitle: "Brands & Workspaces",
  pageSubtitle: (count: number) =>
    `${count} workspace${count === 1 ? "" : "s"} — optional; use one for your company or many for clients`,
  addBrand: "Add brand",
  newBrand: "New brand",
  noBrandsYet: "No brand workspaces yet",
  noBrandsDescription:
    "Optional — add a workspace to organize brand kits and campaigns, or skip and create content for your own brand.",
} as const;

export function brandDisplayName(
  clientId: number | null | undefined,
  brands: { id: number; name: string }[],
): string {
  if (!clientId) return BRAND_LABELS.personal;
  return brands.find((b) => b.id === clientId)?.name ?? BRAND_LABELS.personal;
}
