interface LogoProps {
  /** Fixed pixel size (sets both width and height via inline style). Omit and
   * size the icon with `className` (e.g. Tailwind width/height utilities)
   * instead when it needs to scale responsively. */
  size?: number;
  className?: string;
}

// The square-spiral labyrinth mark - matches the primary brand color and
// appears in the sidebar, the dashboard hero, and the favicon.
export function Logo({ size, className = "" }: LogoProps) {
  return (
    <svg
      viewBox="0 0 200 200"
      className={className}
      style={size ? { width: size, height: size } : undefined}
      role="img"
      aria-label="Chakravyuh"
    >
      <rect width="200" height="200" rx="24" fill="var(--color-primary)" />
      <path
        d="M 93.5 100.0 L 106.5 100.0 L 106.5 87.0 L 80.5 87.0 L 80.5 113.0 L 119.5 113.0 L 119.5 74.0 L 67.5 74.0 L 67.5 126.0 L 132.5 126.0 L 132.5 61.0 L 54.5 61.0 L 54.5 139.0 L 145.5 139.0 L 145.5 44.0"
        fill="none"
        stroke="#ffffff"
        strokeWidth="9"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
