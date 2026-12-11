import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  CalendarRange,
  Database,
  Download,
  FileSpreadsheet,
  Layers,
  RefreshCw,
  Truck,
  Users,
  X,
} from 'lucide-react';
import { apiRequest, downloadCsv } from '../api/client';
import {
  Badge,
  Button,
  DateInput,
  Heading,
  Icon,
  Skeleton,
  Surface,
  Text,
} from '../components/atoms';
import { FormField, SearchableSelect } from '../components/molecules';
import { useToast } from '../context/ToastContext';
import { usePersistedState } from '../hooks/usePersistedState';
import {
  SHIFT_OPTIONS,
  daysAgoISO,
  formatMeter,
  formatQty,
  getStatusBadgeVariant,
  todayISO,
} from '../utils/format';

const REPORT_TABS = [
  { id: 'multi_station_fuel_balance', label: '1. Fuel Summary', icon: FileSpreadsheet },
  { id: 'unit_consumption', label: '2. Consumption / Unit', icon: Truck },
  { id: 'station_distribution', label: '3. Station Distribution', icon: Layers },
  { id: 'vendor_inward_gr', label: '4. GR Receipts', icon: Database },
  { id: 'audit_anomaly', label: '5. Anomaly Audit', icon: AlertTriangle },
  { id: 'fuelman_shift', label: '6. Fuelman Shift', icon: Users },
  { id: 'daily_reconciliation', label: '7. Reconciliation', icon: CalendarRange },
  { id: 'unit_model_consumption', label: '8. Unit Model', icon: BarChart3 },
];

