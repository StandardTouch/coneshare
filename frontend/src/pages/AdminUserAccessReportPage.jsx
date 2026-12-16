import { Fragment, useCallback, useEffect, useState } from 'react';
import { Download, Loader2 } from 'lucide-react';
import { toast } from 'sonner';

import { AdminNav } from '../components/admin/AdminNav';
import { Button } from '../components/ui/Button';
import { Input } from '../components/ui/Input';
import { Skeleton } from '../components/ui/Skeleton';
import * as api from '../services/api';

function SummaryBadges({ summary }) {
  if (!summary || !Object.keys(summary).length) return <span className="text-muted-foreground text-xs">—</span>;
  const keys = ['view', 'download', 'upload', 'delete', 'share'];
  return (
    <div className="flex flex-wrap gap-1">
      {keys.map((k) => (
        <span
          key={k}
          className={`rounded px-1.5 py-0.5 text-[10px] uppercase ${
            summary[k] ? 'bg-primary/15 text-primary' : 'bg-muted text-muted-foreground'
          }`}
        >
          {k}
        </span>
      ))}
    </div>
  );
}

export function AdminUserAccessReportPage() {
  const [rows, setRows] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [filters, setFilters] = useState({ user: '', dataroom: '', role: '' });
  const [expanded, setExpanded] = useState({});

  const load = useCallback(async () => {
    setIsLoading(true);
    try {
      const res = await api.getAdminUserAccessReport({
        user: filters.user || undefined,
        dataroom: filters.dataroom || undefined,
        role: filters.role || undefined,
      });
      setRows(res.data.results || []);
    } catch {
      setRows([]);
    } finally {
      setIsLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    load();
  }, [load]);

  const handleExport = async () => {
    try {
      const res = await api.exportAdminUserAccessReportCsv({
        user: filters.user || undefined,
        dataroom: filters.dataroom || undefined,
        role: filters.role || undefined,
      });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', 'user-access-report.csv');
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      toast.error('Export failed');
    }
  };

  return (
    <div className="container mx-auto p-4 md:p-6 space-y-6">
      <h1 className="text-2xl font-bold tracking-tight">User access report</h1>
      <AdminNav />

      <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 flex-1">
          <Input
            placeholder="Filter by user"
            value={filters.user}
            onChange={(e) => setFilters((f) => ({ ...f, user: e.target.value }))}
          />
          <Input
            placeholder="Filter by dataroom"
            value={filters.dataroom}
            onChange={(e) => setFilters((f) => ({ ...f, dataroom: e.target.value }))}
          />
          <Input
            placeholder="Filter by role"
            value={filters.role}
            onChange={(e) => setFilters((f) => ({ ...f, role: e.target.value }))}
          />
        </div>
        <Button type="button" variant="outline" onClick={handleExport} className="gap-2">
          <Download className="h-4 w-4" />
          Export CSV
        </Button>
      </div>

      {isLoading ? (
        <Skeleton className="h-64 w-full" />
      ) : (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="bg-muted/50 text-left text-xs uppercase text-muted-foreground">
              <tr>
                <th className="p-3">User</th>
                <th className="p-3">Dataroom</th>
                <th className="p-3">Roles</th>
                <th className="p-3">Effective</th>
                <th className="p-3 w-24" />
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 && (
                <tr>
                  <td colSpan={5} className="p-4 text-center text-muted-foreground text-sm">
                    No rows
                  </td>
                </tr>
              )}
              {rows.map((row, idx) => {
                const key = `${row.user_id}-${row.dataroom_id || 'none'}-${idx}`;
                const isOpen = expanded[key];
                const permissionLabels = row.permission_labels || [];
                return (
                  <Fragment key={key}>
                    <tr className="border-t align-top">
                      <td className="p-3">
                        <div className="font-medium">{row.name || row.email}</div>
                        <div className="text-xs text-muted-foreground">{row.email}</div>
                      </td>
                      <td className="p-3">{row.dataroom_name || '—'}</td>
                      <td className="p-3 text-xs">
                        {(row.roles || []).map((r) => (
                          <div key={`${r.id}-${r.scope}`}>
                            {r.name}
                            <span className="text-muted-foreground">
                              {r.scope === 'all_datarooms' ? ' (all datarooms)' : ' (room)'}
                            </span>
                          </div>
                        ))}
                      </td>
                      <td className="p-3">
                        <SummaryBadges summary={row.effective_summary} />
                      </td>
                      <td className="p-3">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="text-xs"
                          onClick={() => setExpanded((e) => ({ ...e, [key]: !isOpen }))}
                        >
                          {isOpen ? 'Hide' : 'Details'}
                        </Button>
                      </td>
                    </tr>
                    {isOpen && (
                      <tr className="border-t bg-muted/20">
                        <td colSpan={5} className="p-3 text-xs text-muted-foreground">
                          {permissionLabels.length ? (
                            <ul className="list-disc space-y-0.5 pl-4">
                              {permissionLabels.map((label) => (
                                <li key={label}>{label}</li>
                              ))}
                            </ul>
                          ) : (
                            <span>No granular permissions</span>
                          )}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}