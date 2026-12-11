/**
 * Lightweight className merger (zero extra dependencies).
 */
export function cn(...classes) {
  return classes.filter(Boolean).join(' ');
}
