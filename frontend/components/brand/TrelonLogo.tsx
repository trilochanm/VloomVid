import React, { useId } from "react";

export interface TrelonLogoProps {
  variant?: "dark" | "light" | "monochrome";
  className?: string;
}

export function TrelonLogo({
  variant = "dark",
  className = "h-7 w-auto",
}: TrelonLogoProps) {
  const gradientId = useId();
  const textColor = variant === "light" ? "#090A0F" : "#FFFFFF";

  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 412 64"
      fill="none"
      role="img"
      aria-label="TRELON"
      className={`${variant === "dark" ? "trelon-logo-adaptive " : ""}${className}`}
    >
      <defs>
        <linearGradient
          id={gradientId}
          x1="142"
          y1="6"
          x2="196"
          y2="18"
          gradientUnits="userSpaceOnUse"
        >
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="100%" stopColor="#6366F1" />
        </linearGradient>
      </defs>

      {/* T (angled left top cut) */}
      <path d="M6 6H58V17.5H37V58H24.5V17.5H0L6 6Z" fill={textColor} />

      {/* R */}
      <path
        d="M72 6H105C119 6 128 13.5 128 24.5C128 33.5 122.2 39.8 113.2 41.8L129 58H113.8L99.5 42.8H84.5V58H72V6ZM84.5 16.5V32.5H103.8C110.8 32.5 115.2 29.3 115.2 24.5C115.2 19.7 110.8 16.5 103.8 16.5H84.5Z"
        fill={textColor}
      />

      {/* E (signature angled floating top bar) */}
      <path
        d="M144 6H196L190.5 17.5H144V6Z"
        fill={variant === "monochrome" ? textColor : `url(#${gradientId})`}
      />

      {/* E (body & bottom bar) */}
      <path
        d="M144 26.5H189V37.5H156.5V46.5H194V58H144V26.5Z"
        fill={textColor}
      />

      {/* L (angled right bottom cut) */}
      <path d="M210 6H222.5V46.5H260L254 58H210V6Z" fill={textColor} />

      {/* O */}
      <path
        fillRule="evenodd"
        clipRule="evenodd"
        d="M300 5C319.5 5 333 17 333 32C333 47 319.5 59 300 59C280.5 59 267 47 267 32C267 17 280.5 5 300 5ZM300 16.2C287.5 16.2 279.5 23 279.5 32C279.5 41 287.5 47.8 300 47.8C312.5 47.8 320.5 41 320.5 32C320.5 23 312.5 16.2 300 16.2Z"
        fill={textColor}
      />

      {/* N */}
      <path
        d="M350 6H362L388 39V6H400V58H388.5L362 24.5V58H350V6Z"
        fill={textColor}
      />
    </svg>
  );
}

export default TrelonLogo;
