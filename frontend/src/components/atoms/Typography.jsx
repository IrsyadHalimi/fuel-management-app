import { cn } from '../../utils/cn';

/**
 * Strict 4-Size DM Sans Typography Scale (Optical Sizing Enabled):
 * - xl: 32px (Hero / KPI Display — bold, tight tracking)
 * - lg: 20px (Page / Section / Card Title — bold, balanced tracking)
 * - md: 14px (Body / Description / Table / Input / Subheading)
 * - sm: 12px (Eyebrow / Label / Subtitle / Caption / Badge)
 */
const HEADING_SIZES = {
  xl: 'text-[32px] font-bold leading-[1.18] tracking-[-0.025em]',
  lg: 'text-[20px] font-bold leading-[1.28] tracking-[-0.015em]',
  md: 'text-[14px] font-semibold leading-[1.4] tracking-[-0.005em]',
  sm: 'text-[12px] font-semibold leading-[1.4] tracking-[0.04em]',
};

const TEXT_SIZES = {
  md: 'text-[14px] leading-[1.55] tracking-[-0.003em]',
  sm: 'text-[12px] leading-[1.45] tracking-[0.005em]',
};

const TEXT_WEIGHTS = {
  normal: 'font-normal',
  medium: 'font-medium',
  semibold: 'font-semibold',
  bold: 'font-bold',
};

const TEXT_TONES = {
  primary: 'text-ink',
  secondary: 'text-ink-secondary',
  muted: 'text-ink-muted',
  sky: 'text-sky',
  brand: 'text-brand',
  white: 'text-surface',
  danger: 'text-danger',
};

export function Heading({
  as: Component = 'h2',
  size = 'lg',
  tone = 'primary',
  className,
  children,
  ...props
}) {
  return (
    <Component
      className={cn(HEADING_SIZES[size], TEXT_TONES[tone], className)}
      {...props}
    >
      {children}
    </Component>
  );
}

export function Text({
  as: Component = 'p',
  size = 'md',
  weight = 'normal',
  tone = 'secondary',
  className,
  children,
  ...props
}) {
  return (
    <Component
      className={cn(
        TEXT_SIZES[size],
        TEXT_WEIGHTS[weight] || TEXT_WEIGHTS.normal,
        TEXT_TONES[tone],
        className
      )}
      {...props}
    >
      {children}
    </Component>
  );
}

export function Label({
  htmlFor,
  required = false,
  className,
  children,
  ...props
}) {
  return (
    <label
      htmlFor={htmlFor}
      className={cn(
        'block text-[12px] font-semibold uppercase tracking-[0.05em] text-ink-secondary',
        className
      )}
      {...props}
    >
      {children}
      {required && <span className="ml-1 text-danger">*</span>}
    </label>
  );
}

export function Eyebrow({ icon, className, children, ...props }) {
  return (
    <div
      className={cn(
        'inline-flex items-center gap-2 bg-sky-soft px-3.5 py-1.5 text-[12px] font-semibold uppercase tracking-[0.06em] text-brand',
        className
      )}
      {...props}
    >
      {icon}
      <span>{children}</span>
    </div>
  );
}
