import { Check } from 'lucide-react';
import { cn } from '../../utils/cn';
import { Icon } from './Icon';

/**
 * Sharp 90-degree Checkbox Atom (Zero Border, Zero Radius, Shadow Only)
 */
export function Checkbox({
  id,
  checked = false,
  onChange,
  label,
  description,
  disabled = false,
  className,
}) {
  return (
    <label
      htmlFor={id}
      className={cn(
        'inline-flex items-start gap-3 select-none',
        disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
        className
      )}
    >
      <input
        id={id}
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange?.(e.target.checked)}
        disabled={disabled}
        className="sr-only"
      />
      <span
        className={cn(
          'w-5 h-5 mt-0.5 flex items-center justify-center shrink-0 transition-colors duration-150',
          checked
            ? 'bg-brand text-surface shadow-xs'
            : 'bg-canvas shadow-inset'
        )}
      >
        {checked && <Icon as={Check} size={14} strokeWidth={2.5} />}
      </span>
      {(label || description) && (
        <span className="flex flex-col">
          {label && <span className="text-[14px] font-bold text-ink leading-[1.4]">{label}</span>}
          {description && <span className="text-[12px] text-ink-muted">{description}</span>}
        </span>
      )}
    </label>
  );
}

/**
 * Sharp 90-degree Radio Atom (Square inner indicator to preserve zero-radius rule)
 */
export function Radio({
  id,
  name,
  value,
  checked = false,
  onChange,
  label,
  description,
  disabled = false,
  className,
}) {
  return (
    <label
      htmlFor={id}
      className={cn(
        'inline-flex items-start gap-3 select-none',
        disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
        className
      )}
    >
      <input
        id={id}
        type="radio"
        name={name}
        value={value}
        checked={checked}
        onChange={() => onChange?.(value)}
        disabled={disabled}
        className="sr-only"
      />
      <span
        className={cn(
          'w-5 h-5 mt-0.5 flex items-center justify-center shrink-0 transition-colors duration-150',
          checked ? 'bg-brand shadow-xs' : 'bg-canvas shadow-inset'
        )}
      >
        {checked && <span className="w-2 h-2 bg-surface block" />}
      </span>
      {(label || description) && (
        <span className="flex flex-col">
          {label && <span className="text-[14px] font-bold text-ink leading-[1.4]">{label}</span>}
          {description && <span className="text-[12px] text-ink-muted">{description}</span>}
        </span>
      )}
    </label>
  );
}

/**
 * Sharp 90-degree Toggle Switch Atom (Zero Radius, Shadow Only)
 */
export function Switch({
  id,
  checked = false,
  onChange,
  label,
  description,
  disabled = false,
  className,
}) {
  return (
    <label
      htmlFor={id}
      className={cn(
        'inline-flex items-center justify-between gap-3 select-none',
        disabled ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer',
        className
      )}
    >
      <input
        id={id}
        type="checkbox"
        role="switch"
        checked={checked}
        onChange={(e) => onChange?.(e.target.checked)}
        disabled={disabled}
        className="sr-only"
      />
      {(label || description) && (
        <span className="flex flex-col">
          {label && <span className="text-[14px] font-bold text-ink leading-[1.4]">{label}</span>}
          {description && <span className="text-[12px] text-ink-muted">{description}</span>}
        </span>
      )}
      <span
        className={cn(
          'w-11 h-6 p-1 flex items-center shrink-0 transition-colors duration-150',
          checked ? 'bg-sky shadow-xs justify-end' : 'bg-muted-bg shadow-inset justify-start'
        )}
      >
        <span className="w-4 h-4 bg-surface shadow-xs block" />
      </span>
    </label>
  );
}
