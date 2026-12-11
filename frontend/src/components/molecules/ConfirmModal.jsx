import { useEffect } from 'react';
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import { Button, Heading, Icon, Surface, Text } from '../atoms';

const VARIANT_CONFIG = {
  primary: {
    bar: 'bg-brand',
    iconBg: 'bg-sky-soft text-brand',
    icon: CheckCircle2,
    btnVariant: 'primary',
  },
  sky: {
    bar: 'bg-sky',
    iconBg: 'bg-sky-soft text-sky',
    icon: Info,
    btnVariant: 'sky',
  },
  danger: {
    bar: 'bg-danger',
    iconBg: 'bg-danger-soft text-danger',
    icon: AlertTriangle,
    btnVariant: 'danger',
  },
};

/**
 * ConfirmModal Molecule (Sharp 90-degree Clarity Grid Modal)
 * Zero borders, zero border-radius, shadow elevation only.
 */
export function ConfirmModal({
  open = false,
  title = 'Confirm Action',
  message = 'Are you sure you want to proceed?',
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'primary',
  onConfirm,
  onCancel,
}) {
  useEffect(() => {
    if (!open) return;
    const handleKey = (e) => {
      if (e.key === 'Escape') onCancel?.();
    };
    document.addEventListener('keydown', handleKey);
    return () => document.removeEventListener('keydown', handleKey);
  }, [open, onCancel]);

  if (!open) return null;

  const cfg = VARIANT_CONFIG[variant] || VARIANT_CONFIG.primary;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-ink/40"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
      onClick={onCancel}
    >
      <Surface
        elevation="md"
        className="w-full max-w-[440px] bg-surface shadow-lg flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className={`w-full h-[3px] ${cfg.bar}`} />

        <div className="p-6 flex flex-col gap-4">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-start gap-3 min-w-0">
              <div className={`w-9 h-9 flex items-center justify-center shrink-0 ${cfg.iconBg}`}>
                <Icon as={cfg.icon} size="md" />
              </div>
              <div className="min-w-0">
                <Heading id="confirm-modal-title" as="h3" size="lg">
                  {title}
                </Heading>
                <Text size="md" tone="secondary" className="mt-1.5 whitespace-pre-wrap break-words">
                  {message}
                </Text>
              </div>
            </div>
            <Button
              variant="ghost"
              size="icon"
              onClick={onCancel}
              aria-label="Close confirmation dialog"
              className="shrink-0"
            >
              <Icon as={X} size="sm" />
            </Button>
          </div>

          <div className="flex items-center justify-end gap-3 pt-2">
            <Button variant="white" size="sm" onClick={onCancel}>
              {cancelLabel}
            </Button>
            <Button variant={cfg.btnVariant} size="sm" onClick={onConfirm} autoFocus>
              {confirmLabel}
            </Button>
          </div>
        </div>
      </Surface>
    </div>
  );
}
