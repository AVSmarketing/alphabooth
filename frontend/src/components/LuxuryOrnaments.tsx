/**
 * Inline offline SVG luxury wedding ornaments (zero external assets).
 */

export function BotanicalDivider() {
  return (
    <div className="luxury-divider" aria-hidden="true">
      <span className="luxury-divider-line" />
      <svg
        width="116"
        height="24"
        viewBox="0 0 116 24"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className="luxury-divider-svg"
      >
        <path
          d="M58 14C50 11 40 12 28 15C35 10 46 8 58 14Z"
          stroke="currentColor"
          strokeWidth="1"
          strokeLinecap="round"
        />
        <path
          d="M58 14C66 11 76 12 88 15C81 10 70 8 58 14Z"
          stroke="currentColor"
          strokeWidth="1"
          strokeLinecap="round"
        />
        <path
          d="M44 12C40 7 36 5 31 6C35 9 39 11 44 12Z"
          stroke="currentColor"
          strokeWidth="0.95"
        />
        <path
          d="M72 12C76 7 80 5 85 6C81 9 77 11 72 12Z"
          stroke="currentColor"
          strokeWidth="0.95"
        />
        <path
          d="M36 14C30 16 24 19 18 18C23 14 29 13 36 14Z"
          stroke="currentColor"
          strokeWidth="0.9"
        />
        <path
          d="M80 14C86 16 92 19 98 18C93 14 87 13 80 14Z"
          stroke="currentColor"
          strokeWidth="0.9"
        />
        <circle cx="58" cy="12" r="2" fill="currentColor" />
      </svg>
      <span className="luxury-divider-line" />
    </div>
  );
}

export function AtelierCrest({ label = "A&B" }: { label?: string }) {
  return (
    <div className="atelier-crest" aria-hidden="true">
      <svg
        width="54"
        height="54"
        viewBox="0 0 54 54"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <path
          d="M27 5L44 11V25C44 35.5 36.5 44.5 27 49C17.5 44.5 10 35.5 10 25V11L27 5Z"
          stroke="#d6b77b"
          strokeWidth="1.2"
          fill="rgba(214, 183, 123, 0.06)"
        />
        <path
          d="M27 8.5L40.8 13.4V24.8C40.8 33.4 34.7 41 27 45C19.3 41 13.2 33.4 13.2 24.8V13.4L27 8.5Z"
          stroke="rgba(214, 183, 123, 0.45)"
          strokeWidth="0.8"
        />
      </svg>
      <span className="atelier-crest-text">{label}</span>
    </div>
  );
}
