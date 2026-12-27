/**
 * TRELON text wordmark.
 *
 * Temporary stand-in for the brand logo image. When the final TRELON logo
 * asset is available, swap the markup here for a `next/image` element and
 * every header that renders <TrelonWordmark /> picks it up automatically.
 */
type TrelonWordmarkProps = {
  className?: string;
};

export default function TrelonWordmark({ className = "" }: TrelonWordmarkProps) {
  return (
    <span
      aria-label="TRELON"
      className={`inline-block font-extrabold tracking-[0.18em] leading-none bg-gradient-to-r from-white via-violet-200 to-pink-300 bg-clip-text text-transparent ${className}`}
    >
      TRELON
    </span>
  );
}
