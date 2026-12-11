import { useCallback, useEffect, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  Cpu,
  Download,
  Edit3,
  Plus,
  RefreshCw,
  ScanLine,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { apiRequest, downloadCsv, getMediaUrl } from '../api/client';
import {
  Badge,
  Button,
  DateInput,
  Heading,
  Icon,
  NumberInput,
  Skeleton,
  Surface,
  Text,
  TextInput,
  Textarea,
} from '../components/atoms';
import { FormField, SearchInput, SearchableSelect } from '../components/molecules';
import { useAuth } from '../context/AuthContext';
import { useConfirm } from '../context/ConfirmContext';
import { useToast } from '../context/ToastContext';
import {
  SCREENING_STATUS_OPTIONS,
  SHIFT_OPTIONS,
  TRX_TYPE_OPTIONS,
  daysAgoISO,
  formatMeter,
  formatQty,
  getStatusBadgeVariant,
  nowTimeISO,
  todayISO,
} from '../utils/format';

const EMPTY_FORM = {
  trx_type: 'OFI',
  filling_activity: 'OFI',
  trx_date: todayISO(),
  jam_isi: nowTimeISO(),
  storage_id: '',
  target_storage_id: '',
  unit_id: '',
  no_unit_sap: '',
  tech_id: '',
  po_number: '',
  vendor_name: '',
  vendor_delivery_order: '',
  qty_liters: '',
  flow_meter_start: '',
  flow_meter_end: '',
  last_hm: '',
  hm_km_unit: '',
  flow_meter_foto: '',
  hm_foto: '',
  foto_unit: '',
  foto_surat_jalan: '',
  ai_flow_read: null,
  ai_hm_read: null,
  ai_flow_confidence: null,
  ai_hm_confidence: null,
  remark_flow: '',
  fuelman_name: '',
};

export function TransactionsPage({ initialSearch = '', searchNonce = 0 }) {
  const { user, hasPermission } = useAuth();
  const toast = useToast();
  const confirm = useConfirm();

  const canCreate = hasPermission('fuel:create');
  const canEdit = hasPermission('fuel:edit');
  const canDelete = hasPermission('fuel:delete');
  const canValidate = hasPermission('fuel:validate');
  const canAiRead = hasPermission('fuel:ai_read');

  const [filters, setFilters] = useState({
    search: initialSearch,
    trx_type: '',
    storage_id: '',
    shift: '',
    screening_status: '',
    start_date: daysAgoISO(13),
    end_date: todayISO(),
    page: 1,
    page_size: 15,
  });

  useEffect(() => {
    if (searchNonce > 0) {
      setFilters((p) => ({ ...p, search: initialSearch, page: 1 }));
    }
  }, [initialSearch, searchNonce]);

  const [storages, setStorages] = useState([]);
  const [units, setUnits] = useState([]);
  const [rows, setRows] = useState([]);
  const [meta, setMeta] = useState({ total: 0, total_pages: 1 });
  const [loading, setLoading] = useState(true);
  const [selectedIds, setSelectedIds] = useState([]);

  // Create / Edit Modal
  const [formOpen, setFormOpen] = useState(false);
  const [editingRow, setEditingRow] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [aiBusy, setAiBusy] = useState({ flow: false, hm: false });

  // Validate / Detail Modal
  const [valModal, setValModal] = useState(null);
  const [valForm, setValForm] = useState({
    screening_status: 'Validated',
    final_flow_value: '',
    final_hm_value: '',
    remarks_validator: '',
  });
  const [screeningBusy, setScreeningBusy] = useState(false);

  // Embedded Meter AI Tester Modal
  const [aiTesterOpen, setAiTesterOpen] = useState(false);
  const [aiStatus, setAiStatus] = useState(null);
  const [testerType, setTesterType] = useState('flowmeter');
  const [testerPrevHm, setTesterPrevHm] = useState('');
  const [testerBusy, setTesterBusy] = useState(false);
  const [testerResult, setTesterResult] = useState(null);
  const [testerPreview, setTesterPreview] = useState('');

  useEffect(() => {
    Promise.all([
      apiRequest('/masters/storages', { params: { page_size: 100, active_only: true } }),
      apiRequest('/masters/units', { params: { page_size: 200, active_only: true } }),
    ])
      .then(([stRes, uRes]) => {
        setStorages(stRes.items || []);
        setUnits(uRes.items || []);
      })
      .catch(() => {});
  }, []);

  const loadRows = useCallback(async () => {
    setLoading(true);
    try {
      const res = await apiRequest('/transactions', { params: filters });
      setRows(res.items || []);
      setMeta({ total: res.total || 0, total_pages: res.total_pages || 1 });
    } catch (err) {
      toast.error(err.message || 'Failed to load fuel transactions.');
    } finally {
      setLoading(false);
    }
  }, [filters, toast]);

  useEffect(() => {
    loadRows();
  }, [loadRows]);

  const storageOptions = storages.map((s) => ({
    value: s.id,
    label: `${s.storage_code} — ${s.name}`,
    description: `FM: ${formatMeter(s.current_flowmeter_reading)}`,
  }));

  const unitOptions = units.map((u) => ({
    value: u.id,
    label: `${u.code_sap} (${u.tech_id})`,
    description: `${u.model_name} • Last HM: ${u.last_hm}h`,
  }));

  const openCreateModal = () => {
    const defaultStorage = storages.find((s) => s.id === user?.assigned_storage_id) || storages[0];
    setEditingRow(null);
    setForm({
      ...EMPTY_FORM,
      trx_date: todayISO(),
      jam_isi: nowTimeISO(),
      storage_id: defaultStorage?.id || '',
      flow_meter_start: defaultStorage ? String(defaultStorage.current_flowmeter_reading) : '',
      fuelman_name: user?.full_name || '',
    });
    setFormOpen(true);
  };

  const openEditModal = (row) => {
    setEditingRow(row);
    setForm({
      ...EMPTY_FORM,
      trx_type: row.trx_type,
      filling_activity: row.filling_activity,
      trx_date: row.trx_date,
      jam_isi: row.jam_isi,
      storage_id: row.storage_id || '',
      target_storage_id: row.target_storage_id || '',
      unit_id: row.unit_id || '',
      no_unit_sap: row.no_unit_sap || '',
      tech_id: row.tech_id || '',
      po_number: row.po_number || '',
      vendor_name: row.vendor_name || '',
      vendor_delivery_order: row.vendor_delivery_order || '',
      qty_liters: String(row.qty_liters ?? ''),
      flow_meter_start: row.flow_meter_start !== null ? String(row.flow_meter_start) : '',
      flow_meter_end: row.flow_meter_end !== null ? String(row.flow_meter_end) : '',
      last_hm: row.last_hm !== null ? String(row.last_hm) : '',
      hm_km_unit: row.hm_km_unit !== null ? String(row.hm_km_unit) : '',
      flow_meter_foto: row.flow_meter_foto || '',
      hm_foto: row.hm_foto || '',
      foto_unit: row.foto_unit || '',
      foto_surat_jalan: row.foto_surat_jalan || '',
      ai_flow_read: row.ai_flow_read,
      ai_hm_read: row.ai_hm_read,
      ai_flow_confidence: row.ai_flow_confidence,
      ai_hm_confidence: row.ai_hm_confidence,
      remark_flow: row.remark_flow || '',
      fuelman_name: row.fuelman_name || '',
    });
    setFormOpen(true);
  };

  const handleStorageSelect = (stId) => {
    const st = storages.find((s) => s.id === stId);
    setForm((p) => {
      const startVal = st ? st.current_flowmeter_reading : '';
      const qtyNum = Number(p.qty_liters);
      const endVal = st && qtyNum > 0 ? String(Number(startVal) + qtyNum) : p.flow_meter_end;
      return { ...p, storage_id: stId, flow_meter_start: String(startVal), flow_meter_end: endVal };
    });
  };

  const handleUnitSelect = (uId) => {
    const u = units.find((item) => item.id === uId);
    setForm((p) => ({
      ...p,
      unit_id: uId,
      no_unit_sap: u?.code_sap || '',
      tech_id: u?.tech_id || '',
      last_hm: u ? String(u.last_hm) : '',
    }));
  };

  const handleFlowEndChange = (val) => {
    setForm((p) => {
      const startN = Number(p.flow_meter_start);
      const endN = Number(val);
      const qtyAuto = !Number.isNaN(startN) && !Number.isNaN(endN) && endN > startN ? String(+(endN - startN).toFixed(2)) : p.qty_liters;
      return { ...p, flow_meter_end: val, qty_liters: qtyAuto };
    });
  };

  const handleQtyChange = (val) => {
    setForm((p) => {
      const startN = Number(p.flow_meter_start);
      const qtyN = Number(val);
      const endAuto =
        p.flow_meter_start !== '' && !Number.isNaN(startN) && !Number.isNaN(qtyN) && qtyN > 0
          ? String(+(startN + qtyN).toFixed(2))
          : p.flow_meter_end;
      return { ...p, qty_liters: val, flow_meter_end: endAuto };
    });
  };

  const handleUploadAndRead = async (e, category, fieldName, runAi = false) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const fd = new FormData();
      fd.append('file', file);
      const uploaded = await apiRequest('/transactions/upload-photo', {
        method: 'POST',
        params: { category },
        body: fd,
      });
      setForm((p) => ({ ...p, [fieldName]: uploaded.url }));
      toast.success(`Photo uploaded (${category.toUpperCase()}).`);

      if (runAi && canAiRead) {
        const key = category === 'flow' ? 'flow' : 'hm';
        setAiBusy((p) => ({ ...p, [key]: true }));
        try {
          const aiFd = new FormData();
          aiFd.append('file', file);
          const endpoint = category === 'flow' ? '/meter-ai/read-flowmeter' : '/meter-ai/read-hm';
          const params = category === 'hm' && form.last_hm ? { previous_hm: form.last_hm } : undefined;
          const aiRes = await apiRequest(endpoint, { method: 'POST', params, body: aiFd });
          if (aiRes.success && aiRes.extracted_value !== null && aiRes.extracted_value !== undefined) {
            if (category === 'flow') {
              setForm((p) => ({
                ...p,
                ai_flow_read: aiRes.extracted_value,
                ai_flow_confidence: aiRes.confidence || 0,
                flow_meter_end: p.flow_meter_end || String(aiRes.extracted_value),
              }));
              toast.success(
                `AI Flowmeter Read: ${aiRes.extracted_value} (${Math.round((aiRes.confidence || 0) * 100)}% conf • ${aiRes.latency_ms}ms)`
              );
            } else {
              setForm((p) => ({
                ...p,
                ai_hm_read: aiRes.extracted_value,
                ai_hm_confidence: aiRes.recognition_confidence || 0,
                hm_km_unit: p.hm_km_unit || String(aiRes.extracted_value),
              }));
              toast.success(
                `AI HM Read: ${aiRes.extracted_value} h (${Math.round((aiRes.recognition_confidence || 0) * 100)}% conf • ${aiRes.latency_ms}ms)`
              );
            }
          } else {
            toast.info(aiRes.message || `AI could not read ${category.toUpperCase()} digits clearly — manual entry ready.`);
          }
        } catch (aiErr) {
          toast.error(aiErr.message || 'AI meter read failed.');
        } finally {
          setAiBusy((p) => ({ ...p, [key]: false }));
        }
      }
    } catch (err) {
      toast.error(err.message || 'Failed to upload photo.');
    }
  };

  const handleSubmitForm = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const payload = {
        trx_type: form.trx_type,
        filling_activity: form.filling_activity || form.trx_type,
        trx_date: form.trx_date,
        jam_isi: form.jam_isi,
        storage_id: form.storage_id || null,
        target_storage_id: form.target_storage_id || null,
        unit_id: form.unit_id || null,
        no_unit_sap: form.no_unit_sap || form.po_number || '',
        tech_id: form.tech_id || form.vendor_name || '',
        po_number: form.po_number || null,
        vendor_name: form.vendor_name || null,
        vendor_delivery_order: form.vendor_delivery_order || null,
        qty_liters: Number(form.qty_liters),
        flow_meter_start: form.flow_meter_start !== '' ? Number(form.flow_meter_start) : null,
        flow_meter_end: form.flow_meter_end !== '' ? Number(form.flow_meter_end) : null,
        last_hm: form.last_hm !== '' ? Number(form.last_hm) : null,
        hm_km_unit: form.hm_km_unit !== '' ? Number(form.hm_km_unit) : null,
        flow_meter_foto: form.flow_meter_foto || null,
        hm_foto: form.hm_foto || null,
        foto_unit: form.foto_unit || null,
        foto_surat_jalan: form.foto_surat_jalan || null,
        ai_flow_read: form.ai_flow_read,
        ai_hm_read: form.ai_hm_read,
        ai_flow_confidence: form.ai_flow_confidence,
        ai_hm_confidence: form.ai_hm_confidence,
        remark_flow: form.remark_flow || null,
        fuelman_name: form.fuelman_name || user?.full_name || 'Fuelman',
      };

      if (editingRow) {
        await apiRequest(`/transactions/${editingRow.id}`, { method: 'PATCH', body: payload });
        toast.success(`Transaction ${editingRow.transaction_code} updated.`);
      } else {
        const created = await apiRequest('/transactions', { method: 'POST', body: payload });
        toast.success(`Transaction ${created.transaction_code} created.`);
      }
      setFormOpen(false);
      loadRows();
    } catch (err) {
      toast.error(err.message || 'Failed to save transaction.');
    } finally {
      setSubmitting(false);
    }
  };

  const openValidateModal = (row) => {
    setValModal(row);
    setValForm({
      screening_status: row.screening_status === 'Pending' ? 'Validated' : row.screening_status,
      final_flow_value: row.final_flow_value ?? row.flow_meter_end ?? '',
      final_hm_value: row.final_hm_value ?? row.hm_km_unit ?? '',
      remarks_validator: row.remarks_validator || '',
    });
  };

  const handleRunAiScreen = async (row) => {
    setScreeningBusy(true);
    try {
      const res = await apiRequest(`/transactions/${row.id}/ai-screen`, { method: 'POST' });
      setValModal(res.transaction);
      toast.success(`AI Screening completed (${res.screening_log.latency_ms}ms) — Status: ${res.transaction.screening_status}`);
      loadRows();
    } catch (err) {
      toast.error(err.message || 'AI Screening failed.');
    } finally {
      setScreeningBusy(false);
    }
  };

  const handleSubmitValidation = async (e) => {
    e.preventDefault();
    try {
      await apiRequest(`/transactions/${valModal.id}/validate`, {
        method: 'POST',
        body: {
          screening_status: valForm.screening_status,
          final_flow_value: valForm.final_flow_value !== '' ? Number(valForm.final_flow_value) : null,
          final_hm_value: valForm.final_hm_value !== '' ? Number(valForm.final_hm_value) : null,
          remarks_validator: valForm.remarks_validator || null,
        },
      });
      toast.success(`Transaction ${valModal.transaction_code} marked as ${valForm.screening_status}.`);
      setValModal(null);
      loadRows();
    } catch (err) {
      toast.error(err.message || 'Validation failed.');
    }
  };

  const handleDelete = async (row) => {
    const ok = await confirm({
      title: `Delete ${row.transaction_code}?`,
      message: `Remove ${row.trx_type} (${formatQty(row.qty_liters, 'L')}) permanently?`,
      confirmLabel: 'Delete',
      variant: 'danger',
    });
    if (!ok) return;
    try {
      await apiRequest(`/transactions/${row.id}`, { method: 'DELETE' });
      toast.success(`Deleted ${row.transaction_code}.`);
      setSelectedIds((p) => p.filter((id) => id !== row.id));
      loadRows();
    } catch (err) {
      toast.error(err.message || 'Failed to delete transaction.');
    }
  };

  const handleBulkDelete = async () => {
    const ok = await confirm({
      title: `Delete ${selectedIds.length} Selected Transactions?`,
      message: 'This action permanently deletes the selected fuel records.',
      confirmLabel: `Delete (${selectedIds.length})`,
      variant: 'danger',
    });
    if (!ok) return;
    try {
      await apiRequest('/transactions/bulk-delete', { method: 'POST', body: { ids: selectedIds } });
      toast.success(`Deleted ${selectedIds.length} transactions.`);
      setSelectedIds([]);
      loadRows();
    } catch (err) {
      toast.error(err.message || 'Bulk delete failed.');
    }
  };

  const openAiTester = async () => {
    setAiTesterOpen(true);
    setTesterResult(null);
    setTesterPreview('');
    try {
      const st = await apiRequest('/meter-ai/status');
      setAiStatus(st);
    } catch {
      setAiStatus(null);
    }
  };

  const handleRunTester = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setTesterPreview(URL.createObjectURL(file));
    setTesterBusy(true);
    setTesterResult(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const endpoint = testerType === 'flowmeter' ? '/meter-ai/read-flowmeter' : '/meter-ai/read-hm';
      const params = testerType === 'hm' && testerPrevHm ? { previous_hm: testerPrevHm } : undefined;
      const res = await apiRequest(endpoint, { method: 'POST', params, body: fd });
      setTesterResult(res);
    } catch (err) {
      toast.error(err.message || 'Meter AI inference failed.');
    } finally {
      setTesterBusy(false);
    }
  };

  const allSelected = rows.length > 0 && rows.every((r) => selectedIds.includes(r.id));

  return (
    <div className="flex flex-col gap-5">
      {/* Toolbar & Filters */}
      <Surface elevation="sm" className="p-4 sm:p-5 flex flex-col gap-4 relative z-20">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="w-full sm:w-[320px]">
            <SearchInput
              value={filters.search}
              onChange={(val) => setFilters((p) => ({ ...p, search: val, page: 1 }))}
              placeholder="Search code, Unit SAP, Vendor, Fuelman..."
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {canAiRead && (
              <Button variant="white" onClick={openAiTester}>
                <Icon as={ScanLine} size="sm" className="text-sky" />
                Meter AI Reader (YOLO + CRNN)
              </Button>
            )}
            <Button
              variant="white"
              onClick={() =>
                downloadCsv('/transactions/export/csv', {
                  params: {
                    trx_type: filters.trx_type,
                    storage_id: filters.storage_id,
                    shift: filters.shift,
                    screening_status: filters.screening_status,
                    start_date: filters.start_date,
                    end_date: filters.end_date,
                  },
                  filename: `fuel_transactions_${filters.start_date}_${filters.end_date}.csv`,
                }).catch((err) => toast.error(err.message))
              }
            >
              <Icon as={Download} size="sm" />
              Export CSV
            </Button>
            {canCreate && (
              <Button variant="primary" onClick={openCreateModal}>
                <Icon as={Plus} size="sm" />
                New Transaction
              </Button>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
          <FormField label="From Date">
            <DateInput
              value={filters.start_date}
              onChange={(e) => setFilters((p) => ({ ...p, start_date: e.target.value, page: 1 }))}
            />
          </FormField>
          <FormField label="To Date">
            <DateInput
              value={filters.end_date}
              onChange={(e) => setFilters((p) => ({ ...p, end_date: e.target.value, page: 1 }))}
            />
          </FormField>
          <FormField label="TRX Type">
            <SearchableSelect
              options={[{ value: '', label: 'All Types' }, ...TRX_TYPE_OPTIONS]}
              value={filters.trx_type}
              onChange={(val) => setFilters((p) => ({ ...p, trx_type: val, page: 1 }))}
              placeholder="All Types"
            />
          </FormField>
          <FormField label="Storage">
            <SearchableSelect
              options={storageOptions}
              value={filters.storage_id}
              onChange={(val) => setFilters((p) => ({ ...p, storage_id: val, page: 1 }))}
              placeholder="All Storages"
            />
          </FormField>
          <FormField label="Screening">
            <SearchableSelect
              options={SCREENING_STATUS_OPTIONS}
              value={filters.screening_status}
              onChange={(val) => setFilters((p) => ({ ...p, screening_status: val, page: 1 }))}
              placeholder="All Statuses"
            />
          </FormField>
          <div className="flex items-center gap-2">
            <SearchableSelect
              options={SHIFT_OPTIONS}
              value={filters.shift}
              onChange={(val) => setFilters((p) => ({ ...p, shift: val, page: 1 }))}
              placeholder="Shift"
            />
            <Button variant="white" size="icon" onClick={loadRows} aria-label="Reload">
              <Icon as={RefreshCw} size="sm" />
            </Button>
          </div>
        </div>

        {selectedIds.length > 0 && canDelete && (
          <div className="bg-danger-soft p-3 flex items-center justify-between gap-3">
            <Text size="sm" weight="bold" className="text-danger">
              {selectedIds.length} transaction(s) selected
            </Text>
            <div className="flex items-center gap-2">
              <Button variant="white" size="sm" onClick={() => setSelectedIds([])}>
                Clear
              </Button>
              <Button variant="danger" size="sm" onClick={handleBulkDelete}>
                <Icon as={Trash2} size="sm" /> Delete Selected
              </Button>
            </div>
          </div>
        )}
      </Surface>

      {/* Transactions Table */}
      <Surface elevation="sm" className="overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                {canDelete && (
                  <th className="p-3 w-10">
                    <input
                      type="checkbox"
                      checked={allSelected}
                      onChange={(e) => setSelectedIds(e.target.checked ? rows.map((r) => r.id) : [])}
                    />
                  </th>
                )}
                <th className="p-3">TRX Code &amp; Time</th>
                <th className="p-3">Type</th>
                <th className="p-3">Storage</th>
                <th className="p-3">Unit / Vendor / Target</th>
                <th className="p-3 text-right">Qty (L)</th>
                <th className="p-3 text-right">Flowmeter (Start &rarr; End)</th>
                <th className="p-3 text-right">HM &amp; L/HM</th>
                <th className="p-3">AI Screening</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-canvas">
              {loading && !rows.length ? (
                <tr>
                  <td colSpan={10} className="p-5">
                    <Skeleton className="h-10 w-full" />
                  </td>
                </tr>
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={10} className="p-8 text-center text-ink-muted">
                    No fuel transactions match the active filters.
                  </td>
                </tr>
              ) : (
                rows.map((r) => (
                  <tr key={r.id} className="hover:bg-sky-tint/40">
                    {canDelete && (
                      <td className="p-3">
                        <input
                          type="checkbox"
                          checked={selectedIds.includes(r.id)}
                          onChange={(e) =>
                            setSelectedIds((p) =>
                              e.target.checked ? [...p, r.id] : p.filter((id) => id !== r.id)
                            )
                          }
                        />
                      </td>
                    )}
                    <td className="p-3">
                      <div className="font-mono font-bold text-[12px] text-ink">{r.transaction_code}</div>
                      <div className="text-[11px] text-ink-muted">
                        {r.trx_date} {r.jam_isi} &bull; {r.shift} &bull; {r.fuelman_name}
                      </div>
                    </td>
                    <td className="p-3">
                      <Badge variant={getStatusBadgeVariant(r.trx_type)}>{r.trx_type}</Badge>
                    </td>
                    <td className="p-3">
                      <div className="font-bold text-ink">{r.location_code}</div>
                      <div className="text-[11px] text-ink-muted">{r.gas_station}</div>
                    </td>
                    <td className="p-3">
                      <div className="font-bold text-ink">
                        {r.trx_type === 'GRV'
                          ? r.vendor_name || r.tech_id
                          : r.trx_type === 'OFI'
                            ? r.no_unit_sap
                            : r.target_location_code || r.tech_id}
                      </div>
                      <div className="text-[11px] text-ink-muted">
                        {r.trx_type === 'GRV' ? `PO: ${r.po_number || '-'}` : r.tech_id}
                      </div>
                    </td>
                    <td className="p-3 text-right font-mono font-bold tabular-nums text-brand">
                      {formatQty(r.qty_liters)}
                    </td>
                    <td className="p-3 text-right font-mono text-[12px] tabular-nums">
                      <div>
                        {formatMeter(r.flow_meter_start)} &rarr; <strong>{formatMeter(r.flow_meter_end)}</strong>
                      </div>
                      {r.ai_flow_read !== null && (
                        <div className={r.flow_status === 'MISMATCH' ? 'text-danger font-bold' : 'text-sky-hover'}>
                          AI: {formatMeter(r.ai_flow_read)} ({r.flow_status})
                        </div>
                      )}
                    </td>
                    <td className="p-3 text-right font-mono text-[12px] tabular-nums">
                      {r.trx_type === 'OFI' ? (
                        <>
                          <div>
                            {formatMeter(r.hm_km_unit)} h{' '}
                            {r.hm_delta !== null && (
                              <span className={r.hm_delta < 0 ? 'text-danger font-bold' : 'text-ink-muted'}>
                                ({r.hm_delta >= 0 ? '+' : ''}{r.hm_delta}h)
                              </span>
                            )}
                          </div>
                          {r.fuel_rate_l_per_hm !== null && (
                            <div className="text-ink-muted">{r.fuel_rate_l_per_hm} L/HM</div>
                          )}
                        </>
                      ) : (
                        <span className="text-ink-muted">—</span>
                      )}
                    </td>
                    <td className="p-3">
                      <div className="flex flex-col gap-1 items-start">
                        <Badge variant={getStatusBadgeVariant(r.screening_status)}>{r.screening_status}</Badge>
                        {(r.flow_meter_foto || r.hm_foto) && (
                          <span className="inline-flex items-center gap-1 text-[11px] text-brand font-semibold">
                            <Camera className="w-3 h-3" /> Photo Attached
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="p-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        {canValidate && (
                          <button
                            type="button"
                            onClick={() => openValidateModal(r)}
                            title="Screen & Validate"
                            className="bg-sky-tint text-brand p-1.5 hover:bg-sky-soft cursor-pointer"
                          >
                            <ShieldCheck className="w-4 h-4" />
                          </button>
                        )}
                        {canEdit && (
                          <button
                            type="button"
                            onClick={() => openEditModal(r)}
                            title="Edit"
                            className="bg-canvas text-ink p-1.5 hover:bg-sky-tint cursor-pointer"
                          >
                            <Edit3 className="w-4 h-4" />
                          </button>
                        )}
                        {canDelete && (
                          <button
                            type="button"
                            onClick={() => handleDelete(r)}
                            title="Delete"
                            className="bg-canvas text-danger p-1.5 hover:bg-danger-soft cursor-pointer"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="p-4 bg-canvas flex flex-wrap items-center justify-between gap-3 text-[12px]">
          <span className="text-ink-secondary font-semibold">
            Showing {rows.length} of {meta.total} transactions (Page {filters.page} / {meta.total_pages})
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="white"
              size="sm"
              disabled={filters.page <= 1}
              onClick={() => setFilters((p) => ({ ...p, page: p.page - 1 }))}
            >
              Previous
            </Button>
            <Button
              variant="white"
              size="sm"
              disabled={filters.page >= meta.total_pages}
              onClick={() => setFilters((p) => ({ ...p, page: p.page + 1 }))}
            >
              Next
            </Button>
          </div>
        </div>
      </Surface>

      {/* CREATE / EDIT FUEL TRANSACTION MODAL */}
      {formOpen && (
        <div className="fixed inset-0 z-50 bg-ink/50 flex items-center justify-center p-4">
          <Surface elevation="lg" className="w-full max-w-[820px] max-h-[92vh] overflow-y-auto p-6 flex flex-col gap-5">
            <div className="flex items-center justify-between">
              <div>
                <Heading as="h2" size="lg">
                  {editingRow ? `Edit ${editingRow.transaction_code}` : 'New FIMCS Fuel Transaction'}
                </Heading>
                <Text size="sm" tone="muted">
                  Record OFI, GRV, TFI, or TFO with Flowmeter continuity, HM reading &amp; instant AI Meter OCR
                </Text>
              </div>
              <Button variant="white" size="icon" onClick={() => setFormOpen(false)}>
                <Icon as={X} size="sm" />
              </Button>
            </div>

            <form onSubmit={handleSubmitForm} className="flex flex-col gap-4">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <FormField label="Transaction Type" required>
                  <SearchableSelect
                    options={TRX_TYPE_OPTIONS}
                    value={form.trx_type}
                    onChange={(val) => setForm((p) => ({ ...p, trx_type: val, filling_activity: val }))}
                    disabled={Boolean(editingRow)}
                  />
                </FormField>
                <FormField label="Date" required>
                  <DateInput
                    value={form.trx_date}
                    onChange={(e) => setForm((p) => ({ ...p, trx_date: e.target.value }))}
                    required
                  />
                </FormField>
                <FormField label="Time (HH:MM)" required>
                  <TextInput
                    type="time"
                    value={form.jam_isi}
                    onChange={(e) => setForm((p) => ({ ...p, jam_isi: e.target.value }))}
                    required
                  />
                </FormField>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <FormField label={form.trx_type === 'TFI' ? 'Receiving Storage Tank' : 'Source Storage Tank'} required>
                  <SearchableSelect
                    options={storageOptions}
                    value={form.storage_id}
                    onChange={handleStorageSelect}
                    placeholder="Select Storage Tank"
                  />
                </FormField>

                {form.trx_type === 'OFI' && (
                  <FormField label="Fleet Unit (SAP Code)" required>
                    <SearchableSelect
                      options={unitOptions}
                      value={form.unit_id}
                      onChange={handleUnitSelect}
                      placeholder="Select Heavy Equipment / Support Unit"
                    />
                  </FormField>
                )}

                {(form.trx_type === 'TFI' || form.trx_type === 'TFO') && (
                  <FormField label={form.trx_type === 'TFO' ? 'Target Storage Tank' : 'Origin Storage Tank'}>
                    <SearchableSelect
                      options={storageOptions}
                      value={form.target_storage_id}
                      onChange={(val) => setForm((p) => ({ ...p, target_storage_id: val }))}
                      placeholder="Select Counterpart Storage"
                    />
                  </FormField>
                )}

                {form.trx_type === 'GRV' && (
                  <FormField label="Vendor / Supplier Name" required>
                    <TextInput
                      value={form.vendor_name}
                      onChange={(e) => setForm((p) => ({ ...p, vendor_name: e.target.value }))}
                      placeholder="e.g. PT. AKR Corporindo Tbk"
                      required
                    />
                  </FormField>
                )}
              </div>

              {form.trx_type === 'GRV' && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <FormField label="PO Number" required>
                    <TextInput
                      value={form.po_number}
                      onChange={(e) => setForm((p) => ({ ...p, po_number: e.target.value }))}
                      placeholder="PO-32000116"
                      required
                    />
                  </FormField>
                  <FormField label="Delivery Order (Surat Jalan)">
                    <TextInput
                      value={form.vendor_delivery_order}
                      onChange={(e) => setForm((p) => ({ ...p, vendor_delivery_order: e.target.value }))}
                      placeholder="DO-BARGE-01"
                    />
                  </FormField>
                </div>
              )}

              {/* Flowmeter & Quantity */}
              <div className="bg-canvas p-4 grid grid-cols-1 sm:grid-cols-3 gap-4">
                <FormField label="Flowmeter Start">
                  <NumberInput
                    value={form.flow_meter_start}
                    onChange={(e) => setForm((p) => ({ ...p, flow_meter_start: e.target.value }))}
                    placeholder="e.g. 412500"
                  />
                </FormField>
                <FormField label="Flowmeter End">
                  <NumberInput
                    value={form.flow_meter_end}
                    onChange={(e) => handleFlowEndChange(e.target.value)}
                    placeholder="e.g. 413180"
                  />
                </FormField>
                <FormField label="Fuel Volume (Liters)" required>
                  <NumberInput
                    value={form.qty_liters}
                    onChange={(e) => handleQtyChange(e.target.value)}
                    placeholder="680"
                    required
                  />
                </FormField>
              </div>

              {/* Hour Meter (OFI only) */}
              {form.trx_type === 'OFI' && (
                <div className="bg-sky-tint p-4 grid grid-cols-1 sm:grid-cols-3 gap-4">
                  <FormField label="Previous HM (h)">
                    <NumberInput
                      value={form.last_hm}
                      onChange={(e) => setForm((p) => ({ ...p, last_hm: e.target.value }))}
                    />
                  </FormField>
                  <FormField label="Current HM (h)">
                    <NumberInput
                      value={form.hm_km_unit}
                      onChange={(e) => setForm((p) => ({ ...p, hm_km_unit: e.target.value }))}
                      placeholder="e.g. 18430"
                    />
                  </FormField>
                  <div className="flex flex-col justify-end pb-2 text-[12px]">
                    <span className="text-ink-muted font-bold">Auto Delta &amp; Rate</span>
                    <span className="font-mono font-bold text-brand">
                      {form.hm_km_unit && form.last_hm
                        ? `${(Number(form.hm_km_unit) - Number(form.last_hm)).toFixed(1)} h`
                        : '—'}
                      {form.qty_liters && Number(form.hm_km_unit) > Number(form.last_hm)
                        ? ` • ${(Number(form.qty_liters) / (Number(form.hm_km_unit) - Number(form.last_hm))).toFixed(1)} L/HM`
                        : ''}
                    </span>
                  </div>
                </div>
              )}

              {/* Photo Uploads + Direct YOLOv8/CRNN AI Reading */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="bg-canvas p-3.5 flex flex-col gap-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[12px] font-bold text-ink">Flowmeter Photo + AI Reader</span>
                    {form.ai_flow_read !== null && (
                      <Badge variant="blue">AI: {form.ai_flow_read}</Badge>
                    )}
                  </div>
                  <label className="inline-flex items-center justify-center gap-2 bg-surface shadow-xs px-3 py-2 text-[12px] font-bold text-brand hover:bg-sky-tint cursor-pointer">
                    <Upload className="w-3.5 h-3.5" />
                    {aiBusy.flow ? 'Running Flowmeter CRNN AI...' : 'Upload & Auto-Read Flowmeter'}
                    <input
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => handleUploadAndRead(e, 'flow', 'flow_meter_foto', true)}
                    />
                  </label>
                  {form.flow_meter_foto && (
                    <span className="text-[11px] text-ink-muted truncate">{form.flow_meter_foto}</span>
                  )}
                </div>

                {form.trx_type === 'OFI' ? (
                  <div className="bg-canvas p-3.5 flex flex-col gap-2">
                    <div className="flex items-center justify-between">
                      <span className="text-[12px] font-bold text-ink">Hour Meter (HM) Photo + AI Reader</span>
                      {form.ai_hm_read !== null && <Badge variant="blue">AI: {form.ai_hm_read} h</Badge>}
                    </div>
                    <label className="inline-flex items-center justify-center gap-2 bg-surface shadow-xs px-3 py-2 text-[12px] font-bold text-brand hover:bg-sky-tint cursor-pointer">
                      <Upload className="w-3.5 h-3.5" />
                      {aiBusy.hm ? 'Running HM CRNN AI...' : 'Upload & Auto-Read HM'}
                      <input
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => handleUploadAndRead(e, 'hm', 'hm_foto', true)}
                      />
                    </label>
                    {form.hm_foto && <span className="text-[11px] text-ink-muted truncate">{form.hm_foto}</span>}
                  </div>
                ) : (
                  <div className="bg-canvas p-3.5 flex flex-col gap-2">
                    <span className="text-[12px] font-bold text-ink">Delivery Order / Evidence Photo</span>
                    <label className="inline-flex items-center justify-center gap-2 bg-surface shadow-xs px-3 py-2 text-[12px] font-bold text-brand hover:bg-sky-tint cursor-pointer">
                      <Upload className="w-3.5 h-3.5" /> Upload Supporting Photo
                      <input
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => handleUploadAndRead(e, 'do', 'foto_surat_jalan', false)}
                      />
                    </label>
                    {form.foto_surat_jalan && (
                      <span className="text-[11px] text-ink-muted truncate">{form.foto_surat_jalan}</span>
                    )}
                  </div>
                )}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <FormField label="Fuelman / Operator Name">
                  <TextInput
                    value={form.fuelman_name}
                    onChange={(e) => setForm((p) => ({ ...p, fuelman_name: e.target.value }))}
                  />
                </FormField>
                <FormField label="Operational Remarks">
                  <TextInput
                    value={form.remark_flow}
                    onChange={(e) => setForm((p) => ({ ...p, remark_flow: e.target.value }))}
                    placeholder="Optional field notes"
                  />
                </FormField>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <Button type="button" variant="white" onClick={() => setFormOpen(false)}>
                  Cancel
                </Button>
                <Button type="submit" variant="primary" disabled={submitting}>
                  {submitting ? 'Saving...' : editingRow ? 'Save Changes' : 'Submit Transaction'}
                </Button>
              </div>
            </form>
          </Surface>
        </div>
      )}

      {/* VALIDATION & AI SCREENING MODAL */}
      {valModal && (
        <div className="fixed inset-0 z-50 bg-ink/50 flex items-center justify-center p-4">
          <Surface elevation="lg" className="w-full max-w-[680px] max-h-[90vh] overflow-y-auto p-6 flex flex-col gap-5">
            <div className="flex items-center justify-between">
              <div>
                <Heading as="h2" size="lg">Screening &amp; Validation — {valModal.transaction_code}</Heading>
                <Text size="sm" tone="muted">
                  {valModal.no_unit_sap || valModal.vendor_name} &bull; {valModal.location_code} &bull; {formatQty(valModal.qty_liters, 'L')}
                </Text>
              </div>
              <Button variant="white" size="icon" onClick={() => setValModal(null)}>
                <Icon as={X} size="sm" />
              </Button>
            </div>

            {/* Side-by-side User vs AI comparison */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="bg-canvas p-4 flex flex-col gap-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[12px] font-bold text-ink">Flowmeter Comparison</span>
                  <Badge variant={getStatusBadgeVariant(valModal.flow_status)}>{valModal.flow_status}</Badge>
                </div>
                <div className="text-[13px] font-mono">User Input: <strong>{formatMeter(valModal.flow_meter_end)}</strong></div>
                <div className="text-[13px] font-mono text-brand">AI CRNN Read: <strong>{formatMeter(valModal.ai_flow_read)}</strong></div>
                {valModal.flow_meter_foto && (
                  <img src={getMediaUrl(valModal.flow_meter_foto)} alt="Flowmeter" className="w-full h-36 object-contain bg-surface mt-2" />
                )}
              </div>

              <div className="bg-canvas p-4 flex flex-col gap-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-[12px] font-bold text-ink">Hour Meter (HM) Comparison</span>
                  <Badge variant={getStatusBadgeVariant(valModal.hm_status)}>{valModal.hm_status}</Badge>
                </div>
                <div className="text-[13px] font-mono">User Input: <strong>{formatMeter(valModal.hm_km_unit)} h</strong></div>
                <div className="text-[13px] font-mono text-brand">AI CRNN Read: <strong>{formatMeter(valModal.ai_hm_read)} h</strong></div>
                {valModal.hm_foto && (
                  <img src={getMediaUrl(valModal.hm_foto)} alt="Hour Meter" className="w-full h-36 object-contain bg-surface mt-2" />
                )}
              </div>
            </div>

            {canAiRead && (valModal.flow_meter_foto || valModal.hm_foto) && (
              <Button variant="white" onClick={() => handleRunAiScreen(valModal)} disabled={screeningBusy}>
                <Icon as={ScanLine} size="sm" className="text-sky" />
                {screeningBusy ? 'Running YOLOv8 + CRNN AI Screening...' : 'Re-Run Embedded AI Screening on Photos'}
              </Button>
            )}

            <form onSubmit={handleSubmitValidation} className="flex flex-col gap-4">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <FormField label="Screening Decision" required>
                  <SearchableSelect
                    options={SCREENING_STATUS_OPTIONS.filter((o) => o.value)}
                    value={valForm.screening_status}
                    onChange={(val) => setValForm((p) => ({ ...p, screening_status: val }))}
                  />
                </FormField>
                <FormField label="Final Flowmeter Value">
                  <NumberInput
                    value={valForm.final_flow_value}
                    onChange={(e) => setValForm((p) => ({ ...p, final_flow_value: e.target.value }))}
                  />
                </FormField>
                <FormField label="Final HM Value">
                  <NumberInput
                    value={valForm.final_hm_value}
                    onChange={(e) => setValForm((p) => ({ ...p, final_hm_value: e.target.value }))}
                  />
                </FormField>
              </div>
              <FormField label="Validator Remarks">
                <Textarea
                  value={valForm.remarks_validator}
                  onChange={(e) => setValForm((p) => ({ ...p, remarks_validator: e.target.value }))}
                  placeholder="Enter audit notes or correction reason..."
                  rows={2}
                />
              </FormField>
              <div className="flex justify-end gap-2">
                <Button type="button" variant="white" onClick={() => setValModal(null)}>Cancel</Button>
                <Button type="submit" variant="primary">
                  <Icon as={CheckCircle2} size="sm" /> Save Validation
                </Button>
              </div>
            </form>
          </Surface>
        </div>
      )}

      {/* EMBEDDED METER-AI TESTER MODAL (YOLOv8 + CRNN) */}
      {aiTesterOpen && (
        <div className="fixed inset-0 z-50 bg-ink/50 flex items-center justify-center p-4">
          <Surface elevation="lg" className="w-full max-w-[680px] max-h-[90vh] overflow-y-auto p-6 flex flex-col gap-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Icon as={Cpu} size="md" className="text-brand" />
                <div>
                  <Heading as="h2" size="lg">Meter AI Reader (Flowmeter &amp; Hour Meter)</Heading>
                  <Text size="sm" tone="muted">
                    Embedded YOLOv8 Detector + MobileNetV3-BiLSTM CRNN Sequence Recognizer
                  </Text>
                </div>
              </div>
              <Button variant="white" size="icon" onClick={() => setAiTesterOpen(false)}>
                <Icon as={X} size="sm" />
              </Button>
            </div>

            {aiStatus && (
              <div className="bg-sky-tint p-3.5 text-[12px] flex flex-col gap-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-brand">{aiStatus.engine}</span>
                  <Badge variant={aiStatus.ready ? 'blue' : 'danger'}>
                    {aiStatus.ready ? `READY (${aiStatus.device.toUpperCase()})` : 'UNAVAILABLE'}
                  </Badge>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 mt-1 font-mono text-[11px] text-ink-secondary">
                  {Object.entries(aiStatus.models || {}).slice(0, 3).map(([k, m]) => (
                    <div key={k} className="bg-surface p-2">
                      <div className="font-bold text-ink">{k}</div>
                      <div>{m.present ? `${m.size_mb} MB OK` : 'Missing'}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="flex items-center gap-2">
              <Button
                variant={testerType === 'flowmeter' ? 'primary' : 'white'}
                onClick={() => {
                  setTesterType('flowmeter');
                  setTesterResult(null);
                }}
              >
                Flowmeter Totalizer (8-Digit)
              </Button>
              <Button
                variant={testerType === 'hm' ? 'primary' : 'white'}
                onClick={() => {
                  setTesterType('hm');
                  setTesterResult(null);
                }}
              >
                Hour Meter (HM)
              </Button>
            </div>

            {testerType === 'hm' && (
              <FormField label="Optional Previous HM (for regression check)">
                <NumberInput
                  value={testerPrevHm}
                  onChange={(e) => setTesterPrevHm(e.target.value)}
                  placeholder="e.g. 18000"
                />
              </FormField>
            )}

            <label className="bg-canvas p-5 text-center cursor-pointer hover:bg-sky-tint flex flex-col items-center gap-2">
              <Upload className="w-6 h-6 text-brand" />
              <span className="font-bold text-[13px] text-brand">
                {testerBusy ? 'Running YOLOv8 + CRNN Inference...' : `Select ${testerType === 'flowmeter' ? 'Flowmeter' : 'Hour Meter'} Photo (JPG / PNG / WEBP)`}
              </span>
              <input type="file" accept="image/*" className="hidden" onChange={handleRunTester} disabled={testerBusy} />
            </label>

            {testerPreview && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <img src={testerPreview} alt="Test preview" className="w-full h-52 object-contain bg-canvas" />
                <div className="bg-canvas p-4 flex flex-col gap-2 text-[13px]">
                  <div className="font-bold text-ink">AI Recognition Result</div>
                  {testerBusy ? (
                    <Skeleton className="h-24 w-full" />
                  ) : testerResult ? (
                    <>
                      <div className="text-[26px] font-extrabold font-mono text-brand">
                        {testerResult.extracted_value !== null && testerResult.extracted_value !== undefined
                          ? `${testerResult.extracted_value}${testerType === 'hm' ? ' h' : ''}`
                          : 'Not Detected'}
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge variant={testerResult.success ? 'blue' : 'danger'}>{testerResult.status}</Badge>
                        <Badge variant="sky">{testerResult.latency_ms} ms</Badge>
                      </div>
                      {testerResult.totalizer && (
                        <div className="text-[12px] font-mono text-ink-secondary">
                          Totalizer: {testerResult.totalizer.value} (Det {Math.round(testerResult.totalizer.detection_confidence * 100)}% / Rec {Math.round(testerResult.totalizer.recognition_confidence * 100)}%)
                        </div>
                      )}
                      {testerResult.recognition_confidence > 0 && (
                        <div className="text-[12px] font-mono text-ink-secondary">
                          Det {Math.round((testerResult.detection_confidence || 0) * 100)}% &bull; Rec {Math.round((testerResult.recognition_confidence || 0) * 100)}%
                        </div>
                      )}
                      {testerResult.message && (
                        <div className="text-[12px] text-danger font-semibold">{testerResult.message}</div>
                      )}
                    </>
                  ) : null}
                </div>
              </div>
            )}
          </Surface>
        </div>
      )}
    </div>
  );
}
