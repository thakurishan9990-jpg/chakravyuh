import type { ReactNode } from "react";

export function EmptyState({ children, dense = false }: { children: ReactNode; dense?: boolean }) {
  return (
    <div
      className={`border border-dashed border-border rounded-[14px] text-center text-text-muted text-[13px] ${
        dense ? "py-6" : "py-[52px]"
      }`}
    >
      {children}
    </div>
  );
}
