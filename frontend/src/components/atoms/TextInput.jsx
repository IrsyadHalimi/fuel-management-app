import { useState } from 'react';
import { Eye, EyeOff } from 'lucide-react';
import { cn } from '../../utils/cn';
import { Icon } from './Icon';

export function TextInput({
  id,
  type = 'text',
  value,
  onChange,
  placeholder,
  leftIcon,
  rightElement,
  error = false,
  disabled = false,
  className,
  inputClassName,
  ...props
}) {
  const [showPassword, setShowPassword] = useState(false);
  const isPassword = type === 'password';
  const resolvedType = isPassword ? (showPassword ? 'text' : 'password') : type;

  return (
    <div
      className={cn(
        'flex items-center gap-2.5 h-10 bg-canvas px-3.5 shadow-inset transition-shadow duration-150',
        error ? 'focus-shadow-error' : 'focus-shadow',
        disabled && 'opacity-60 cursor-not-allowed',
        className
      )}
    >
      {leftIcon && <span className="text-ink-muted shrink-0">{leftIcon}</span>}
      <input
        id={id}
        type={resolvedType}
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        disabled={disabled}
        className={cn(
          'w-full h-full bg-transparent text-[14px] text-ink placeholder:text-ink-muted',
          disabled && 'cursor-not-allowed',
          inputClassName
        )}
        {...props}
      />
      {isPassword && (
        <button
          type="button"
          tabIndex={-1}
          onClick={() => setShowPassword((prev) => !prev)}
          className="text-ink-muted hover:text-brand cursor-pointer p-0.5"
          aria-label={showPassword ? 'Hide password' : 'Show password'}
        >
          <Icon as={showPassword ? EyeOff : Eye} size="sm" />
        </button>
      )}
      {!isPassword && rightElement}
    </div>
  );
}
