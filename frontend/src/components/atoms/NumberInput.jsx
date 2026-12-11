import { cn } from '../../utils/cn';

/**
 * NumberInput Atom (Strict Text-Based Numeric Input)
 * - Uses type="text" + inputMode so NO browser spinner arrows ever appear.
 * - Automatically triggers value "0" when the user deletes/clears the input.
 * - Replaces leading "0" cleanly when typing a new digit (e.g. "0" + "5" -> "5").
 * - Supports optional allowDecimal, allowNegative, min, max, prefix, suffix.
 */
export function NumberInput({
  id,
  value = '0',
  onChange,
  allowDecimal = false,
  allowNegative = false,
  min,
  max,
  prefix,
  suffix,
  placeholder = '0',
  error = false,
  disabled = false,
  className,
  inputClassName,
  ...props
}) {
  const stringVal = value === '' || value === null || value === undefined ? '0' : String(value);

  const sanitize = (raw) => {
    let cleaned = raw;

    // Strip everything except digits (and optional dot / minus)
    if (allowDecimal && allowNegative) {
      cleaned = cleaned.replace(/[^0-9.-]/g, '');
    } else if (allowDecimal) {
      cleaned = cleaned.replace(/[^0-9.]/g, '');
    } else if (allowNegative) {
      cleaned = cleaned.replace(/[^0-9-]/g, '');
    } else {
      cleaned = cleaned.replace(/[^0-9]/g, '');
    }

    // Keep only leading minus if allowed
    if (allowNegative) {
      const hasMinus = cleaned.startsWith('-');
      cleaned = (hasMinus ? '-' : '') + cleaned.replace(/-/g, '');
    }

    // Keep only first decimal point if allowed
    if (allowDecimal) {
      const parts = cleaned.split('.');
      if (parts.length > 2) {
        cleaned = parts[0] + '.' + parts.slice(1).join('');
      }
      if (cleaned === '.') cleaned = '0.';
      if (cleaned === '-.') cleaned = '-0.';
    }

    // When user clears/deletes all digits -> trigger "0"
    if (cleaned === '' || cleaned === '-') {
      return '0';
    }

    // Strip redundant leading zeros (e.g., "05" -> "5", "-05" -> "-5"), preserving "0."
    if (allowNegative && cleaned.startsWith('-0') && cleaned.length > 2 && cleaned[2] !== '.') {
      cleaned = '-' + cleaned.slice(2).replace(/^0+/, '') || '0';
    } else if (cleaned.startsWith('0') && cleaned.length > 1 && cleaned[1] !== '.') {
      cleaned = cleaned.replace(/^0+/, '') || '0';
    }

    return cleaned;
  };

  const clampIfNeeded = (str) => {
    const parsed = Number(str);
    if (Number.isNaN(parsed)) return { str: '0', num: 0 };
    if (typeof min === 'number' && parsed < min) return { str: String(min), num: min };
    if (typeof max === 'number' && parsed > max) return { str: String(max), num: max };
    return { str, num: parsed };
  };

  const handleChange = (e) => {
    const raw = e.target.value;
    const sanitized = sanitize(raw);
    const num = Number(sanitized);
    onChange?.(sanitized, Number.isNaN(num) ? 0 : num);
  };

  const handleBlur = () => {
    // Normalize trailing dot like "12." -> "12" and clamp min/max
    let normalized = stringVal;
    if (normalized.endsWith('.')) {
      normalized = normalized.slice(0, -1) || '0';
    }
    const { str, num } = clampIfNeeded(normalized);
    if (str !== stringVal) {
      onChange?.(str, num);
    }
  };

  const handleFocus = (e) => {
    // Select all when value is "0" so user can immediately overwrite smoothly
    if (stringVal === '0') {
      e.target.select();
    }
  };

  return (
    <div
      className={cn(
        'flex items-center gap-2 h-10 bg-canvas px-3.5 shadow-inset transition-shadow duration-150',
        error ? 'focus-shadow-error' : 'focus-shadow',
        disabled && 'opacity-60 cursor-not-allowed',
        className
      )}
    >
      {prefix && (
        <span className="text-[12px] font-bold text-ink-muted shrink-0 select-none">
          {prefix}
        </span>
      )}
      <input
        id={id}
        type="text"
        inputMode={allowDecimal ? 'decimal' : 'numeric'}
        autoComplete="off"
        value={stringVal}
        onChange={handleChange}
        onBlur={handleBlur}
        onFocus={handleFocus}
        placeholder={placeholder}
        disabled={disabled}
        className={cn(
          'w-full h-full bg-transparent text-[14px] text-ink placeholder:text-ink-muted',
          disabled && 'cursor-not-allowed',
          inputClassName
        )}
        {...props}
      />
      {suffix && (
        <span className="text-[12px] font-bold text-ink-muted shrink-0 select-none">
          {suffix}
        </span>
      )}
    </div>
  );
}
