import type { HTMLAttributes, ReactNode } from "react";

type Padding = "metric" | "panel" | "hero" | "none";

const PADDING: Record<Padding, string> = {
  metric: "p-[20px]",
  panel: "p-[26px]",
  hero: "p-6 sm:p-8 md:p-[44px]",
  none: "",
};

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  padding?: Padding;
  hoverable?: boolean;
}

export function Card({
  children,
  padding = "panel",
  hoverable = false,
  className = "",
  ...rest
}: CardProps) {
  return (
    <div
      className={`card-surface rounded-[22px] ${hoverable ? "hoverable" : ""} ${PADDING[padding]} ${className}`}
      {...rest}
    >
      {children}
    </div>
  );
}
