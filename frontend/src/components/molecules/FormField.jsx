import { cn } from '../../utils/cn';
import { Label, Text } from '../atoms';

/**
 * FormField Molecule:
 * Wraps any Input Atom or Dropdown Molecule with consistent label, helper, and error feedback.
 */
export function FormField({
  id,
  label,
  required = false,
  helperText,
  error,
  className,
  children,
}) {
  return (
    <div className={cn('flex flex-col gap-1.5', className)}>
      {label && (
        <Label htmlFor={id} required={required}>
          {label}
        </Label>
      )}
      {children}
      {error ? (
        <Text as="span" size="sm" tone="danger" weight="bold">
          {error}
        </Text>
      ) : helperText ? (
        <Text as="span" size="sm" tone="muted">
          {helperText}
        </Text>
      ) : null}
    </div>
  );
}
