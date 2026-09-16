import type { ButtonHTMLAttributes, ReactNode } from "react";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  variant?: "primary" | "secondary" | "ghost";
  size?: "md" | "sm";
}

export function Button({
  children,
  variant = "secondary",
  size = "md",
  className = "",
  ...rest
}: ButtonProps) {
  const base =
    "inline-flex items-center justify-center gap-2 rounded-full font-bold whitespace-nowrap disabled:opacity-50 disabled:pointer-events-none";

  const sizing = size === "md" ? "px-[24px] py-[12px] text-[14px]" : "px-[16px] py-[9px] text-[12.5px]";

  const variants: Record<string, string> = {
    primary: "btn-primary",
    secondary: "btn-secondary",
    ghost: "text-text-secondary hover:text-text hover:bg-secondary transition-colors duration-[180ms]",
  };

  return (
    <button className={`${base} ${sizing} ${variants[variant]} ${className}`} {...rest}>
      {children}
    </button>
  );
}
