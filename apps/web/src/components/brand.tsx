// Event branding shared by server and client components: partner logos and the horizon silhouette.
import { API_URL } from "@/lib/api";

export const PARTNERS = [
  { key: "cda", name: "Capital Development Authority" },
  { key: "hec", name: "Higher Education Commission" },
  { key: "qau", name: "Department of Plant Sciences, Quaid-i-Azam University" },
] as const;

/** Official logos are served by the API from storage (they are not in git). */
export function PartnerLogo({
  k,
  name,
  className,
}: {
  k: string;
  name: string;
  className?: string;
}) {
  return (
    // eslint-disable-next-line @next/next/no-img-element -- served by the API, already sized and cached
    <img
      src={`${API_URL}/public/event-logos/${k}.webp`}
      alt={name}
      className={className}
    />
  );
}

/** Margalla hills and the Faisal Mosque, drawn as one silhouette: the horizon the poster's green band rises from. */
export function Horizon({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 1440 220"
      preserveAspectRatio="xMaxYMax slice"
      className={className}
      aria-hidden="true"
    >
      {/* far hills */}
      <path
        d="M0 150 C120 110 220 96 330 118 C430 138 520 84 650 92 C760 98 860 132 980 112 C1100 92 1210 70 1320 96 C1380 110 1420 122 1440 126 V220 H0 Z"
        fill="var(--sage)"
      />
      {/* Faisal Mosque: four minarets and the tent-shaped hall */}
      <g fill="#a9c3a6">
        <rect x="1046" y="62" width="6" height="104" />
        <path d="M1046 62 L1049 44 L1052 62 Z" />
        <rect x="1196" y="62" width="6" height="104" />
        <path d="M1196 62 L1199 44 L1202 62 Z" />
        <rect x="1082" y="86" width="5" height="80" />
        <path d="M1082 86 L1084.5 72 L1087 86 Z" />
        <rect x="1161" y="86" width="5" height="80" />
        <path d="M1161 86 L1163.5 72 L1166 86 Z" />
        <path d="M1092 166 L1124 104 L1156 166 Z" />
      </g>
      {/* near hills, in the band colour, so the hero flows into the green section below */}
      <path
        d="M0 182 C160 150 300 168 430 160 C590 150 690 124 840 142 C980 158 1080 176 1230 160 C1330 150 1400 156 1440 160 V220 H0 Z"
        fill="var(--forest)"
      />
    </svg>
  );
}
