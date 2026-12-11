import { useCallback, useEffect, useState } from 'react';
import { Database, Layers, Plus, Truck } from 'lucide-react';
import { apiRequest } from '../api/client';
import {
  Badge,
  Button,
  DateInput,
  Heading,
  Icon,
  NumberInput,
  Surface,
  Text,
  TextInput,
} from '../components/atoms';
import { FormField, SearchableSelect } from '../components/molecules';
import { useToast } from '../context/ToastContext';
import { STORAGE_TYPE_LABELS, formatMeter, formatQty, getStatusBadgeVariant, todayISO } from '../utils/format';

export function MastersPage() {
  const toast = useToast();
  const [subTab, setSubTab] = useState('storages');
  const [storages, setStorages] = useState([]);
  const [units, setUnits] = useState([]);
  const [stocks, setStocks] = useState([]);
  const [showForm, setShowForm] = useState(false);

  const [newStorage, setNewStorage] = useState({
    storage_code: '',
    name: '',
    storage_type: 'PIT_TANK',
    capacity_liters: '50000',
    gas_station: 'GW01',
    current_flowmeter_reading: '0',
  });
  const [newUnit, setNewUnit] = useState({
    code_sap: '',
    code_unit: '',
    tech_id: '',
    unit_type: 'DUMP TRUCK',
    brand: 'KOMATSU',
    model_name: '',
    fleet_category: 'PRODUCTION',
    tank_capacity_liters: '1000',
    budget_fuel_rate_l_per_hm: '65',
    last_hm: '0',
  });
  const [newStock, setNewStock] = useState({
    storage_id: '',
    stock_date: todayISO(),
    stock_time: '06:00',
    shift: 'DAY',
    opening_qty_liters: '',
    physical_stock_liters: '',
    notes: '',
  });

  const loadAll = useCallback(async () => {
    try {
      const [s, u, init] = await Promise.all([
        apiRequest('/masters/storages', { params: { page_size: 100 } }),
        apiRequest('/masters/units', { params: { page_size: 200 } }),
        apiRequest('/masters/initial-stocks', { params: { page_size: 100 } }),
      ]);
      setStorages(s.items || []);
      setUnits(u.items || []);
      setStocks(init.items || []);
    } catch (err) {
      toast.error(err.message || 'Failed to load master data.');
    }
  }, [toast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateStorage = async (e) => {
    e.preventDefault();
    try {
      await apiRequest('/masters/storages', {
        method: 'POST',
        body: {
          ...newStorage,
          capacity_liters: Number(newStorage.capacity_liters),
          current_flowmeter_reading: Number(newStorage.current_flowmeter_reading || 0),
        },
      });
      toast.success(`Storage ${newStorage.storage_code.toUpperCase()} added.`);
      setShowForm(false);
      setNewStorage({ storage_code: '', name: '', storage_type: 'PIT_TANK', capacity_liters: '50000', gas_station: 'GW01', current_flowmeter_reading: '0' });
      loadAll();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handleCreateUnit = async (e) => {
    e.preventDefault();
    try {
      await apiRequest('/masters/units', {
        method: 'POST',
        body: {
          ...newUnit,
          tank_capacity_liters: Number(newUnit.tank_capacity_liters),
          budget_fuel_rate_l_per_hm: Number(newUnit.budget_fuel_rate_l_per_hm),
          last_hm: Number(newUnit.last_hm || 0),
        },
      });
      toast.success(`Fleet unit ${newUnit.code_sap.toUpperCase()} added.`);
      setShowForm(false);
      setNewUnit({ code_sap: '', code_unit: '', tech_id: '', unit_type: 'DUMP TRUCK', brand: 'KOMATSU', model_name: '', fleet_category: 'PRODUCTION', tank_capacity_liters: '1000', budget_fuel_rate_l_per_hm: '65', last_hm: '0' });
      loadAll();
    } catch (err) {
      toast.error(err.message);
    }
  };

  const handleCreateStock = async (e) => {
    e.preventDefault();
    try {
      await apiRequest('/masters/initial-stocks', {
        method: 'POST',
        body: {
          ...newStock,
          opening_qty_liters: Number(newStock.opening_qty_liters),
          physical_stock_liters: newStock.physical_stock_liters !== '' ? Number(newStock.physical_stock_liters) : null,
        },
      });
      toast.success('Initial stock / physical stock take recorded.');
      setShowForm(false);
      loadAll();
    } catch (err) {
      toast.error(err.message);
    }
  };

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {[
            { id: 'storages', label: `Storage Tanks (${storages.length})`, icon: Database },
            { id: 'units', label: `Fleet Units (${units.length})`, icon: Truck },
            { id: 'stocks', label: `Initial Stock & Sounding (${stocks.length})`, icon: Layers },
          ].map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => {
                setSubTab(t.id);
                setShowForm(false);
              }}
              className={`inline-flex items-center gap-2 px-4 py-2 text-[13px] font-bold cursor-pointer ${
                subTab === t.id ? 'bg-brand text-surface shadow-xs' : 'bg-surface text-ink shadow-xs hover:bg-sky-tint'
              }`}
            >
              <Icon as={t.icon} size="sm" />
              {t.label}
            </button>
          ))}
        </div>
        <Button variant="primary" onClick={() => setShowForm((v) => !v)}>
          <Icon as={Plus} size="sm" /> {showForm ? 'Close Form' : 'Add Record'}
        </Button>
      </div>

      {showForm && subTab === 'storages' && (
        <Surface elevation="md" className="p-5">
          <Heading as="h3" size="lg" className="mb-4">Add Fuel Storage Tank / Bowser</Heading>
          <form onSubmit={handleCreateStorage} className="grid grid-cols-1 sm:grid-cols-3 gap-4 items-end">
            <FormField label="Storage Code" required>
              <TextInput value={newStorage.storage_code} onChange={(e) => setNewStorage((p) => ({ ...p, storage_code: e.target.value }))} placeholder="PIT60" required />
            </FormField>
            <FormField label="Storage Name" required>
              <TextInput value={newStorage.name} onChange={(e) => setNewStorage((p) => ({ ...p, name: e.target.value }))} placeholder="Pit 60 Skid Tank" required />
            </FormField>
            <FormField label="Type">
              <SearchableSelect
                options={Object.entries(STORAGE_TYPE_LABELS).map(([value, label]) => ({ value, label }))}
                value={newStorage.storage_type}
                onChange={(val) => setNewStorage((p) => ({ ...p, storage_type: val }))}
              />
            </FormField>
            <FormField label="Capacity (Liters)" required>
              <NumberInput value={newStorage.capacity_liters} onChange={(e) => setNewStorage((p) => ({ ...p, capacity_liters: e.target.value }))} required />
            </FormField>
            <FormField label="Initial Flowmeter Reading">
              <NumberInput value={newStorage.current_flowmeter_reading} onChange={(e) => setNewStorage((p) => ({ ...p, current_flowmeter_reading: e.target.value }))} />
            </FormField>
            <Button type="submit" variant="primary">Save Storage</Button>
          </form>
        </Surface>
      )}

      {showForm && subTab === 'units' && (
        <Surface elevation="md" className="p-5">
          <Heading as="h3" size="lg" className="mb-4">Add Heavy Equipment / Support Unit</Heading>
          <form onSubmit={handleCreateUnit} className="grid grid-cols-1 sm:grid-cols-4 gap-4 items-end">
            <FormField label="SAP Unit Code" required>
              <TextInput value={newUnit.code_sap} onChange={(e) => setNewUnit((p) => ({ ...p, code_sap: e.target.value }))} placeholder="HD785-05" required />
            </FormField>
            <FormField label="Unit Code" required>
              <TextInput value={newUnit.code_unit} onChange={(e) => setNewUnit((p) => ({ ...p, code_unit: e.target.value }))} placeholder="HD-05" required />
            </FormField>
            <FormField label="Model Name" required>
              <TextInput value={newUnit.model_name} onChange={(e) => setNewUnit((p) => ({ ...p, model_name: e.target.value }))} placeholder="Komatsu HD785-7" required />
            </FormField>
            <FormField label="Fleet Category">
              <SearchableSelect
                options={[{ value: 'PRODUCTION', label: 'PRODUCTION' }, { value: 'NON_PRODUCTION', label: 'NON_PRODUCTION' }]}
                value={newUnit.fleet_category}
                onChange={(val) => setNewUnit((p) => ({ ...p, fleet_category: val }))}
              />
            </FormField>
            <FormField label="Tank Capacity (L)">
              <NumberInput value={newUnit.tank_capacity_liters} onChange={(e) => setNewUnit((p) => ({ ...p, tank_capacity_liters: e.target.value }))} />
            </FormField>
            <FormField label="Budget Rate (L/HM)">
              <NumberInput value={newUnit.budget_fuel_rate_l_per_hm} onChange={(e) => setNewUnit((p) => ({ ...p, budget_fuel_rate_l_per_hm: e.target.value }))} />
            </FormField>
            <FormField label="Current HM">
              <NumberInput value={newUnit.last_hm} onChange={(e) => setNewUnit((p) => ({ ...p, last_hm: e.target.value }))} />
            </FormField>
            <Button type="submit" variant="primary">Save Fleet Unit</Button>
          </form>
        </Surface>
      )}

      {showForm && subTab === 'stocks' && (
        <Surface elevation="md" className="p-5">
          <Heading as="h3" size="lg" className="mb-4">Record Initial Stock / Physical Stock Take Sounding</Heading>
          <form onSubmit={handleCreateStock} className="grid grid-cols-1 sm:grid-cols-3 gap-4 items-end">
            <FormField label="Storage Tank" required>
              <SearchableSelect
                options={storages.map((s) => ({ value: s.id, label: `${s.storage_code} — ${s.name}` }))}
                value={newStock.storage_id}
                onChange={(val) => setNewStock((p) => ({ ...p, storage_id: val }))}
                placeholder="Select Storage"
              />
            </FormField>
            <FormField label="Stock Date" required>
              <DateInput value={newStock.stock_date} onChange={(e) => setNewStock((p) => ({ ...p, stock_date: e.target.value }))} required />
            </FormField>
            <FormField label="Opening Stock (L)" required>
              <NumberInput value={newStock.opening_qty_liters} onChange={(e) => setNewStock((p) => ({ ...p, opening_qty_liters: e.target.value }))} required />
            </FormField>
            <FormField label="Physical Sounding Stock (L)">
              <NumberInput value={newStock.physical_stock_liters} onChange={(e) => setNewStock((p) => ({ ...p, physical_stock_liters: e.target.value }))} />
            </FormField>
            <FormField label="Notes">
              <TextInput value={newStock.notes} onChange={(e) => setNewStock((p) => ({ ...p, notes: e.target.value }))} placeholder="Dipping / sounding measurement" />
            </FormField>
            <Button type="submit" variant="primary">Save Stock Cutoff</Button>
          </form>
        </Surface>
      )}

      <Surface elevation="sm" className="overflow-x-auto">
        {subTab === 'storages' && (
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                <th className="p-3">Code</th>
                <th className="p-3">Storage Name</th>
                <th className="p-3">Type</th>
                <th className="p-3 text-right">Capacity (L)</th>
                <th className="p-3 text-right">Live Flowmeter</th>
                <th className="p-3">Station</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-canvas">
              {storages.map((s) => (
                <tr key={s.id} className="hover:bg-sky-tint/40">
                  <td className="p-3 font-bold text-ink">{s.storage_code}</td>
                  <td className="p-3">
                    <div className="font-semibold">{s.name}</div>
                    <div className="text-[11px] text-ink-muted">{s.display_code}</div>
                  </td>
                  <td className="p-3"><Badge variant={getStatusBadgeVariant(s.storage_type)}>{STORAGE_TYPE_LABELS[s.storage_type] || s.storage_type}</Badge></td>
                  <td className="p-3 text-right font-mono font-bold">{formatQty(s.capacity_liters, 'L')}</td>
                  <td className="p-3 text-right font-mono text-brand font-bold">{formatMeter(s.current_flowmeter_reading)}</td>
                  <td className="p-3 font-mono">{s.gas_station}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {subTab === 'units' && (
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                <th className="p-3">SAP Code</th>
                <th className="p-3">Model / Brand</th>
                <th className="p-3">Category</th>
                <th className="p-3 text-right">Tank Cap (L)</th>
                <th className="p-3 text-right">Budget L/HM</th>
                <th className="p-3 text-right">Last HM</th>
                <th className="p-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-canvas">
              {units.map((u) => (
                <tr key={u.id} className="hover:bg-sky-tint/40">
                  <td className="p-3 font-bold text-ink">{u.code_sap}</td>
                  <td className="p-3">
                    <div className="font-semibold">{u.model_name}</div>
                    <div className="text-[11px] text-ink-muted">{u.unit_type} &bull; {u.brand}</div>
                  </td>
                  <td className="p-3"><Badge variant={getStatusBadgeVariant(u.fleet_category)}>{u.fleet_category}</Badge></td>
                  <td className="p-3 text-right font-mono">{formatQty(u.tank_capacity_liters, 'L')}</td>
                  <td className="p-3 text-right font-mono font-bold text-brand">{u.budget_fuel_rate_l_per_hm}</td>
                  <td className="p-3 text-right font-mono">{formatMeter(u.last_hm)} h</td>
                  <td className="p-3"><Badge variant={getStatusBadgeVariant(u.kondisi)}>{u.kondisi}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}

        {subTab === 'stocks' && (
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                <th className="p-3">Date / Shift</th>
                <th className="p-3">Storage</th>
                <th className="p-3 text-right">Opening Stock (L)</th>
                <th className="p-3 text-right">Physical Sounding (L)</th>
                <th className="p-3">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-canvas">
              {stocks.map((st) => (
                <tr key={st.id} className="hover:bg-sky-tint/40">
                  <td className="p-3 font-mono font-bold">{st.stock_date} {st.stock_time} ({st.shift})</td>
                  <td className="p-3 font-semibold">{st.storage_code} — {st.storage_name}</td>
                  <td className="p-3 text-right font-mono font-bold text-brand">{formatQty(st.opening_qty_liters, 'L')}</td>
                  <td className="p-3 text-right font-mono">{st.physical_stock_liters !== null ? formatQty(st.physical_stock_liters, 'L') : '—'}</td>
                  <td className="p-3 text-ink-muted">{st.notes || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Surface>
    </div>
  );
}
