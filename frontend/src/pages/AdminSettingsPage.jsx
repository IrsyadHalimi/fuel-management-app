import { useCallback, useEffect, useState } from 'react';
import { ShieldCheck, Users } from 'lucide-react';
import { apiRequest } from '../api/client';
import { Badge, Button, Heading, Icon, Surface, Text } from '../components/atoms';
import { useToast } from '../context/ToastContext';

export function AdminSettingsPage() {
  const toast = useToast();
  const [roles, setRoles] = useState([]);
  const [permissions, setPermissions] = useState([]);
  const [users, setUsers] = useState([]);
  const [selectedRole, setSelectedRole] = useState(null);
  const [saving, setSaving] = useState(false);

  const loadData = useCallback(async () => {
    try {
      const [rRes, pRes, uRes] = await Promise.all([
        apiRequest('/roles', { params: { page_size: 50 } }),
        apiRequest('/permissions'),
        apiRequest('/users', { params: { page_size: 100 } }),
      ]);
      const rList = rRes.items || [];
      setRoles(rList);
      setPermissions(pRes || []);
      setUsers(uRes.items || []);
      if (rList.length > 0 && !selectedRole) setSelectedRole(rList[0]);
    } catch (err) {
      toast.error(err.message || 'Failed to load RBAC settings.');
    }
  }, [selectedRole, toast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const togglePermission = async (permId) => {
    if (!selectedRole) return;
    setSaving(true);
    try {
      const curIds = new Set((selectedRole.permissions || []).map((p) => p.id));
      if (curIds.has(permId)) curIds.delete(permId);
      else curIds.add(permId);
      const updated = await apiRequest(`/roles/${selectedRole.id}/permissions`, {
        method: 'PUT',
        body: { permission_ids: Array.from(curIds) },
      });
      setSelectedRole(updated);
      setRoles((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      toast.success(`Updated permissions for ${updated.name}.`);
    } catch (err) {
      toast.error(err.message || 'Failed to update role permissions.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <Surface elevation="sm" className="lg:col-span-4 p-5 flex flex-col gap-3">
          <div className="flex items-center gap-2">
            <Icon as={ShieldCheck} size="md" className="text-brand" />
            <Heading as="h2" size="lg">Dynamic Roles ({roles.length})</Heading>
          </div>
          <div className="flex flex-col gap-2">
            {roles.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => setSelectedRole(r)}
                className={`p-3.5 text-left cursor-pointer ${
                  selectedRole?.id === r.id ? 'bg-brand text-surface' : 'bg-canvas text-ink hover:bg-sky-tint'
                }`}
              >
                <div className="font-bold text-[14px]">{r.name}</div>
                <div className={`text-[11px] ${selectedRole?.id === r.id ? 'opacity-80' : 'text-ink-muted'}`}>
                  {r.code} &bull; {(r.permissions || []).length} permission(s)
                </div>
              </button>
            ))}
          </div>
        </Surface>

        <Surface elevation="sm" className="lg:col-span-8 p-5 flex flex-col gap-4">
          <div>
            <Heading as="h2" size="lg">
              Permission Matrix — {selectedRole?.name || 'Select Role'}
            </Heading>
            <Text size="sm" tone="muted">
              Zero hardcoded roles — toggle granular FIMCS permissions dynamically.
            </Text>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            {permissions.map((p) => {
              const checked = (selectedRole?.permissions || []).some((rp) => rp.id === p.id);
              return (
                <label
                  key={p.id}
                  className={`p-3 flex items-start gap-2.5 cursor-pointer ${
                    checked ? 'bg-sky-tint' : 'bg-canvas'
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={saving || !selectedRole}
                    onChange={() => togglePermission(p.id)}
                    className="mt-1"
                  />
                  <div>
                    <div className="font-mono font-bold text-[12px] text-ink">{p.code}</div>
                    <div className="text-[11px] text-ink-muted">{p.description}</div>
                  </div>
                </label>
              );
            })}
          </div>
        </Surface>
      </div>

      <Surface elevation="sm" className="p-5 flex flex-col gap-4">
        <div className="flex items-center gap-2">
          <Icon as={Users} size="md" className="text-sky" />
          <Heading as="h2" size="lg">Fuel Operations Users ({users.length})</Heading>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-[13px]">
            <thead>
              <tr className="bg-canvas text-ink-muted text-[11px] uppercase">
                <th className="p-3">Employee / Name</th>
                <th className="p-3">Email</th>
                <th className="p-3">Assigned Storage</th>
                <th className="p-3">Roles</th>
                <th className="p-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-canvas">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-sky-tint/40">
                  <td className="p-3">
                    <div className="font-bold text-ink">{u.full_name}</div>
                    <div className="text-[11px] text-ink-muted">{u.employee_code}</div>
                  </td>
                  <td className="p-3">{u.email}</td>
                  <td className="p-3 text-ink-secondary">{u.assigned_storage_name || 'All Storages'}</td>
                  <td className="p-3">
                    <div className="flex flex-wrap gap-1">
                      {(u.roles || []).map((r) => (
                        <Badge key={r.id} variant="sky">{r.name}</Badge>
                      ))}
                    </div>
                  </td>
                  <td className="p-3">
                    <Badge variant={u.is_active ? 'blue' : 'danger'}>{u.is_active ? 'ACTIVE' : 'INACTIVE'}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Surface>
    </div>
  );
}
