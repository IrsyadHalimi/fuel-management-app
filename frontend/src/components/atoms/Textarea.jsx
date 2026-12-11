import { useRef } from 'react';
import { Calendar, Clock } from 'lucide-react';
import { cn } from '../../utils/cn';
import { Icon } from './Icon';

export function Textarea({
  id,
  value,
  onChange,
  placeholder,
  rows = 3,
  error = false,
  disabled = false,
  className,
  ...props
}) {
  return (
    <textarea
      id={id}
      rows={rows}
      value={value}
      onChange={onChange}
      placeholder={placeholder}
      disabled={disabled}
      className={cn(
        'w-full bg-canvas px-3.5 py-2.5 text-[14px] text-ink placeholder:text-ink-muted shadow-inset resize-y transition-shadow duration-150 scrollbar-compact',
        error ? 'focus-shadow-error' : 'focus-shadow',
        disabled && 'opacity-60 cursor-not-allowed',
        className
      )}
      {...props}
    />
  );
}

/**
 * DateInput Atom
 * - Native browser calendar icon is hidden via CSS so only ONE Lucide Calendar icon renders.
 * - Clicking anywhere inside the entire container immediately opens the calendar picker via showPicker().
 */
export function DateInput({
  id,
  value,
  onChange,
  error = false,
  disabled = false,
  className,
  ...props
}) {
  const inputRef = useRef(null);

  const openPicker = () => {
    if (disabled || !inputRef.current) return;
    inputRef.current.focus();
    if (typeof inputRef.current.showPicker === 'function') {
      try {
        inputRef.current.showPicker();
      } catch {
        // Ignore if picker is already open or browser restricts programmatic call
      }
    }
  };

  return (
    <div
      onClick={openPicker}
      className={cn(
        'flex items-center gap-2.5 h-10 bg-canvas px-3.5 shadow-inset transition-shadow duration-150 select-none',
        error ? 'focus-shadow-error' : 'focus-shadow',
        disabled ? 'opacity-60 cursor-not-allowed' : 'cursor-pointer',
        className
      )}
    >
      <Icon as={Calendar} size="sm" className="text-ink-muted pointer-events-none" />
      <input
        ref={inputRef}
        id={id}
        type="date"
        value={value}
        onChange={onChange}
        disabled={disabled}
        className={cn(
          'w-full h-full bg-transparent text-[14px] text-ink appearance-none',
          disabled ? 'cursor-not-allowed' : 'cursor-pointer'
        )}
        {...props}
      />
    </div>
  );
}

/**
 * TimeInput Atom
 * - Native browser clock icon is hidden via CSS so only ONE Lucide Clock icon renders.
 * - Clicking anywhere inside the container opens the time picker via showPicker().
 */
export function TimeInput({
  id,
  value,
  onChange,
  error = false,
  disabled = false,
  className,
  ...props
}) {
  const inputRef = useRef(null);

  const openPicker = () => {
    if (disabled || !inputRef.current) return;
    inputRef.current.focus();
    if (typeof inputRef.current.showPicker === 'function') {
      try {
        inputRef.current.showPicker();
      } catch {
        // Ignore if picker is already open or browser restricts programmatic call
      }
    }
  };

  return (
    <div
      onClick={openPicker}
      className={cn(
        'flex items-center gap-2.5 h-10 bg-canvas px-3.5 shadow-inset transition-shadow duration-150 select-none',
        error ? 'focus-shadow-error' : 'focus-shadow',
        disabled ? 'opacity-60 cursor-not-allowed' : 'cursor-pointer',
        className
      )}
    >
      <Icon as={Clock} size="sm" className="text-ink-muted pointer-events-none" />
      <input
        ref={inputRef}
        id={id}
        type="time"
        value={value}
        onChange={onChange}
        disabled={disabled}
        className={cn(
          'w-full h-full bg-transparent text-[14px] text-ink appearance-none',
          disabled ? 'cursor-not-allowed' : 'cursor-pointer'
        )}
        {...props}
      />
    </div>
  );
}
