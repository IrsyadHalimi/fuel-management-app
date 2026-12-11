import { useEffect, useRef, useState } from 'react';
import { Database, Fuel, Truck } from 'lucide-react';
import { apiRequest } from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useDebounce } from '../../hooks/useDebounce';
import { formatQty, formatTime, getStatusBadgeVariant } from '../../utils/format';
import { Badge, Icon, Skeleton, Text } from '../atoms';
import { SearchInput } from './SearchInput';

/**
 * GlobalSearch Molecule (FuelFlow — FIMCS)
 * Debounced search across Fuel Transactions, Fleet Units & Storages.
 */
export function GlobalSearch({ onSelectResult, className }) {
  const { hasPermission } = useAuth();
  const [query, setQuery] = useState('');
  const debounced = useDebounce(query.trim(), 350);

  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState({ transactions: [], units: [], storages: [] });

  const containerRef = useRef(null);
  const reqIdRef = useRef(0);
  const canFuel = hasPermission('fuel:view');

  useEffect(() => {
    const handleOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) setOpen(false);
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
    if (debounced.length < 2) {
      setResults({ transactions: [], units: [], storages: [] });
      setLoading(false);
      return;
    }

    const reqId = ++reqIdRef.current;
    setLoading(true);

    Promise.all([
      canFuel
        ? apiRequest('/transactions', { params: { search: debounced, page_size: 5 } }).catch(() => ({ items: [] }))
        : Promise.resolve({ items: [] }),
      apiRequest('/masters/units', { params: { search: debounced, page_size: 4 } }).catch(() => ({ items: [] })),
      apiRequest('/masters/storages', { params: { search: debounced, page_size: 4 } }).catch(() => ({ items: [] })),
    ]).then(([tx, un, st]) => {
      if (reqId !== reqIdRef.current) return;
      setResults({
        transactions: tx.items || [],
        units: un.items || [],
        storages: st.items || [],
      });
      setLoading(false);
    });
  }, [debounced, canFuel]);

  const totalHits = results.transactions.length + results.units.length + results.storages.length;

  const handlePick = (targetTab, searchTerm) => {
    setOpen(false);
    setQuery('');
    onSelectResult?.(targetTab, searchTerm);
  };

  return (
    <div ref={containerRef} className={`relative w-full max-w-[380px] min-w-0 ${className || ''}`}>
      <SearchInput
        value={query}
        onChange={(val) => {
          setQuery(val);
          setOpen(val.trim().length > 0);
        }}
        onFocus={() => query.trim().length > 0 && setOpen(true)}
        placeholder="Search OFI/GRV code, Unit (HD785-01), Tank (PIT50L)..."
        className="w-full h-[38px]"
      />

      {open && (
        <div className="absolute left-0 right-0 top-[calc(100%+6px)] z-50 bg-surface shadow-lg max-h-[420px] overflow-y-auto scrollbar-compact">
          {query.trim().length < 2 ? (
            <div className="p-4 text-[12px] text-ink-muted">
              Type at least 2 characters to search Fuel Transactions, Fleet Units, or Storages.
            </div>
          ) : loading ? (
            <div className="p-4 flex flex-col gap-2.5">
              <Skeleton className="h-3 w-24" />
              <Skeleton className="h-9 w-full" />
              <Skeleton className="h-9 w-full" />
            </div>
          ) : totalHits === 0 ? (
            <div className="p-4 text-[14px] text-ink-muted text-center">
              No results found for &quot;{debounced}&quot;.
            </div>
          ) : (
            <div className="flex flex-col py-1">
              {results.transactions.length > 0 && (
                <div>
                  <div className="px-3.5 py-1.5 bg-canvas text-[12px] font-bold uppercase text-ink-muted flex items-center gap-1.5">
                    <Icon as={Fuel} size={13} className="text-sky" />
                    <span>Fuel Transactions</span>
                  </div>
                  {results.transactions.map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => handlePick('transactions', t.transaction_code)}
                      className="w-full px-3.5 py-2.5 text-left flex items-center justify-between gap-2 hover:bg-sky-tint cursor-pointer"
                    >
                      <div className="min-w-0">
                        <Text as="div" size="md" weight="bold" tone="primary" className="truncate">
                          {t.transaction_code} — {t.no_unit_sap || t.vendor_name || t.target_location_code}
                        </Text>
                        <Text as="div" size="sm" tone="muted">
                          {t.trx_date} {formatTime(t.jam_isi)} &bull; {t.location_code} &bull; {formatQty(t.qty_liters, 'L')}
                        </Text>
                      </div>
                      <Badge variant={getStatusBadgeVariant(t.screening_status)}>{t.screening_status}</Badge>
                    </button>
                  ))}
                </div>
              )}

              {results.units.length > 0 && (
                <div>
                  <div className="px-3.5 py-1.5 bg-canvas text-[12px] font-bold uppercase text-ink-muted flex items-center gap-1.5">
                    <Icon as={Truck} size={13} className="text-brand" />
                    <span>Fleet Units</span>
                  </div>
                  {results.units.map((u) => (
                    <button
                      key={u.id}
                      type="button"
                      onClick={() => handlePick('transactions', u.code_sap)}
                      className="w-full px-3.5 py-2.5 text-left flex items-center justify-between gap-2 hover:bg-sky-tint cursor-pointer"
                    >
                      <div className="min-w-0">
                        <Text as="div" size="md" weight="bold" tone="primary" className="truncate">
                          {u.code_sap} — {u.model_name}
                        </Text>
                        <Text as="div" size="sm" tone="muted">
                          Tank {formatQty(u.tank_capacity_liters, 'L')} &bull; Last HM: {u.last_hm} h
                        </Text>
                      </div>
                      <Badge variant={getStatusBadgeVariant(u.fleet_category)}>{u.fleet_category}</Badge>
                    </button>
                  ))}
                </div>
              )}

              {results.storages.length > 0 && (
                <div>
                  <div className="px-3.5 py-1.5 bg-canvas text-[12px] font-bold uppercase text-ink-muted flex items-center gap-1.5">
                    <Icon as={Database} size={13} className="text-sky" />
                    <span>Storage Tanks &amp; Bowsers</span>
                  </div>
                  {results.storages.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => handlePick('masters', s.storage_code)}
                      className="w-full px-3.5 py-2.5 text-left flex items-center justify-between gap-2 hover:bg-sky-tint cursor-pointer"
                    >
                      <div className="min-w-0">
                        <Text as="div" size="md" weight="bold" tone="primary" className="truncate">
                          {s.storage_code} — {s.name}
                        </Text>
                        <Text as="div" size="sm" tone="muted">
                          Cap: {formatQty(s.capacity_liters, 'L')} &bull; Flowmeter: {formatQty(s.current_flowmeter_reading)}
                        </Text>
                      </div>
                      <Badge variant={getStatusBadgeVariant(s.storage_type)}>{s.storage_type}</Badge>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
