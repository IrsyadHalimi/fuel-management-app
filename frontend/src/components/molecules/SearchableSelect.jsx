import { useEffect, useMemo, useRef, useState } from 'react';
import { Check, ChevronDown, Search, X } from 'lucide-react';
import { cn } from '../../utils/cn';
import { Badge, Icon } from '../atoms';

/**
 * SearchableSelect Molecule (Search Dropdown — Single or Multi-Select)
 * - Live search input inside the shadow-elevated dropdown panel.
 * - Supports multiple={false} (single value string) or multiple={true} (array of values).
 * - Zero borders, zero radius, DM Sans typography.
 */
export function SearchableSelect({
  id,
  options = [],
  value,
  onChange,
  multiple = false,
  placeholder = 'Search and select...',
  searchPlaceholder = 'Type to filter...',
  emptyText = 'No matching options',
  error = false,
  disabled = false,
  className,
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const containerRef = useRef(null);
  const searchInputRef = useRef(null);

  const selectedValues = useMemo(() => {
    if (multiple) return Array.isArray(value) ? value : [];
    return value ? [value] : [];
  }, [multiple, value]);

  const filteredOptions = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return options;
    return options.filter(
      (opt) =>
        opt.label.toLowerCase().includes(q) ||
        (opt.description && opt.description.toLowerCase().includes(q))
    );
  }, [options, query]);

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

  useEffect(() => {
    if (open) {
      setTimeout(() => searchInputRef.current?.focus(), 0);
    } else {
      setQuery('');
    }
  }, [open]);

  const handleSelect = (optValue) => {
    if (multiple) {
      const exists = selectedValues.includes(optValue);
      const next = exists
        ? selectedValues.filter((v) => v !== optValue)
        : [...selectedValues, optValue];
      onChange?.(next);
    } else {
      onChange?.(optValue);
      setOpen(false);
    }
  };

  const handleRemoveTag = (e, optValue) => {
    e.stopPropagation();
    if (!multiple) {
      onChange?.('');
    } else {
      onChange?.(selectedValues.filter((v) => v !== optValue));
    }
  };

  const selectedObjects = options.filter((o) => selectedValues.includes(o.value));

  return (
    <div ref={containerRef} className={cn('relative w-full', className)}>
      <div
        id={id}
        role="combobox"
        tabIndex={disabled ? -1 : 0}
        aria-expanded={open}
        aria-haspopup="listbox"
        onClick={() => !disabled && setOpen((prev) => !prev)}
        onKeyDown={(e) => {
          if (!disabled && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault();
            setOpen((prev) => !prev);
          }
        }}
        className={cn(
          'min-h-10 bg-canvas px-3.5 py-1.5 shadow-inset flex items-center justify-between gap-2 cursor-pointer transition-shadow duration-150',
          error ? 'focus-shadow-error' : 'focus-shadow',
          open && 'shadow-focus',
          disabled && 'opacity-60 cursor-not-allowed'
        )}
      >
        <div className="flex flex-wrap items-center gap-1.5 flex-1 min-w-0">
          {selectedObjects.length === 0 ? (
            <span className="text-[14px] text-ink-muted truncate">{placeholder}</span>
          ) : multiple ? (
            selectedObjects.map((item) => (
              <Badge key={item.value} variant="sky" className="pr-1.5">
                <span>{item.label}</span>
                {!disabled && (
                  <button
                    type="button"
                    onClick={(e) => handleRemoveTag(e, item.value)}
                    className="hover:text-ink cursor-pointer ml-0.5"
                    aria-label={`Remove ${item.label}`}
                  >
                    <Icon as={X} size={12} />
                  </button>
                )}
              </Badge>
            ))
          ) : (
            <span className="text-[14px] text-ink truncate">{selectedObjects[0].label}</span>
          )}
        </div>

        <span className="flex items-center gap-1 shrink-0 text-ink-muted">
          {selectedObjects.length > 0 && !disabled && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                onChange?.(multiple ? [] : '');
              }}
              className="hover:text-brand p-0.5 cursor-pointer"
              aria-label="Clear all"
            >
              <Icon as={X} size={14} />
            </button>
          )}
          <Icon
            as={ChevronDown}
            size="sm"
            className={cn('transition-transform duration-150', open && 'rotate-180 text-brand')}
          />
        </span>
      </div>

      {open && (
        <div className="absolute left-0 right-0 top-[calc(100%+4px)] z-40 bg-surface shadow-md">
          {/* Live Search Bar */}
          <div className="p-2 bg-sky-tint">
            <div className="flex items-center gap-2 h-9 bg-surface px-3 shadow-inset">
              <Icon as={Search} size="sm" className="text-ink-muted" />
              <input
                ref={searchInputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={searchPlaceholder}
                className="w-full h-full bg-transparent text-[14px] text-ink placeholder:text-ink-muted"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery('')}
                  className="text-ink-muted hover:text-brand cursor-pointer"
                >
                  <Icon as={X} size={14} />
                </button>
              )}
            </div>
          </div>

          <ul role="listbox" className="max-h-56 overflow-y-auto scrollbar-compact py-1">
            {filteredOptions.length === 0 ? (
              <li className="px-3.5 py-3 text-[14px] text-ink-muted text-center">
                {emptyText}
              </li>
            ) : (
              filteredOptions.map((opt) => {
                const isSelected = selectedValues.includes(opt.value);
                return (
                  <li
                    key={opt.value}
                    role="option"
                    aria-selected={isSelected}
                    onClick={() => !opt.disabled && handleSelect(opt.value)}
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
        </div>
      )}
    </div>
  );
}
