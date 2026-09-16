import type { InputHTMLAttributes, SelectHTMLAttributes } from "react";

const fieldBase =
  "w-full bg-card border border-border-input rounded-[12px] py-[11px] px-[14px] text-[14px] text-text placeholder:text-text-muted outline-none transition-[border-color,box-shadow] duration-150 focus:border-primary focus:shadow-[0_0_0_3px_var(--color-primary-tint)]";

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  const { className = "", ...rest } = props;
  return <input className={`${fieldBase} ${className}`} {...rest} />;
}

export function Select(
  props: SelectHTMLAttributes<HTMLSelectElement> & { children: React.ReactNode },
) {
  const { className = "", children, ...rest } = props;
  return (
    <select className={`${fieldBase} ${className}`} {...rest}>
      {children}
    </select>
  );
}
