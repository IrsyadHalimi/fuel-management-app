export function formatQty(val, uom = '') {
  const num = Number(val || 0);
  const formatted = num.toLocaleString('en-US', {
    minimumFractionDigits: num % 1 === 0 ? 0 : 1,
    maximumFractionDigits: 2,
  });
  return uom ? `${formatted} ${uom}` : formatted;
}

export function formatMeter(val) {
  if (val === null || val === undefined || val === '') return '—';
  const num = Number(val);
  if (Number.isNaN(num)) return String(val);
  return num.toLocaleString('en-US', {
    minimumFractionDigits: num % 1 === 0 ? 0 : 1,
    maximumFractionDigits: 2,
  });
}

export function todayISO() {
  return new Date().toISOString().slice(0, 10);
}

export function daysAgoISO(days = 6) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

export function nowTimeISO() {
  const now = new Date();
  return `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`;
}

export function formatTime(val) {
  if (!val) return '--:--';
  const str = String(val);
  return str.length >= 5 ? str.slice(0, 5) : str;
}

export function getInitials(name = '') {
  return (
    name
      .split(' ')
      .filter(Boolean)
      .slice(0, 2)
      .map((s) => s[0].toUpperCase())
      .join('') || 'FM'
  );
}

export function getStatusBadgeVariant(status) {
  switch (String(status || '').toUpperCase()) {
    case 'VALIDATED':
    case 'MATCH':
    case 'GRV':
    case 'TFI':
    case 'MAIN_HUB':
    case 'HEALTHY':
    case 'EFFICIENT':
    case 'RFU':
    case 'PRODUCTION':
      return 'blue';
    case 'OFI':
    case 'TFO':
    case 'DAY':
    case 'NIGHT':
    case 'PIT_TANK':
    case 'MOBILE_BOWSER':
    case 'MEDIUM':
    case 'NORMAL':
      return 'sky';
    case 'MISMATCH':
    case 'FLAGGED':
    case 'CRITICAL':
    case 'LOW':
    case 'OVER_BUDGET':
    case 'BD':
    case 'LBD':
      return 'danger';
    default:
      return 'muted';
  }
}

export const TRX_TYPE_OPTIONS = [
  { value: 'OFI', label: 'OFI — Equipment Fuel Issue' },
  { value: 'GRV', label: 'GRV — Vendor Goods Receipt' },
  { value: 'TFI', label: 'TFI — Transfer Fuel In' },
  { value: 'TFO', label: 'TFO — Transfer Fuel Out' },
];

export const SHIFT_OPTIONS = [
  { value: '', label: 'All Shifts' },
  { value: 'DAY', label: 'Shift 1 (Day 06:00–17:59)' },
  { value: 'NIGHT', label: 'Shift 2 (Night 18:00–05:59)' },
];

export const SCREENING_STATUS_OPTIONS = [
  { value: '', label: 'All Statuses' },
  { value: 'Pending', label: 'Pending' },
  { value: 'Validated', label: 'Validated' },
  { value: 'Mismatch', label: 'Mismatch' },
  { value: 'Flagged', label: 'Flagged' },
];

export const STORAGE_TYPE_LABELS = {
  MAIN_HUB: 'Main Bulk Hub (Jetty)',
  PIT_TANK: 'Pit Skid Tank',
  MOBILE_BOWSER: 'Mobile Fuel Bowser',
  DAY_TANK: 'Day Tank',
};
