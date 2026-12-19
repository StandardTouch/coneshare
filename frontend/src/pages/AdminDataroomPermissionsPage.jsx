import { useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from 'sonner';
import { Loader2, Plus, Trash2 } from 'lucide-react';

import * as api from '../services/api';
import { AdminNav } from '../components/admin/AdminNav';
import { Button } from '../components/ui/Button';
import { Input } from '../components/ui/Input';
import { Skeleton } from '../components/ui/Skeleton';
import { ConfirmationDialog } from '../components/dialogs/ConfirmationDialog';

const EMPTY_FORM = { name: '', description: '', permissions: {} };

function clonePermissions(permissions = {}) {
  return { ...permissions };
}

export function AdminDataroomPermissionsPage() {
  const { t } = useTranslation();
  const [groups, setGroups] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState(null);

  const selectedGroup = useMemo(
    () => groups.find((group) => group.id === selectedId) || null,
    [groups, selectedId],
  );
  const catalog = selectedGroup?.permission_groups || groups[0]?.permission_groups || [];

  const loadGroups = useCallback(async () => {
    setIsLoading(true);
    try {
      const res = await api.getDataroomPermissionGroups();
      const list = Array.isArray(res.data) ? res.data : (res.data?.results || []);
      setGroups(list);
      setSelectedId((current) => current || list[0]?.id || null);
    } catch {
      // interceptor
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadGroups();
  }, [loadGroups]);

  useEffect(() => {
    if (!selectedGroup) {
      setForm(EMPTY_FORM);
      return;
    }
    setIsCreating(false);
    setForm({
      name: selectedGroup.name,
      description: selectedGroup.description || '',
      permissions: clonePermissions(selectedGroup.permissions),
    });
  }, [selectedGroup]);

  const startCreate = () => {
    setIsCreating(true);
    setSelectedId(null);
    const defaults = {};
    catalog.forEach((section) => {
      section.items.forEach((item) => {
        defaults[item.key] = item.scoped ? 'off' : false;
      });
    });
    setForm({ name: '', description: '', permissions: defaults });
  };

  const setPermission = (key, value) => {
    setForm((prev) => ({
      ...prev,
      permissions: { ...prev.permissions, [key]: value },
    }));
  };

  const handleSave = async (event) => {
    event.preventDefault();
    if (!form.name.trim()) return;
    setIsSaving(true);
    try {
      if (isCreating) {
        const res = await api.createDataroomPermissionGroup({
          name: form.name.trim(),
          description: form.description.trim(),
          permissions: form.permissions,
        });
        toast.success(t('admin.dataroomPermissions.createSuccess'));
        await loadGroups();
        setSelectedId(res.data.id);
      } else if (selectedGroup) {
        await api.updateDataroomPermissionGroup(selectedGroup.id, {
          name: form.name.trim(),
          description: form.description.trim(),
          permissions: form.permissions,
        });
        toast.success(t('admin.dataroomPermissions.updateSuccess'));
        await loadGroups();
      }
    } catch {
      // interceptor
    } finally {
      setIsSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setIsSaving(true);
    try {
      await api.deleteDataroomPermissionGroup(deleteTarget.id);
      toast.success(t('admin.dataroomPermissions.deleteSuccess'));
      setDeleteTarget(null);
      setSelectedId(null);
      await loadGroups();
    } catch {
      // interceptor
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div className="container mx-auto py-6">
      <AdminNav />
      <div className="mb-6 flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">{t('admin.dataroomPermissions.title')}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{t('admin.dataroomPermissions.subtitle')}</p>
        </div>
        <Button onClick={startCreate}>
          <Plus className="mr-2 h-4 w-4" />
          {t('admin.dataroomPermissions.addGroup')}
        </Button>
      </div>

      {isLoading ? (
        <Skeleton className="h-64 w-full" />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[240px_1fr]">
          <div className="rounded-lg border">
            {groups.map((group) => (
              <button
                key={group.id}
                type="button"
                onClick={() => setSelectedId(group.id)}
                className={`flex w-full items-center justify-between border-b px-4 py-3 text-left text-sm last:border-b-0 ${
                  selectedId === group.id ? 'bg-muted font-medium' : 'hover:bg-muted/50'
                }`}
              >
                <span>{group.name}</span>
                {group.is_system && (
                  <span className="text-[10px] uppercase text-muted-foreground">
                    {t('admin.dataroomPermissions.system')}
                  </span>
                )}
              </button>
            ))}
          </div>

          <form onSubmit={handleSave} className="space-y-6 rounded-lg border p-5">
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-sm font-medium" htmlFor="permission-group-name">
                  {t('admin.dataroomPermissions.name')}
                </label>
                <Input
                  id="permission-group-name"
                  value={form.name}
                  onChange={(e) => setForm((prev) => ({ ...prev, name: e.target.value }))}
                />
              </div>
              <div>
                <label className="mb-1 block text-sm font-medium" htmlFor="permission-group-description">
                  {t('admin.dataroomPermissions.description')}
                </label>
                <Input
                  id="permission-group-description"
                  value={form.description}
                  onChange={(e) => setForm((prev) => ({ ...prev, description: e.target.value }))}
                />
              </div>
            </div>

            {catalog.map((section) => (
              <div key={section.id} className="space-y-2">
                <h2 className="text-sm font-semibold">{section.label}</h2>
                <div className="space-y-2">
                  {section.items.map((item) => (
                    <div key={item.key} className="flex items-center justify-between gap-3 rounded border px-3 py-2">
                      <span className="text-sm">{item.label}</span>
                      {item.scoped ? (
                        <select
                          className="rounded border bg-background px-2 py-1 text-sm"
                          value={form.permissions[item.key] || 'off'}
                          onChange={(e) => setPermission(item.key, e.target.value)}
                          aria-label={item.label}
                        >
                          <option value="off">{t('admin.dataroomPermissions.scopeOff')}</option>
                          <option value="own">{t('admin.dataroomPermissions.scopeOwn')}</option>
                          <option value="any">{t('admin.dataroomPermissions.scopeAny')}</option>
                        </select>
                      ) : (
                        <input
                          type="checkbox"
                          checked={Boolean(form.permissions[item.key])}
                          onChange={(e) => setPermission(item.key, e.target.checked)}
                          aria-label={item.label}
                        />
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ))}

            <div className="flex items-center justify-between">
              {!isCreating && selectedGroup && !selectedGroup.is_system ? (
                <Button type="button" variant="destructive" onClick={() => setDeleteTarget(selectedGroup)}>
                  <Trash2 className="mr-2 h-4 w-4" />
                  {t('common.delete')}
                </Button>
              ) : <span />}
              <Button type="submit" disabled={isSaving || !form.name.trim()}>
                {isSaving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                {t('common.save')}
              </Button>
            </div>
          </form>
        </div>
      )}

      <ConfirmationDialog
        isOpen={!!deleteTarget}
        onOpenChange={() => setDeleteTarget(null)}
        title={t('admin.dataroomPermissions.deleteTitle')}
        description={t('admin.dataroomPermissions.deleteDescription')}
        onConfirm={handleDelete}
        confirmText={t('common.delete')}
        isLoading={isSaving}
      />
    </div>
  );
}
