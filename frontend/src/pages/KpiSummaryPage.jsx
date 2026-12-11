import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Camera,
  Clock,
  Cog,
  Database,
  Fuel,
  Gauge,
  RefreshCw,
  Truck,
  Wrench,
  X,
} from 'lucide-react';
import { apiRequest, getMediaUrl } from '../api/client';
import {
  Badge,
  Button,
  DateInput,
  Heading,
  Icon,
  Skeleton,
  StatCardSkeleton,
  Surface,
  Text,
} from '../components/atoms';
import { FormField, SearchableSelect, StatCard } from '../components/molecules';
import { useToast } from '../context/ToastContext';
import { usePersistedState } from '../hooks/usePersistedState';
import {
  SHIFT_OPTIONS,
  STORAGE_TYPE_LABELS,
  daysAgoISO,
  formatMeter,
  formatQty,
  getStatusBadgeVariant,
  todayISO,
} from '../utils/format';

export function KpiSummaryPage({ onNavigate }) {
  const toast = useToast();
  const [filters, setFilters] = usePersistedState('fuel_kpi_filters', {
    start_date: daysAgoISO(6),
    end_date: todayISO(),
    shift: '',
    storage_id: '',
  });
  const [storages, setStorages] = useState([]);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [photoModal, setPhotoModal] = useState(null);

  useEffect(() => {
    apiRequest('/masters/storages', { params: { page_size: 100, active_only: true } })
      .then((res) => {
        setStorages(
          (res.items || []).map((s) => ({
            value: s.id,
            label: `${s.storage_code} — ${s.name}`,
            description: STORAGE_TYPE_LABELS[s.storage_type] || s.storage_type,
          }))
        );
      })
      .catch(() => {});
  }, []);

  const loadKpi = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiRequest('/kpi/summary', { params: filters });
      setData(res);
    } catch (err) {
      setData(null);
      toast.error(err.message || 'Failed to load FIMCS KPI Summary.');
    } finally {
      setLoading(false);
    }
  }, [filters, toast]);

  useEffect(() => {
    loadKpi();
  }, [loadKpi]);

  const kpis = data?.kpis || {};
  const movement = data?.fuel_movement || {};
  const dailyTrend = data?.daily_trend || [];
  const maxDaily = Math.max(...dailyTrend.map((d) => Math.max(d.receive, d.issue, d.transfer)), 1);
  const storageCards = data?.storages || [];
  const shiftSummary = data?.shift_summary || [];
  const topConsumers = data?.top_consumers || [];
  const maxConsumerL = Math.max(...topConsumers.map((u) => u.total_liters), 1);
  const fuelRates = data?.fuel_rate_monitoring || [];
  const anomalies = data?.suspicious_alerts || [];
  const liveFeed = data?.live_feed || [];

  return (
    <div className="flex flex-col gap-6">
      {/* Filter Bar */}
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

        <FormField label="Storage Tank / Bowser">
          <SearchableSelect
            options={storages}
            value={filters.storage_id}
            onChange={(val) => setFilters((p) => ({ ...p, storage_id: val }))}
            placeholder="All Storages"
          />
        </FormField>

        <div className="flex items-center gap-2">
          <Button
            variant="white"
            fullWidth
            onClick={() =>
              setFilters({ start_date: daysAgoISO(6), end_date: todayISO(), shift: '', storage_id: '' })
            }
          >
            Reset
          </Button>
          <Button variant="primary" size="icon" onClick={loadKpi} aria-label="Refresh KPI Summary">
            <Icon as={RefreshCw} size="sm" />
          </Button>
        </div>
      </Surface>

      {/* 6 Headline FIMCS KPI Cards */}
      {loading && !data ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <StatCardSkeleton key={i} />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
          <StatCard
            label="Total Fuel Dispensed (OFI)"
            value={formatQty(kpis.total_dispensed_liters, 'L')}
            delta={`${kpis.dispensed_transactions || 0} refueling trips`}
            deltaVariant="sky"
            icon={Fuel}
            iconTone="text-sky"
          />
          <StatCard
            label="Total Fuel Received (GRV)"
            value={formatQty(kpis.total_received_liters, 'L')}
            delta={`${kpis.received_transactions || 0} barge / tanker deliveries`}
            deltaVariant="blue"
            icon={ArrowDownRight}
            iconTone="text-brand"
          />
          <StatCard
            label="Current Stock on Hand (SOH)"
            value={formatQty(kpis.current_soh_liters, 'L')}
            delta={`${kpis.soh_fill_pct || 0}% of ${formatQty(kpis.total_capacity_liters, 'L')} cap`}
            deltaVariant={kpis.soh_fill_pct < 25 ? 'danger' : 'blue'}
            icon={Database}
            iconTone="text-brand"
          />
          <StatCard
            label="Active Units Served"
            value={String(kpis.active_units_served || 0)}
            delta={`Avg ${formatQty(kpis.avg_liters_per_unit, 'L')} / unit`}
            deltaVariant="sky"
            icon={Truck}
            iconTone="text-sky"
          />
          <StatCard
            label="Production Fleet Usage"
            value={formatQty(kpis.production_liters, 'L')}
            delta={`${kpis.production_share_pct || 0}% share (HD / EX / DZ)`}
            deltaVariant="blue"
            icon={Cog}
            iconTone="text-brand"
          />
          <StatCard
            label="Non-Production & Support"
            value={formatQty(kpis.non_production_liters, 'L')}
            delta={`${kpis.non_production_share_pct || 0}% share • ${kpis.anomaly_count || 0} anomalies`}
            deltaVariant={kpis.anomaly_count > 0 ? 'danger' : 'muted'}
            icon={Wrench}
            iconTone={kpis.anomaly_count > 0 ? 'text-danger' : 'text-ink-muted'}
          />
        </div>
      )}

      {/* Row 2: Fuel Movement Waterfall + Storage Tank Monitoring */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Fuel Movement & Daily Trend */}
        <Surface elevation="sm" className="xl:col-span-7 p-5 flex flex-col gap-5">
          <div className="flex items-center justify-between gap-2">
            <div>
              <Heading as="h2" size="lg">
                Fuel Movement &amp; Daily Flow
              </Heading>
              <Text size="sm" tone="muted">
                Stock flow waterfall (Opening &rarr; GRV &rarr; OFI &rarr; Closing SOH) &amp; daily volume trend
              </Text>
            </div>
            <Button variant="white" size="sm" onClick={() => onNavigate?.('reports')}>
              Full Balance Report
            </Button>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
            {[
              { label: 'Opening', val: movement.opening_stock, tone: 'bg-canvas text-ink' },
              { label: '+ GRV In', val: movement.vendor_receive_grv, tone: 'bg-sky-soft text-brand' },
              { label: '+ TFI In', val: movement.transfer_in_tfi, tone: 'bg-sky-tint text-brand' },
              { label: '- OFI Issue', val: movement.equipment_issue_ofi, tone: 'bg-canvas text-sky-hover' },
              { label: '- TFO Out', val: movement.transfer_out_tfo, tone: 'bg-canvas text-ink-secondary' },
              { label: 'Closing SOH', val: movement.closing_soh, tone: 'bg-brand text-surface' },
            ].map((b) => (
              <div key={b.label} className={`p-3 flex flex-col gap-1 ${b.tone}`}>
                <span className="text-[11px] font-bold uppercase opacity-80">{b.label}</span>
                <span className="text-[14px] font-extrabold tabular-nums">{formatQty(b.val, 'L')}</span>
              </div>
            ))}
          </div>

          {/* Daily Inflow vs Outflow Bars */}
          <div className="flex flex-col gap-2.5">
            <div className="flex items-center justify-between text-[12px]">
              <span className="font-bold text-ink">Daily Volume Trend (Liters)</span>
              <div className="flex items-center gap-4 text-ink-muted">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 bg-brand inline-block" /> Receive (GRV)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 bg-sky inline-block" /> Dispensed (OFI)
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-2.5 h-2.5 bg-muted-bg inline-block" /> Transfer (TFO)
                </span>
              </div>
            </div>
            <div className="flex flex-col gap-2">
              {dailyTrend.map((d) => (
                <div key={d.date} className="grid grid-cols-12 items-center gap-2 text-[12px]">
                  <span className="col-span-3 sm:col-span-2 font-mono text-ink-secondary">{d.date}</span>
                  <div className="col-span-6 sm:col-span-7 flex flex-col gap-1">
                    <div className="w-full h-2 bg-canvas">
                      <div
                        className="h-2 bg-brand"
                        style={{ width: `${Math.min(100, (d.receive / maxDaily) * 100)}%` }}
                      />
                    </div>
                    <div className="w-full h-2 bg-canvas">
                      <div
                        className="h-2 bg-sky"
                        style={{ width: `${Math.min(100, (d.issue / maxDaily) * 100)}%` }}
                      />
                    </div>
                  </div>
                  <div className="col-span-3 text-right font-mono tabular-nums text-ink-secondary">
                    <div className="text-brand font-bold">+{formatQty(d.receive)}</div>
                    <div className="text-sky-hover">-{formatQty(d.issue)}</div>
                  </div>
                </div>
              ))}
              {!loading && dailyTrend.length === 0 && (
                <Text size="sm" tone="muted">No daily fuel movements recorded in this period.</Text>
              )}
            </div>
          </div>
        </Surface>

        {/* Storage Tank Monitoring */}
        <Surface elevation="sm" className="xl:col-span-5 p-5 flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <div>
              <Heading as="h2" size="lg">
                Storage SOH Monitoring
              </Heading>
              <Text size="sm" tone="muted">
                Live tank levels across Jetty Hub, PIT Skid Tanks &amp; Bowsers
              </Text>
            </div>
            <Icon as={Database} size="md" className="text-brand" />
          </div>

          <div className="flex flex-col gap-3">
            {storageCards.map((st) => (
              <div key={st.storage_id} className="bg-canvas p-3.5 flex flex-col gap-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0">
                    <div className="font-bold text-[14px] text-ink truncate">
                      {st.storage_code} — {st.name}
                    </div>
                    <div className="text-[12px] text-ink-muted">
                      In +{formatQty(st.received_liters, 'L')} &bull; Out -{formatQty(st.issued_liters + st.transfer_out_liters, 'L')}
                    </div>
                  </div>
                  <Badge variant={getStatusBadgeVariant(st.status)}>{st.fill_pct}%</Badge>
                </div>
                <div className="w-full h-2.5 bg-surface">
                  <div
                    className={`h-2.5 ${st.status === 'LOW' ? 'bg-danger' : st.is_main_hub ? 'bg-brand' : 'bg-sky'}`}
                    style={{ width: `${Math.min(100, st.fill_pct)}%` }}
                  />
                </div>
                <div className="flex items-center justify-between text-[12px] font-mono tabular-nums text-ink-secondary">
                  <span>SOH: <strong className="text-ink">{formatQty(st.closing_soh, 'L')}</strong></span>
                  <span>Cap: {formatQty(st.capacity_liters, 'L')}</span>
                </div>
              </div>
            ))}
          </div>
        </Surface>
      </div>

      {/* Row 3: Shift Summary + Top Consumers + Fuel Rate L/HM */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
        {/* Shift Summary & Suspicious Alerts */}
        <div className="xl:col-span-5 flex flex-col gap-5">
          <Surface elevation="sm" className="p-5 flex flex-col gap-4">
            <div className="flex items-center justify-between">
              <Heading as="h2" size="lg">Shift Dispensing Summary</Heading>
              <Icon as={Clock} size="md" className="text-sky" />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {shiftSummary.map((sh) => (
                <div key={sh.shift} className="bg-canvas p-4 flex flex-col gap-1.5">
                  <Badge variant={sh.shift === 'DAY' ? 'sky' : 'blue'}>{sh.shift} SHIFT</Badge>
                  <div className="text-[20px] font-extrabold tabular-nums text-ink mt-1">
                    {formatQty(sh.liters, 'L')}
                  </div>
                  <div className="text-[12px] text-ink-muted">
                    {sh.transactions} trips &bull; {sh.unique_units} units &bull; {sh.share_pct}% share
                  </div>
                </div>
              ))}
            </div>
          </Surface>

          {/* Suspicious / Anomaly Alerts */}
          <Surface elevation="sm" className="p-5 flex flex-col gap-3.5">
            <div className="flex items-center justify-between">
              <div>
                <Heading as="h2" size="lg">Suspicious &amp; AI Alerts</Heading>
                <Text size="sm" tone="muted">Over-capacity, HM regression/jump, over-budget &amp; AI mismatch</Text>
              </div>
              <Badge variant={anomalies.length > 0 ? 'danger' : 'blue'}>{anomalies.length} Flags</Badge>
            </div>

            {anomalies.length === 0 ? (
              <div className="bg-sky-tint p-4 text-[13px] font-semibold text-brand">
                Zero operational or AI meter anomalies detected in this period.
              </div>
            ) : (
              <div className="flex flex-col gap-2.5 max-h-[320px] overflow-y-auto scrollbar-compact">
                {anomalies.map((a) => (
                  <div key={a.id} className="bg-danger-soft/50 p-3 flex flex-col gap-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-[13px] text-ink">
                        {a.no_unit_sap} ({a.location_code}) — {formatQty(a.qty_liters, 'L')}
                      </span>
                      <Badge variant={a.severity === 'CRITICAL' ? 'danger' : 'sky'}>{a.severity}</Badge>
                    </div>
                    <div className="text-[12px] text-ink-muted">
                      {a.trx_date} {a.jam_isi} &bull; {a.transaction_code}
                    </div>
                    <ul className="list-disc pl-4 text-[12px] text-danger font-semibold">
                      {(a.reasons || []).map((r, idx) => (
                        <li key={idx}>{r}</li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            )}
          </Surface>
        </div>

        {/* Top Consumers & Fuel Rate Monitoring */}
        <Surface elevation="sm" className="xl:col-span-7 p-5 flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <div>
              <Heading as="h2" size="lg">Top Fuel Consumers &amp; Fuel Rate (L/HM)</Heading>
              <Text size="sm" tone="muted">Actual consumption rate compared against equipment budget target</Text>
            </div>
            <Icon as={Gauge} size="md" className="text-brand" />
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[13px]">
              <thead>
                <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                  <th className="p-3">Unit SAP / Model</th>
                  <th className="p-3">Category</th>
                  <th className="p-3 text-right">Volume (L)</th>
                  <th className="p-3 text-right">HM Delta</th>
                  <th className="p-3 text-right">Actual L/HM</th>
                  <th className="p-3 text-right">Budget</th>
                  <th className="p-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-canvas">
                {topConsumers.map((u) => (
                  <tr key={u.no_unit_sap} className="hover:bg-sky-tint/40">
                    <td className="p-3">
                      <div className="font-bold text-ink">{u.no_unit_sap}</div>
                      <div className="text-[11px] text-ink-muted">{u.model_name}</div>
                      <div className="w-28 h-1.5 bg-canvas mt-1">
                        <div
                          className="h-1.5 bg-sky"
                          style={{ width: `${Math.min(100, (u.total_liters / maxConsumerL) * 100)}%` }}
                        />
                      </div>
                    </td>
                    <td className="p-3">
                      <Badge variant={getStatusBadgeVariant(u.fleet_category)}>
                        {u.fleet_category === 'PRODUCTION' ? 'PROD' : 'SUPPORT'}
                      </Badge>
                    </td>
                    <td className="p-3 text-right font-mono font-bold tabular-nums">
                      {formatQty(u.total_liters)}
                    </td>
                    <td className="p-3 text-right font-mono tabular-nums text-ink-secondary">
                      {u.hm_delta_total > 0 ? `${u.hm_delta_total} h` : '—'}
                    </td>
                    <td className="p-3 text-right font-mono font-bold tabular-nums">
                      {u.actual_fuel_rate !== null ? u.actual_fuel_rate : '—'}
                    </td>
                    <td className="p-3 text-right font-mono tabular-nums text-ink-muted">
                      {u.budget_rate || '—'}
                    </td>
                    <td className="p-3">
                      <Badge variant={getStatusBadgeVariant(u.rate_status)}>
                        {u.rate_status}
                        {u.variance_pct !== null ? ` (${u.variance_pct > 0 ? '+' : ''}${u.variance_pct}%)` : ''}
                      </Badge>
                    </td>
                  </tr>
                ))}
                {!loading && topConsumers.length === 0 && (
                  <tr>
                    <td colSpan={7} className="p-5 text-center text-ink-muted">
                      No equipment fuel dispensing records in this period.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Surface>
      </div>

      {/* Row 4: Live Refueling Feed */}
      <Surface elevation="sm" className="p-5 flex flex-col gap-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Icon as={Activity} size="md" className="text-sky" />
            <div>
              <Heading as="h2" size="lg">Live Fuel Transaction Feed</Heading>
              <Text size="sm" tone="muted">Latest 15 transactions across all mine stations and fuel trucks</Text>
            </div>
          </div>
          <Button variant="primary" size="sm" onClick={() => onNavigate?.('transactions')}>
            Manage Transactions <Icon as={ArrowUpRight} size="sm" />
          </Button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                <th className="p-3">Code / Date</th>
                <th className="p-3">Type</th>
                <th className="p-3">Storage</th>
                <th className="p-3">Unit / Target</th>
                <th className="p-3 text-right">Qty (L)</th>
                <th className="p-3 text-right">HM / Flow End</th>
                <th className="p-3">Fuelman</th>
                <th className="p-3">Screening</th>
                <th className="p-3">Evidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-canvas">
              {liveFeed.map((row) => (
                <tr key={row.id} className="hover:bg-sky-tint/40">
                  <td className="p-3">
                    <div className="font-bold text-ink font-mono text-[12px]">{row.transaction_code}</div>
                    <div className="text-[11px] text-ink-muted">
                      {row.trx_date} {row.jam_isi} &bull; {row.shift}
                    </div>
                  </td>
                  <td className="p-3">
                    <Badge variant={getStatusBadgeVariant(row.trx_type)}>{row.trx_type}</Badge>
                  </td>
                  <td className="p-3 font-semibold">{row.location_code}</td>
                  <td className="p-3">
                    <div className="font-bold text-ink">{row.no_unit_sap || '—'}</div>
                    <div className="text-[11px] text-ink-muted">{row.tech_id}</div>
                  </td>
                  <td className="p-3 text-right font-mono font-bold tabular-nums">{formatQty(row.qty_liters)}</td>
                  <td className="p-3 text-right font-mono text-[12px] tabular-nums text-ink-secondary">
                    <div>HM: {formatMeter(row.hm_km_unit)}</div>
                    <div>FM: {formatMeter(row.flow_meter_end)}</div>
                  </td>
                  <td className="p-3 text-ink-secondary">{row.fuelman_name}</td>
                  <td className="p-3">
                    <Badge variant={getStatusBadgeVariant(row.screening_status)}>{row.screening_status}</Badge>
                  </td>
                  <td className="p-3">
                    {row.flow_meter_foto || row.hm_foto ? (
                      <button
                        type="button"
                        onClick={() => setPhotoModal(row)}
                        className="inline-flex items-center gap-1 bg-sky-tint text-brand px-2.5 py-1 text-[12px] font-bold hover:bg-sky-soft cursor-pointer"
                      >
                        <Camera className="w-3.5 h-3.5" /> Photos
                      </button>
                    ) : (
                      <span className="text-[12px] text-ink-muted">—</span>
                    )}
                  </td>
                </tr>
              ))}
              {loading && !liveFeed.length && (
                <tr>
                  <td colSpan={9} className="p-4">
                    <Skeleton className="h-8 w-full" />
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Surface>

      {/* Photo Preview Modal */}
      {photoModal && (
        <div className="fixed inset-0 z-50 bg-ink/50 flex items-center justify-center p-4">
          <Surface elevation="lg" className="w-full max-w-[760px] p-6 flex flex-col gap-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <div>
                <Heading as="h3" size="lg">{photoModal.transaction_code} — Evidence Photos</Heading>
                <Text size="sm" tone="muted">
                  {photoModal.no_unit_sap} &bull; {photoModal.location_code} &bull; {formatQty(photoModal.qty_liters, 'L')}
                </Text>
              </div>
              <Button variant="white" size="icon" onClick={() => setPhotoModal(null)}>
                <Icon as={X} size="sm" />
              </Button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              {photoModal.flow_meter_foto && (
                <div className="bg-canvas p-3 flex flex-col gap-2">
                  <span className="text-[12px] font-bold text-brand">Flowmeter Photo</span>
                  <img
                    src={getMediaUrl(photoModal.flow_meter_foto)}
                    alt="Flowmeter"
                    className="w-full h-56 object-contain bg-surface"
                  />
                </div>
              )}
              {photoModal.hm_foto && (
                <div className="bg-canvas p-3 flex flex-col gap-2">
                  <span className="text-[12px] font-bold text-brand">Hour Meter (HM) Photo</span>
                  <img
                    src={getMediaUrl(photoModal.hm_foto)}
                    alt="Hour Meter"
                    className="w-full h-56 object-contain bg-surface"
                  />
                </div>
              )}
            </div>
          </Surface>
        </div>
      )}
    </div>
  );
}
