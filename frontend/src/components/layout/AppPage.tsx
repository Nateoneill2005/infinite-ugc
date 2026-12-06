/** Standard authenticated page wrapper — matches landing light editorial shell. */
import { ReactNode } from "react";
import { cn } from "@/lib/utils";

export function AppPage({
  children,
  className,
  wide,
}: {
  children: ReactNode;
  className?: string;
  wide?: boolean;
}) {
  return (
    <div
      className={cn(
        "app-page space-y-6",
        wide ? "max-w-none" : "",
        className,
      )}
    >
      {children}
    </div>
  );
}
