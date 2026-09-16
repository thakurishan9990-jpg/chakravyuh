import type { ReactNode } from "react";
import { Header } from "./Header";

export function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-page">
      <Header />
      <main className="max-w-[1400px] mx-auto px-5 sm:px-6 md:px-[40px] py-6 md:py-[40px]">
        {children}
      </main>
    </div>
  );
}

type HeroGradient = "dashboard" | "evidence" | "geography" | "analytics";

export function PageHeader({
  title,
  subtitle,
  gradient = "dashboard",
}: {
  title: string;
  subtitle?: string;
  gradient?: HeroGradient;
}) {
  return (
    <div className="mb-[32px] md:mb-[48px] animate-wipe-in">
      <h1
        className="text-gradient text-[clamp(40px,6.4vw,92px)] font-black leading-[0.92] tracking-[-0.03em] uppercase"
        style={{ "--text-gradient": `var(--gradient-hero-${gradient})` } as React.CSSProperties}
      >
        {title}
      </h1>
      {subtitle && (
        <p className="mt-3 text-[16px] sm:text-[19px] leading-[1.5] text-text-secondary max-w-[600px]">
          {subtitle}
        </p>
      )}
    </div>
  );
}

export function SectionHeading({ children }: { children: ReactNode }) {
  return (
    <h2 className="text-[22px] sm:text-[26px] md:text-[28px] font-black tracking-[-0.03em] text-text mb-4">
      {children}
    </h2>
  );
}
