import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import { Icon } from '../components/atoms';

const ToastContext = createContext(null);

let globalToastHandler = null;

/**
 * Module-level toastr bridge so hooks, API utilities, or components can emit toasts anywhere.
 */
export const toast = {
  success: (message, title = 'Success') => globalToastHandler?.({ type: 'success', title, message }),
  error: (message, title = 'Error') => globalToastHandler?.({ type: 'error', title, message }),
  warning: (message, title = 'Warning') => globalToastHandler?.({ type: 'warning', title, message }),
  info: (message, title = 'Info') => globalToastHandler?.({ type: 'info', title, message }),
};

const TYPE_STYLES = {
  success: {
    bar: 'bg-brand',
    iconBg: 'bg-sky-soft text-brand',
    titleColor: 'text-brand',
    icon: CheckCircle2,
    duration: 4200,
  },
  error: {
    bar: 'bg-danger',
    iconBg: 'bg-danger-soft text-danger',
    titleColor: 'text-danger',
    icon: AlertCircle,
    duration: 6000,
  },
  warning: {
    bar: 'bg-[#D97706]',
    iconBg: 'bg-[#FEF3C7] text-[#B45309]',
    titleColor: 'text-[#B45309]',
    icon: AlertTriangle,
    duration: 5200,
  },
  info: {
    bar: 'bg-sky',
    iconBg: 'bg-sky-tint text-sky-hover',
    titleColor: 'text-sky-hover',
    icon: Info,
    duration: 4200,
  },
};

function ToastItem({ item, onDismiss }) {
  const style = TYPE_STYLES[item.type] || TYPE_STYLES.info;
  const timerRef = useRef(null);
  const remainingRef = useRef(item.duration || style.duration);
  const startedAtRef = useRef(Date.now());

  const startTimer = useCallback(() => {
    startedAtRef.current = Date.now();
    timerRef.current = setTimeout(() => {
      onDismiss(item.id);
    }, remainingRef.current);
  }, [item.id, onDismiss]);

  const pauseTimer = () => {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
      remainingRef.current = Math.max(800, remainingRef.current - (Date.now() - startedAtRef.current));
    }
  };

  useEffect(() => {
    startTimer();
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, [startTimer]);

  return (
    <div
      role={item.type === 'error' ? 'alert' : 'status'}
      onMouseEnter={pauseTimer}
      onMouseLeave={startTimer}
      className="pointer-events-auto bg-surface shadow-lg flex items-stretch overflow-hidden page-enter"
    >
      <div className={`w-1.5 shrink-0 ${style.bar}`} />
      <div className="flex-1 px-3.5 py-3 flex items-start gap-3 min-w-0">
        <div className={`w-7 h-7 flex items-center justify-center shrink-0 mt-0.5 ${style.iconBg}`}>
          <Icon as={style.icon} size={15} />
        </div>
        <div className="flex-1 min-w-0">
          {item.title && (
            <div className={`text-[12px] font-bold uppercase tracking-[0.3px] ${style.titleColor}`}>
              {item.title}
            </div>
          )}
          <div className="text-[14px] text-ink leading-[1.4] break-words mt-0.5">
            {item.message}
          </div>
        </div>
        <button
          type="button"
          onClick={() => onDismiss(item.id)}
          aria-label="Dismiss notification"
          className="text-ink-muted hover:text-ink p-0.5 cursor-pointer shrink-0"
        >
          <Icon as={X} size={14} />
        </button>
      </div>
    </div>
  );
}

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const lastSignatureRef = useRef({ key: '', ts: 0 });

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const clear = useCallback(() => {
    setToasts([]);
  }, []);

  const show = useCallback(({ type = 'info', title, message, duration }) => {
    if (!message) return;
    const text = typeof message === 'string' ? message : String(message);
    const sig = `${type}:${text}`;
    const now = Date.now();
    // Deduplicate identical consecutive toasts within 1.5s
    if (lastSignatureRef.current.key === sig && now - lastSignatureRef.current.ts < 1500) {
      return;
    }
    lastSignatureRef.current = { key: sig, ts: now };

    const id = `${now}-${Math.random().toString(36).slice(2, 7)}`;
    setToasts((prev) => [...prev.slice(-4), { id, type, title, message: text, duration }]);
  }, []);

  useEffect(() => {
    globalToastHandler = show;
    return () => {
      if (globalToastHandler === show) globalToastHandler = null;
    };
  }, [show]);

  const api = useMemo(
    () => ({
      show,
      dismiss,
      clear,
      success: (message, title = 'Success') => show({ type: 'success', title, message }),
      error: (message, title = 'Error') => show({ type: 'error', title, message }),
      warning: (message, title = 'Warning') => show({ type: 'warning', title, message }),
      info: (message, title = 'Info') => show({ type: 'info', title, message }),
    }),
    [show, dismiss, clear]
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div
        aria-live="polite"
        className="fixed top-4 right-4 z-[9999] flex flex-col gap-2.5 w-[calc(100vw-2rem)] max-w-[390px] pointer-events-none"
      >
        {toasts.map((item) => (
          <ToastItem key={item.id} item={item} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used inside ToastProvider');
  return ctx;
}
