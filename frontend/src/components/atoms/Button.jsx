import { cn } from '../../utils/cn';

const BUTTON_VARIANTS = {
  primary: 'bg-brand text-surface shadow-sm hover:bg-brand-hover active:shadow-xs',
  sky: 'bg-sky text-surface shadow-sky hover:bg-sky-hover active:shadow-xs',
  white: 'bg-surface text-ink shadow-sm hover:bg-sky-tint active:shadow-xs',
  soft: 'bg-sky-soft text-brand hover:bg-sky-light/30',
  ghost: 'bg-transparent text-ink-secondary hover:bg-sky-tint hover:text-brand',
  danger: 'bg-danger text-surface shadow-sm hover:opacity-90',
};

const BUTTON_SIZES = {
  sm: 'h-9 px-4 text-[14px]',
  md: 'h-10 px-5 text-[14px]',
  icon: 'h-9 w-9 p-0',
};

export function Button({
  variant = 'primary',
  size = 'md',
  fullWidth = false,
  leftIcon,
  rightIcon,
  disabled = false,
  type = 'button',
  className,
  children,
  ...props
}) {
  return (
    <button
      type={type}
      disabled={disabled}
      className={cn(
        'inline-flex items-center justify-center gap-2 font-semibold tracking-[-0.005em] transition-colors duration-150 cursor-pointer select-none focus-shadow',
        BUTTON_VARIANTS[variant],
        BUTTON_SIZES[size],
        fullWidth && 'w-full',
        disabled && 'opacity-50 cursor-not-allowed pointer-events-none',
        className
      )}
      {...props}
    >
      {leftIcon}
      {children}
      {rightIcon}
    </button>
  );
}