export function ReportsPage() {
  const toast = useToast();
  const [activeReport, setActiveReport] = usePersistedState('fuel_active_report', 'multi_station_fuel_balance');
  const [filters, setFilters] = usePersistedState('fuel_report_filters', {
    start_date: daysAgoISO(6),
    end_date: todayISO(),
    shift: '',
    storage_id: '',
  });
  const [storages, setStorages] = useState([]);
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);

  // Drill-down detail modal for Multi-Station Daily Balance
  const [drilldown, setDrilldown] = useState(null);
  const [drillLoading, setDrillLoading] = useState(false);

  useEffect(() => {
    apiRequest('/masters/storages', { params: { page_size: 100, active_only: true } })
      .then((res) =>
        setStorages((res.items || []).map((s) => ({ value: s.id, label: `${s.storage_code} — ${s.name}` })))
      )
      .catch(() => {});
  }, []);

  const loadReport = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiRequest(`/reports/${activeReport}`, { params: filters });
      setReport(res);
    } catch (err) {
      setReport(null);
      toast.error(err.message || 'Failed to load fuel report.');
    } finally {
      setLoading(false);
    }
  }, [activeReport, filters, toast]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const openDrilldown = async (targetDate, storageId, storageCode, trxType = 'ALL') => {
    setDrillLoading(true);
    setDrilldown({ date: targetDate, storageCode, trxType, items: [] });
    try {
      const res = await apiRequest('/reports/balance/detail', {
        params: { target_date: targetDate, storage_id: storageId, trx_type: trxType },
      });
      setDrilldown({ date: targetDate, storageCode, trxType, items: res.items || [] });
    } catch (err) {
      toast.error(err.message || 'Failed to load cell drill-down.');
      setDrilldown(null);
    } finally {
      setDrillLoading(false);
    }
  };

  const rows = report?.rows || [];
  const stationsMeta = report?.stations_meta || [];

  return (
    <div className="flex flex-col gap-5">
      {/* Shared Filter Bar */}
      <Surface
        elevation="sm"
        className="p-4 sm:p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 items-end relative z-20"
      >
        <FormField label="From Date">
          <DateInput
            value={filters.start_date}
            onChange={(e) => setFilters((p) => ({ ...p, start_date: e.target.value }))}
          />
        </FormField>
        <FormField label="To Date">
          <DateInput
            value={filters.end_date}
            onChange={(e) => setFilters((p) => ({ ...p, end_date: e.target.value }))}
          />
        </FormField>
        <FormField label="Operational Shift">
          <SearchableSelect
            options={SHIFT_OPTIONS}
            value={filters.shift}
            onChange={(val) => setFilters((p) => ({ ...p, shift: val }))}
            placeholder="All Shifts"
          />
        </FormField>
        <FormField label="Storage Tank">
          <SearchableSelect
            options={storages}
            value={filters.storage_id}
            onChange={(val) => setFilters((p) => ({ ...p, storage_id: val }))}
            placeholder="All Storages"
          />
        </FormField>
        <div className="flex items-center gap-2">
          <Button
            variant="primary"
            fullWidth
            onClick={() =>
              downloadCsv(`/reports/${activeReport}/export/csv`, {
                params: filters,
                filename: `fimcs_${activeReport}_${filters.start_date}_${filters.end_date}.csv`,
              }).catch((err) => toast.error(err.message))
            }
          >
            <Icon as={Download} size="sm" /> Export CSV
          </Button>
          <Button variant="white" size="icon" onClick={loadReport} aria-label="Reload Report">
            <Icon as={RefreshCw} size="sm" />
          </Button>
        </div>
      </Surface>

      {/* FIMCS Horizontal Report Tabs */}
      <div className="flex flex-wrap gap-2">
        {REPORT_TABS.map((t) => {
          const isActive = activeReport === t.id;
          return (
            <button
              key={t.id}
              type="button"
              onClick={() => setActiveReport(t.id)}
              className={`inline-flex items-center gap-2 px-3.5 py-2 text-[12px] font-bold cursor-pointer ${
                isActive
                  ? 'bg-brand text-surface shadow-xs'
                  : 'bg-surface text-ink-secondary shadow-xs hover:bg-sky-tint hover:text-brand'
              }`}
            >
              <Icon as={t.icon} size={14} />
              <span>{t.label}</span>
            </button>
          );
        })}
      </div>

      {/* Report Content Surface */}
      <Surface elevation="sm" className="p-5 flex flex-col gap-4 overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <Heading as="h2" size="lg">{report?.title || 'FIMCS Fuel Report'}</Heading>
            <Text size="sm" tone="muted">
              Period {filters.start_date} to {filters.end_date} &bull; {rows.length} row(s)
              {activeReport === 'multi_station_fuel_balance' && ' • Click any Receive/Issue/Transfer cell to inspect underlying transactions'}
            </Text>
          </div>
          {report?.summary && (
            <div className="flex flex-wrap gap-2">
              {Object.entries(report.summary).map(([k, v]) => (
                <Badge key={k} variant="sky">
                  {k.replace(/_/g, ' ')}: {typeof v === 'number' ? formatQty(v) : v}
                </Badge>
              ))}
            </div>
          )}
        </div>

        {loading ? (
          <div className="flex flex-col gap-3">
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
            <Skeleton className="h-10 w-full" />
          </div>
        ) : rows.length === 0 ? (
          <div className="p-8 text-center bg-canvas text-ink-muted text-[14px]">
            No data available for the selected date range and filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            {/* 1. MULTI-STATION FUEL BALANCE MATRIX */}
            {activeReport === 'multi_station_fuel_balance' && (
              <table className="w-full text-left border-collapse text-[12px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted uppercase text-[11px]">
                    <th className="p-2.5 sticky left-0 bg-canvas">Date</th>
                    {stationsMeta.map((st) => (
                      <th key={st.id} colSpan={4} className="p-2.5 text-center border-l-2 border-surface">
                        <div className="font-extrabold text-brand">{st.storage_code}</div>
                        <div className="text-[10px] font-normal">Rec / Iss / TFO / Close (L)</div>
                      </th>
                    ))}
                    <th className="p-2.5 text-right border-l-2 border-surface text-brand">Site Closing SOH</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas">
                  {rows.map((r) => (
                    <tr key={r.date} className="hover:bg-sky-tint/40">
                      <td className="p-2.5 font-mono font-bold sticky left-0 bg-surface">{r.date}</td>
                      {stationsMeta.map((st) => {
                        const cell = r.stations?.[st.storage_code] || {};
                        return (
                          <td key={st.id} colSpan={4} className="p-2 border-l-2 border-canvas">
                            <div className="grid grid-cols-4 gap-1 font-mono tabular-nums text-right">
                              <button
                                type="button"
                                onClick={() => openDrilldown(r.date, st.id, st.storage_code, 'RECEIVE')}
                                className="text-brand hover:underline cursor-pointer"
                                title="View Receive (GRV/TFI)"
                              >
                                {cell.receive ? `+${formatQty(cell.receive)}` : '0'}
                              </button>
                              <button
                                type="button"
                                onClick={() => openDrilldown(r.date, st.id, st.storage_code, 'ISSUE')}
                                className="text-sky-hover hover:underline cursor-pointer"
                                title="View Issue (OFI)"
                              >
                                {cell.issue ? `-${formatQty(cell.issue)}` : '0'}
                              </button>
                              <button
                                type="button"
                                onClick={() => openDrilldown(r.date, st.id, st.storage_code, 'TRANSFER')}
                                className="text-ink-muted hover:underline cursor-pointer"
                                title="View Transfer Out (TFO)"
                              >
                                {cell.transfer ? formatQty(cell.transfer) : '0'}
                              </button>
                              <span className="font-bold text-ink">{formatQty(cell.closing)}</span>
                            </div>
                          </td>
                        );
                      })}
                      <td className="p-2.5 text-right font-mono font-extrabold text-brand tabular-nums border-l-2 border-canvas">
                        {formatQty(r.total_stock, 'L')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {/* 2. CONSUMPTION PER UNIT */}
            {activeReport === 'unit_consumption' && (
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                    <th className="p-3">Unit SAP</th>
                    <th className="p-3">Model / Type</th>
                    <th className="p-3">Category</th>
                    <th className="p-3 text-right">Refuels</th>
                    <th className="p-3 text-right">Total Liters</th>
                    <th className="p-3 text-right">HM Delta</th>
                    <th className="p-3 text-right">Actual L/HM</th>
                    <th className="p-3 text-right">Budget L/HM</th>
                    <th className="p-3">Variance</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas">
                  {rows.map((r) => (
                    <tr key={r.no_unit_sap} className="hover:bg-sky-tint/40">
                      <td className="p-3 font-bold text-ink">{r.no_unit_sap}</td>
                      <td className="p-3">
                        <div>{r.model_name}</div>
                        <div className="text-[11px] text-ink-muted">{r.unit_type}</div>
                      </td>
                      <td className="p-3">
                        <Badge variant={getStatusBadgeVariant(r.fleet_category)}>{r.fleet_category}</Badge>
                      </td>
                      <td className="p-3 text-right font-mono tabular-nums">{r.refuel_count}</td>
                      <td className="p-3 text-right font-mono font-bold tabular-nums text-brand">
                        {formatQty(r.total_liters, 'L')}
                      </td>
                      <td className="p-3 text-right font-mono tabular-nums">{r.hm_delta} h</td>
                      <td className="p-3 text-right font-mono font-bold tabular-nums">
                        {r.fuel_rate_l_per_hm ?? '—'}
                      </td>
                      <td className="p-3 text-right font-mono tabular-nums text-ink-muted">{r.budget_rate}</td>
                      <td className="p-3">
                        {r.variance_pct !== null ? (
                          <Badge variant={r.variance_pct > 20 ? 'danger' : r.variance_pct < -10 ? 'blue' : 'sky'}>
                            {r.variance_pct > 0 ? '+' : ''}{r.variance_pct}%
                          </Badge>
                        ) : (
                          '—'
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {/* 3. STATION DISTRIBUTION */}
            {activeReport === 'station_distribution' && (
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                    <th className="p-3">Storage Station</th>
                    <th className="p-3">Type</th>
                    <th className="p-3 text-right">Receive (L)</th>
                    <th className="p-3 text-right">Dispensed OFI (L)</th>
                    <th className="p-3 text-right">Transfer Out (L)</th>
                    <th className="p-3 text-right">Net Flow (L)</th>
                    <th className="p-3">Dispensing Share</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas">
                  {rows.map((r) => (
                    <tr key={r.storage_code} className="hover:bg-sky-tint/40">
                      <td className="p-3">
                        <div className="font-bold text-ink">{r.storage_code}</div>
                        <div className="text-[11px] text-ink-muted">{r.name}</div>
                      </td>
                      <td className="p-3"><Badge variant="sky">{r.storage_type}</Badge></td>
                      <td className="p-3 text-right font-mono tabular-nums text-brand">+{formatQty(r.receive_liters)}</td>
                      <td className="p-3 text-right font-mono font-bold tabular-nums">{formatQty(r.issue_liters)}</td>
                      <td className="p-3 text-right font-mono tabular-nums text-ink-secondary">{formatQty(r.transfer_out_liters)}</td>
                      <td className="p-3 text-right font-mono tabular-nums">{formatQty(r.net_flow_liters)}</td>
                      <td className="p-3 min-w-[160px]">
                        <div className="flex items-center gap-2">
                          <div className="flex-1 h-2.5 bg-canvas">
                            <div className="h-2.5 bg-sky" style={{ width: `${Math.min(100, r.issue_share_pct)}%` }} />
                          </div>
                          <span className="font-mono font-bold text-[12px] w-12 text-right">{r.issue_share_pct}%</span>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {/* 4. VENDOR INWARD GR */}
            {activeReport === 'vendor_inward_gr' && (
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                    <th className="p-3">TRX Code</th>
                    <th className="p-3">Date / Shift</th>
                    <th className="p-3">PO Number</th>
                    <th className="p-3">Vendor</th>
                    <th className="p-3">Delivery Order</th>
                    <th className="p-3">Target Hub</th>
                    <th className="p-3 text-right">Received Qty (L)</th>
                    <th className="p-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas">
                  {rows.map((r) => (
                    <tr key={r.id} className="hover:bg-sky-tint/40">
                      <td className="p-3 font-mono font-bold text-[12px]">{r.transaction_code}</td>
                      <td className="p-3">{r.trx_date} {r.jam_isi} ({r.shift})</td>
                      <td className="p-3 font-mono font-bold">{r.po_number}</td>
                      <td className="p-3 font-semibold text-ink">{r.vendor_name}</td>
                      <td className="p-3 font-mono">{r.vendor_delivery_order}</td>
                      <td className="p-3"><Badge variant="blue">{r.location_code}</Badge></td>
                      <td className="p-3 text-right font-mono font-extrabold text-brand">{formatQty(r.qty_liters, 'L')}</td>
                      <td className="p-3"><Badge variant={getStatusBadgeVariant(r.screening_status)}>{r.screening_status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {/* 5. ANOMALY AUDIT */}
            {activeReport === 'audit_anomaly' && (
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                    <th className="p-3">Transaction / Date</th>
                    <th className="p-3">Unit / Storage</th>
                    <th className="p-3 text-right">Qty (L)</th>
                    <th className="p-3 text-right">HM / Rate</th>
                    <th className="p-3">Severity</th>
                    <th className="p-3">Detected Anomaly Reasons</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas">
                  {rows.map((r) => (
                    <tr key={r.id} className="hover:bg-danger-soft/30">
                      <td className="p-3">
                        <div className="font-mono font-bold text-[12px]">{r.transaction_code}</div>
                        <div className="text-[11px] text-ink-muted">{r.trx_date} {r.jam_isi} ({r.shift})</div>
                      </td>
                      <td className="p-3">
                        <div className="font-bold">{r.no_unit_sap}</div>
                        <div className="text-[11px] text-ink-muted">{r.location_code}</div>
                      </td>
                      <td className="p-3 text-right font-mono font-bold">{formatQty(r.qty_liters)}</td>
                      <td className="p-3 text-right font-mono text-[12px]">
                        <div>HM: {formatMeter(r.hm_km_unit)}</div>
                        <div>{r.fuel_rate_l_per_hm ? `${r.fuel_rate_l_per_hm} L/HM` : '—'}</div>
                      </td>
                      <td className="p-3">
                        <Badge variant={r.severity === 'CRITICAL' ? 'danger' : 'sky'}>{r.severity}</Badge>
                      </td>
                      <td className="p-3">
                        <ul className="list-disc pl-4 text-[12px] text-danger font-semibold">
                          {(r.reasons || []).map((reason, i) => (
                            <li key={i}>{reason}</li>
                          ))}
                        </ul>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {/* 6. FUELMAN PERFORMANCE */}
            {activeReport === 'fuelman_shift' && (
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                    <th className="p-3">Fuelman / Operator</th>
                    <th className="p-3">Shift</th>
                    <th className="p-3 text-right">Refueling Trips</th>
                    <th className="p-3 text-right">Total Liters Served</th>
                    <th className="p-3 text-right">Photo Compliance</th>
                    <th className="p-3 text-right">AI Match Rate</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas">
                  {rows.map((r, idx) => (
                    <tr key={`${r.fuelman_name}-${r.shift}-${idx}`} className="hover:bg-sky-tint/40">
                      <td className="p-3 font-bold text-ink">{r.fuelman_name}</td>
                      <td className="p-3"><Badge variant={getStatusBadgeVariant(r.shift)}>{r.shift}</Badge></td>
                      <td className="p-3 text-right font-mono font-bold">{r.trips}</td>
                      <td className="p-3 text-right font-mono font-bold text-brand">{formatQty(r.total_liters, 'L')}</td>
                      <td className="p-3 text-right font-mono">{r.photo_compliance_pct}%</td>
                      <td className="p-3 text-right">
                        <Badge variant={r.ai_match_pct < 85 ? 'danger' : 'blue'}>{r.ai_match_pct}%</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {/* 7. DAILY RECONCILIATION & STOCK DEVIATION */}
            {activeReport === 'daily_reconciliation' && (
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                    <th className="p-3">Mining Date</th>
                    <th className="p-3 text-right">Opening (L)</th>
                    <th className="p-3 text-right">+ Inflow GRV</th>
                    <th className="p-3 text-right">- Outflow OFI</th>
                    <th className="p-3 text-right">System Closing</th>
                    <th className="p-3 text-right">Physical Stock Take</th>
                    <th className="p-3 text-right">Deviation (L)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas">
                  {rows.map((r) => (
                    <tr key={r.date} className="hover:bg-sky-tint/40">
                      <td className="p-3 font-mono font-bold">{r.date}</td>
                      <td className="p-3 text-right font-mono">{formatQty(r.opening_stock)}</td>
                      <td className="p-3 text-right font-mono text-brand">+{formatQty(r.inflow_grv)}</td>
                      <td className="p-3 text-right font-mono text-sky-hover">-{formatQty(r.outflow_ofi)}</td>
                      <td className="p-3 text-right font-mono font-bold">{formatQty(r.system_closing)}</td>
                      <td className="p-3 text-right font-mono">
                        {r.physical_stock_take !== null ? formatQty(r.physical_stock_take) : '—'}
                      </td>
                      <td className="p-3 text-right font-mono font-bold">
                        {r.deviation_liters !== null ? (
                          <Badge variant={Math.abs(r.deviation_liters) > 200 ? 'danger' : 'blue'}>
                            {r.deviation_liters > 0 ? '+' : ''}{formatQty(r.deviation_liters, 'L')}
                          </Badge>
                        ) : (
                          '—'
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            {/* 8. UNIT MODEL CONSUMPTION */}
            {activeReport === 'unit_model_consumption' && (
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                    <th className="p-3">Equipment Model</th>
                    <th className="p-3">Type</th>
                    <th className="p-3">Category</th>
                    <th className="p-3 text-right">Active Units</th>
                    <th className="p-3 text-right">Refuels</th>
                    <th className="p-3 text-right">Total Liters</th>
                    <th className="p-3 text-right">HM Delta</th>
                    <th className="p-3 text-right">Avg L/HM</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas">
                  {rows.map((r) => (
                    <tr key={r.model_name} className="hover:bg-sky-tint/40">
                      <td className="p-3 font-bold text-ink">{r.model_name}</td>
                      <td className="p-3 text-ink-secondary">{r.unit_type}</td>
                      <td className="p-3"><Badge variant={getStatusBadgeVariant(r.fleet_category)}>{r.fleet_category}</Badge></td>
                      <td className="p-3 text-right font-mono">{r.unit_count}</td>
                      <td className="p-3 text-right font-mono">{r.refuel_count}</td>
                      <td className="p-3 text-right font-mono font-bold text-brand">{formatQty(r.total_liters, 'L')}</td>
                      <td className="p-3 text-right font-mono">{r.hm_delta} h</td>
                      <td className="p-3 text-right font-mono font-bold">{r.avg_fuel_rate ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </Surface>

      {/* BALANCE DRILL-DOWN MODAL */}
      {drilldown && (
        <div className="fixed inset-0 z-50 bg-ink/50 flex items-center justify-center p-4">
          <Surface elevation="lg" className="w-full max-w-[780px] max-h-[85vh] overflow-y-auto p-6 flex flex-col gap-4">
            <div className="flex items-center justify-between">
              <div>
                <Heading as="h3" size="lg">
                  {drilldown.storageCode} — {drilldown.date} ({drilldown.trxType})
                </Heading>
                <Text size="sm" tone="muted">Underlying fuel transactions contributing to this balance cell</Text>
              </div>
              <Button variant="white" size="icon" onClick={() => setDrilldown(null)}>
                <Icon as={X} size="sm" />
              </Button>
            </div>
            {drillLoading ? (
              <Skeleton className="h-24 w-full" />
            ) : drilldown.items.length === 0 ? (
              <div className="p-6 text-center bg-canvas text-ink-muted">No transactions in this cell.</div>
            ) : (
              <table className="w-full text-left border-collapse text-[12px]">
                <thead>
                  <tr className="bg-canvas text-ink-muted uppercase text-[11px]">
                    <th className="p-2.5">Code / Time</th>
                    <th className="p-2.5">Type</th>
                    <th className="p-2.5">Unit / Vendor</th>
                    <th className="p-2.5 text-right">Qty (L)</th>
                    <th className="p-2.5">Fuelman</th>
                    <th className="p-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-canvas">
                  {drilldown.items.map((item) => (
                    <tr key={item.id}>
                      <td className="p-2.5 font-mono font-bold">{item.transaction_code} ({item.jam_isi})</td>
                      <td className="p-2.5"><Badge variant={getStatusBadgeVariant(item.trx_type)}>{item.trx_type}</Badge></td>
                      <td className="p-2.5">{item.no_unit_sap || item.vendor_name || item.target_location_code}</td>
                      <td className="p-2.5 text-right font-mono font-bold text-brand">{formatQty(item.qty_liters)}</td>
                      <td className="p-2.5">{item.fuelman_name}</td>
                      <td className="p-2.5"><Badge variant={getStatusBadgeVariant(item.screening_status)}>{item.screening_status}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Surface>
        </div>
      )}
    </div>
  );
}
