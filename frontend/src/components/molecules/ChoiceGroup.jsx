import { Check } from 'lucide-react';
import { cn } from '../../utils/cn';
import { Checkbox, Icon, Radio } from '../atoms';

/**
 * RadioGroup Molecule — Single choice from a set of sharp Radio atoms.
 */
export function RadioGroup({
  name,
  options = [],
  value,
  onChange,
  direction = 'vertical',
  className,
}) {
  return (
    <div
      role="radiogroup"
      className={cn(
        'flex gap-3',
        direction === 'horizontal' ? 'flex-row flex-wrap gap-6' : 'flex-col',
        className
      )}
    >
      {options.map((opt) => (
        <Radio
          key={opt.value}
          id={`${name}-${opt.value}`}
          name={name}
          value={opt.value}
          checked={value === opt.value}
          onChange={onChange}
          label={opt.label}
          description={opt.description}
          disabled={opt.disabled}
        />
      ))}
    </div>
  );
}

/**
 * CheckboxGroup Molecule — Multi-choice from a set of sharp Checkbox atoms.
 */
export function CheckboxGroup({
  name,
  options = [],
  values = [],
  onChange,
  direction = 'vertical',
  className,
}) {
  const toggle = (val, checked) => {
    if (checked) {
      onChange?.([...values, val]);
    } else {
      onChange?.(values.filter((v) => v !== val));
    }
  };

  return (
    <div
      className={cn(
        'flex gap-3',
        direction === 'horizontal' ? 'flex-row flex-wrap gap-6' : 'flex-col',
        className
      )}
    >
      {options.map((opt) => (
        <Checkbox
          key={opt.value}
          id={`${name}-${opt.value}`}
          checked={values.includes(opt.value)}
          onChange={(checked) => toggle(opt.value, checked)}
          label={opt.label}
          description={opt.description}
          disabled={opt.disabled}
        />
      ))}
    </div>
  );
}

/**
 * ChoiceCards Molecule — Symmetrical sharp selectable cards (single or multi).
 * Uses sky-blue shadow elevation & inset top bar when selected (zero borders).
 */
export function ChoiceCards({
  options = [],
  value,
  onChange,
  multiple = false,
  columns = 3,
  className,
}) {
  const colClass = {
    2: 'grid-cols-1 sm:grid-cols-2',
    3: 'grid-cols-1 sm:grid-cols-3',
    4: 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4',
  }[columns] || 'grid-cols-1 sm:grid-cols-3';

  const isSelected = (val) =>
    multiple ? Array.isArray(value) && value.includes(val) : value === val;

  const handleClick = (val) => {
    if (multiple) {
      const current = Array.isArray(value) ? value : [];
      onChange?.(
        current.includes(val) ? current.filter((v) => v !== val) : [...current, val]
      );
    } else {
      onChange?.(val);
    }
  };

  return (
    <div className={cn('grid gap-4', colClass, className)}>
      {options.map((opt) => {
        const active = isSelected(opt.value);
        return (
          <button
            key={opt.value}
            type="button"
            disabled={opt.disabled}
            onClick={() => handleClick(opt.value)}
            className={cn(
              'p-4 text-left flex flex-col gap-1.5 cursor-pointer transition-all duration-150 focus-shadow',
              active
                ? 'bg-sky-tint shadow-sky'
                : 'bg-surface shadow-sm hover:bg-canvas',
              opt.disabled && 'opacity-50 cursor-not-allowed'
            )}
          >
            <div className="flex items-center justify-between gap-2">
              <span
                className={cn(
                  'text-[14px] font-bold',
                  active ? 'text-brand' : 'text-ink'
                )}
              >
                {opt.label}
              </span>
              <span
                className={cn(
                  'w-5 h-5 flex items-center justify-center shrink-0',
                  active ? 'bg-brand text-surface' : 'bg-canvas shadow-inset'
                )}
              >
                {active && <Icon as={Check} size={13} strokeWidth={2.5} />}
              </span>
            </div>
            {opt.description && (
              <span className="text-[12px] text-ink-secondary leading-[1.4]">
                {opt.description}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
