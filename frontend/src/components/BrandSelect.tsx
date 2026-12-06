/** Brand / workspace filter and optional form selects (API: clients). */
import type { ClientWorkspace } from "@/lib/api";
import { BRAND_LABELS } from "@/lib/brandLabels";
import { cn } from "@/lib/utils";

const selectClass =
  "px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]";

export function BrandFilterSelect({
  value,
  onChange,
  brands,
  className,
  disabled,
}: {
  value: number | undefined;
  onChange: (id: number | undefined) => void;
  brands: ClientWorkspace[];
  className?: string;
  disabled?: boolean;
}) {
  return (
    <select
      className={cn(selectClass, className)}
      value={value ?? ""}
      disabled={disabled}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : undefined)}
      aria-label="Filter by brand"
    >
      <option value="">{BRAND_LABELS.filterAll}</option>
      {brands.map((c) => (
        <option key={c.id} value={c.id}>
          {c.name}
        </option>
      ))}
    </select>
  );
}

export function BrandOptionalSelect({
  value,
  onChange,
  brands,
  className,
  selectClassName,
  showHint = false,
  compact = false,
}: {
  value: number | undefined;
  onChange: (id: number | undefined) => void;
  brands: ClientWorkspace[];
  className?: string;
  selectClassName?: string;
  showHint?: boolean;
  compact?: boolean;
}) {
  const select = (
    <select
      className={cn(selectClass, "w-full", selectClassName)}
      value={value ?? ""}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : undefined)}
      aria-label={BRAND_LABELS.optionalLabel}
    >
      <option value="">{BRAND_LABELS.personal}</option>
      {brands.map((c) => (
        <option key={c.id} value={c.id}>
          {c.name}
        </option>
      ))}
    </select>
  );

  if (compact) {
    return <div className={className}>{select}</div>;
  }

  return (
    <div className={cn("space-y-1", className)}>
      <label className="text-[11px] font-medium text-zinc-600">{BRAND_LABELS.optionalLabel}</label>
      {select}
      {showHint && (
        <p className="text-[11px] text-zinc-500">{BRAND_LABELS.optionalHint}</p>
      )}
    </div>
  );
}
