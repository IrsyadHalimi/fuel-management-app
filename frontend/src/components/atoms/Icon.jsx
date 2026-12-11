import { cn } from '../../utils/cn';

const ICON_SIZES = {
  sm: 16,
  md: 18,
  lg: 22,
};

/**
 * Unified Lucide React Icon Atom.
 * Enforces 1 consistent icon style across the entire app (strokeWidth 1.75).
 */
export function Icon({
  as: LucideIcon,
  size = 'md',
  className,
  strokeWidth = 1.75,
  ...props
}) {
  if (!LucideIcon) return null;
  const px = typeof size === 'number' ? size : ICON_SIZES[size] || 18;
  return (
    <LucideIcon
      size={px}
      strokeWidth={strokeWidth}
      className={cn('shrink-0', className)}
      {...props}
    />
  );
}
