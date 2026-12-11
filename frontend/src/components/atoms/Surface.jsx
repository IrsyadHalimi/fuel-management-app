import { cn } from '../../utils/cn';

const BADGE_VARIANTS = {
  blue: 'bg-brand text-surface',
  sky: 'bg-sky-soft text-brand',
  muted: 'bg-muted-bg text-ink-secondary',
  danger: 'bg-danger-soft text-danger',
};

export function Badge({ variant = 'sky', className, children, ...props }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 px-2.5 py-1 text-[12px] font-semibold tracking-[0.01em] leading-none',
        BADGE_VARIANTS[variant],
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
}

const AVATAR_SIZES = {
  sm: 'w-8 h-8 text-[12px]',
  md: 'w-9 h-9 text-[12px]',
  lg: 'w-10 h-10 text-[14px]',
};

const AVATAR_TONES = {
  brand: 'bg-brand text-surface',
  sky: 'bg-sky text-surface',
  soft: 'bg-sky-soft text-brand',
};

export function Avatar({
  initials = 'AD',
  size = 'md',
  tone = 'brand',
  className,
}) {
  return (
    <div
      className={cn(
        'inline-flex items-center justify-center font-semibold tracking-[0.02em] shrink-0 select-none',
        AVATAR_SIZES[size],
        AVATAR_TONES[tone],
        className
      )}
    >
      {initials}
    </div>
  );
}

const ELEVATIONS = {
  none: '',
  xs: 'shadow-xs',
  sm: 'shadow-sm',
  md: 'shadow-md',
  sky: 'shadow-sky',
};

export function Surface({
  as: Component = 'div',
  elevation = 'sm',
  tone = 'surface',
  className,
  children,
  ...props
}) {
  const bgMap = {
    surface: 'bg-surface',
    canvas: 'bg-canvas',
    skyTint: 'bg-sky-tint',
    skySoft: 'bg-sky-soft',
  };
  return (
    <Component
      className={cn(bgMap[tone], ELEVATIONS[elevation], className)}
      {...props}
    >
      {children}
    </Component>
  );
}

const BAR_TONES = {
  skyLight: 'bg-sky-light',
  sky: 'bg-sky',
  brand: 'bg-brand',
};

export function AccentBar({ tone = 'skyLight', className }) {
  return <div className={cn('w-full h-[3px]', BAR_TONES[tone], className)} />;
}
