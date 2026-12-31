/** Brand logo that swaps with the theme: the dark-background variant under .dark, the light-background variant otherwise. */
export function BrandLogo({ width = 175, height = 40 }: { width?: number; height?: number }) {
  return (
    <>
      {/* eslint-disable-next-line @next/next/no-img-element -- static SVG, no optimisation needed */}
      <img src="/brand/skillradar-logo-light.svg" alt="SkillRadar" width={width} height={height} className="dark:hidden" />
      {/* eslint-disable-next-line @next/next/no-img-element -- static SVG, no optimisation needed */}
      <img src="/brand/skillradar-logo-dark.svg" alt="SkillRadar" width={width} height={height} className="hidden dark:block" />
    </>
  );
}
