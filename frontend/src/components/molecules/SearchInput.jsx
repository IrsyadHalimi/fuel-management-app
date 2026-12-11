import { Search, X } from 'lucide-react';
import { Icon, TextInput } from '../atoms';

export function SearchInput({
  value = '',
  onChange,
  onClear,
  placeholder = 'Search...',
  className,
  ...props
}) {
  return (
    <TextInput
      type="text"
      value={value}
      onChange={(e) => onChange?.(e.target.value)}
      placeholder={placeholder}
      leftIcon={<Icon as={Search} size="sm" />}
      rightElement={
        value ? (
          <button
            type="button"
            onClick={() => {
              onChange?.('');
              onClear?.();
            }}
            className="text-ink-muted hover:text-brand cursor-pointer p-0.5"
            aria-label="Clear search"
          >
            <Icon as={X} size="sm" />
          </button>
        ) : null
      }
      className={className}
      {...props}
    />
  );
}
