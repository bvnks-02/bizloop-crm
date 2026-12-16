import { PRODUCT } from '../../lib/host';

export default function Logo({ size = 32, withText = true, className = '', product = PRODUCT }) {
  return (
    <span className={`inline-flex items-center gap-2.5 ${className}`}>
      <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden>
        <defs>
          <linearGradient id="bl-g" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#7C3AED" />
            <stop offset="1" stopColor="#F59E0B" />
          </linearGradient>
        </defs>
        <rect width="40" height="40" rx="11" fill="#0F1026" />
        <path d="M12 20c0-4.4 3.1-7 6.6-7 5.6 0 7.2 14 12.8 14 3.5 0 6.6-2.6 6.6-7s-3.1-7-6.6-7c-5.6 0-7.2 14-12.8 14C15.1 27 12 24.4 12 20Z"
          transform="translate(-5 0)" fill="none" stroke="url(#bl-g)" strokeWidth="3.2" strokeLinecap="round" />
      </svg>
      {withText && (
        <span className="font-display text-lg font-bold leading-none tracking-tight text-ink-900 dark:text-white">
          Bizloop<span className="text-brand"> {product}</span>
        </span>
      )}
    </span>
  );
}
