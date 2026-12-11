import { createContext, useCallback, useContext, useRef, useState } from 'react';
import { ConfirmModal } from '../components/molecules';

const ConfirmContext = createContext(null);

/**
 * Global Promise-based Confirmation Dialog Provider (DRY).
 * Usage:
 *   const confirm = useConfirm();
 *   const ok = await confirm({ title: '...', message: '...', variant: 'danger' });
 *   if (!ok) return;
 */
export function ConfirmProvider({ children }) {
  const resolverRef = useRef(null);
  const [modalState, setModalState] = useState({
    open: false,
    title: '',
    message: '',
    confirmLabel: 'Confirm',
    cancelLabel: 'Cancel',
    variant: 'primary',
  });

  const confirm = useCallback((options = {}) => {
    return new Promise((resolve) => {
      resolverRef.current = resolve;
      setModalState({
        open: true,
        title: options.title || 'Confirm Action',
        message: options.message || 'Are you sure you want to continue?',
        confirmLabel: options.confirmLabel || 'Confirm',
        cancelLabel: options.cancelLabel || 'Cancel',
        variant: options.variant || 'primary',
      });
    });
  }, []);

  const handleClose = useCallback((result) => {
    setModalState((prev) => ({ ...prev, open: false }));
    if (resolverRef.current) {
      resolverRef.current(result);
      resolverRef.current = null;
    }
  }, []);

  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      <ConfirmModal
        open={modalState.open}
        title={modalState.title}
        message={modalState.message}
        confirmLabel={modalState.confirmLabel}
        cancelLabel={modalState.cancelLabel}
        variant={modalState.variant}
        onConfirm={() => handleClose(true)}
        onCancel={() => handleClose(false)}
      />
    </ConfirmContext.Provider>
  );
}

export function useConfirm() {
  const ctx = useContext(ConfirmContext);
  if (!ctx) throw new Error('useConfirm must be used inside ConfirmProvider');
  return ctx;
}
