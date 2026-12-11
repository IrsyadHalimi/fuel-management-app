import { useEffect, useRef, useState } from 'react';
import { Check, ChevronDown, X } from 'lucide-react';
import { cn } from '../../utils/cn';
import { Icon } from '../atoms';

/**
 * SelectDropdown Molecule (Custom Sharp 90-degree Select Option)
 * Zero borders, zero border-radius, shadow-elevated popover menu.
 */
export function SelectDropdown({
  id,
  options = [],
  value = '',
  onChange,
  placeholder = 'Select an option...',
  clearable = false,
  error = false,
  disabled = false,
  className,
}) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef(null);

  const selectedOption = options.find((opt) => opt.value === value);

  useEffect(() => {
    const handleOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    const handleKey = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleKey);
    };
  }, []);

  return (
    <div ref={containerRef} className={cn('relative w-full', className)}>
      <button
        id={id}
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => !disabled && setOpen((prev) => !prev)}
        className={cn(
          'w-full h-10 bg-canvas px-3.5 shadow-inset flex items-center justify-between gap-2 text-[14px] text-left cursor-pointer transition-shadow duration-150',
          error ? 'focus-shadow-error' : 'focus-shadow',
          open && 'shadow-focus',
          disabled && 'opacity-60 cursor-not-allowed'
        )}
      >
        <span className={cn('truncate', selectedOption ? 'text-ink' : 'text-ink-muted')}>
          {selectedOption ? selectedOption.label : placeholder}
        </span>

        <span className="flex items-center gap-1 shrink-0 text-ink-muted">
          {clearable && selectedOption && !disabled && (
            <span
              role="button"
              tabIndex={-1}
              onClick={(e) => {
                e.stopPropagation();
                onChange?.('');
              }}
              className="hover:text-brand p-0.5"
              aria-label="Clear selection"
            >
              <Icon as={X} size={14} />
            </span>
          )}
          <Icon
            as={ChevronDown}
            size="sm"
            className={cn('transition-transform duration-150', open && 'rotate-180 text-brand')}
          />
        </span>
      </button>

      {open && (
        <ul
          role="listbox"
          className="absolute left-0 right-0 top-[calc(100%+4px)] z-40 bg-surface shadow-md max-h-60 overflow-y-auto scrollbar-compact py-1"
        >
          {options.length === 0 ? (
            <li className="px-3.5 py-2.5 text-[14px] text-ink-muted">No options available</li>
          ) : (
            options.map((opt) => {
              const isSelected = opt.value === value;
              return (
                <li
                  key={opt.value}
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => {
                    if (opt.disabled) return;
                    onChange?.(opt.value);
                    setOpen(false);
                  }}
                  className={cn(
                    'px-3.5 py-2.5 text-[14px] flex items-center justify-between gap-2 cursor-pointer transition-colors',
                    isSelected
                      ? 'bg-sky-soft text-brand font-bold shadow-active-bar'
                      : 'text-ink hover:bg-sky-tint',
                    opt.disabled && 'opacity-50 cursor-not-allowed'
                  )}
                >
                  <div className="flex flex-col">
                    <span>{opt.label}</span>
                    {opt.description && (
                      <span className="text-[12px] font-normal text-ink-muted">
                        {opt.description}
                      </span>
                    )}
                  </div>
                  {isSelected && <Icon as={Check} size="sm" className="text-brand" />}
                </li>
              );
            })
          )}
        </ul>
      )}
    </div>
  );
}
