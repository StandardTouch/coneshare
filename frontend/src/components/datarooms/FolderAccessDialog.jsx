import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Check, Loader2, Search, Users } from 'lucide-react';
import { toast } from 'sonner';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '../ui/Dialog';
import { Button } from '../ui/Button';
import { Input } from '../ui/Input';
import { Avatar, AvatarFallback, AvatarImage } from '../ui/Avatar';
import { getDataroomCollaborators, getDataroomFolderAccess, updateDataroomFolderAccess } from '../../services/api';
import { getAvatarInitial } from '../../utils/formatters';

function collaboratorUser(collaborator) {
  return collaborator?.user || collaborator || {};
}

export function FolderAccessDialog({ isOpen, onOpenChange, dataroomId, folder }) {
  const { t } = useTranslation();
  const [mode, setMode] = useState('all');
  const [collaborators, setCollaborators] = useState([]);
  const [selectedIds, setSelectedIds] = useState([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!isOpen) {
      setSearchQuery('');
      return undefined;
    }
    if (!folder?.id || !dataroomId) return undefined;
    let cancelled = false;
    setLoading(true);
    Promise.all([
      getDataroomCollaborators(dataroomId),
      getDataroomFolderAccess(folder.id),
    ])
      .then(([collabRes, accessRes]) => {
        if (cancelled) return;
        const list = Array.isArray(collabRes.data)
          ? collabRes.data
          : (collabRes.data?.collaborators || collabRes.data?.results || []);
        setCollaborators(list);
        setMode(accessRes.data?.mode === 'selected' ? 'selected' : 'all');
        setSelectedIds((accessRes.data?.collaborators || []).map((item) => String(item.id)));
      })
      .catch(() => {
        if (!cancelled) toast.error(t('datarooms.folderAccessSaveFailed'));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [isOpen, folder?.id, dataroomId, t]);

  const filteredCollaborators = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return collaborators;
    return collaborators.filter((collaborator) => {
      const user = collaboratorUser(collaborator);
      const name = String(user.name || '').toLowerCase();
      const email = String(user.email || '').toLowerCase();
      return name.includes(query) || email.includes(query);
    });
  }, [collaborators, searchQuery]);

  const toggleUser = (userId) => {
    const id = String(userId);
    setSelectedIds((current) => (
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id]
    ));
  };

  const handleSave = async () => {
    if (!folder?.id) return;
    setSaving(true);
    try {
      await updateDataroomFolderAccess(folder.id, {
        mode,
        user_ids: mode === 'selected' ? selectedIds : [],
      });
      toast.success(t('datarooms.folderAccessSaved'));
      onOpenChange(false);
    } catch {
      toast.error(t('datarooms.folderAccessSaveFailed'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md p-0 overflow-hidden">
        <DialogHeader className="p-6 pb-4 border-b">
          <DialogTitle className="flex items-center gap-2 text-xl font-semibold">
            <Users className="h-5 w-5 text-primary" />
            {t('datarooms.folderAccessTitle')}
          </DialogTitle>
          <DialogDescription className="text-sm text-muted-foreground">
            {t('datarooms.folderAccessDescription')}
          </DialogDescription>
        </DialogHeader>
        <div className="p-6 space-y-4">
          {loading ? (
            <div className="flex items-center justify-center py-8">
              <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
            </div>
          ) : (
            <>
              <div className="space-y-2">
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name="folder-access-mode"
                    checked={mode === 'all'}
                    onChange={() => setMode('all')}
                  />
                  {t('datarooms.folderAccessAll')}
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="radio"
                    name="folder-access-mode"
                    checked={mode === 'selected'}
                    onChange={() => setMode('selected')}
                  />
                  {t('datarooms.folderAccessSelected')}
                </label>
              </div>
              {mode === 'selected' && (
                <div className="space-y-3 rounded-lg border bg-muted/30 p-4">
                  <div className="relative">
                    <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
                    <Input
                      placeholder={t('datarooms.searchMembersPlaceholder')}
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      className="pl-9 bg-background"
                      aria-label={t('datarooms.searchMembersPlaceholder')}
                    />
                  </div>
                  {collaborators.length === 0 ? (
                    <p className="text-sm text-muted-foreground">{t('datarooms.folderAccessNoCollaborators')}</p>
                  ) : filteredCollaborators.length === 0 ? (
                    <p className="text-xs text-muted-foreground text-center py-2">
                      {t('datarooms.noEligibleMembersFound')}
                    </p>
                  ) : (
                    <div className="max-h-56 overflow-y-auto rounded-md border bg-background divide-y">
                      {filteredCollaborators.map((collaborator) => {
                        const user = collaboratorUser(collaborator);
                        const userId = String(user.id);
                        const isSelected = selectedIds.includes(userId);
                        const displayName = user.name || user.email;
                        return (
                          <button
                            type="button"
                            key={userId}
                            onClick={() => toggleUser(userId)}
                            aria-label={displayName}
                            aria-pressed={isSelected}
                            className={`w-full flex items-center justify-between p-2.5 text-sm cursor-pointer hover:bg-muted/50 transition-colors text-left focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-primary ${
                              isSelected ? 'bg-primary/5' : ''
                            }`}
                          >
                            <div className="flex items-center gap-2.5 min-w-0">
                              <Avatar className="h-7 w-7 rounded-full">
                                {user.avatar_url && <AvatarImage src={user.avatar_url} />}
                                <AvatarFallback className="text-[10px]">
                                  {getAvatarInitial(user.name, user.email)}
                                </AvatarFallback>
                              </Avatar>
                              <div className="min-w-0">
                                <p className="font-medium truncate text-xs sm:text-sm">
                                  {displayName}
                                </p>
                                {user.name && user.email && (
                                  <p className="text-[11px] text-muted-foreground truncate">
                                    {user.email}
                                  </p>
                                )}
                              </div>
                            </div>
                            <div
                              className={`flex h-4 w-4 shrink-0 items-center justify-center rounded border ${
                                isSelected
                                  ? 'border-primary bg-primary text-primary-foreground'
                                  : 'border-muted-foreground/40'
                              }`}
                            >
                              {isSelected && <Check className="h-3 w-3" />}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  )}
                  {selectedIds.length > 0 && (
                    <p className="text-xs text-muted-foreground">
                      {t('documents.selectedCount', { count: selectedIds.length })}
                    </p>
                  )}
                </div>
              )}
            </>
          )}
        </div>
        <DialogFooter className="px-6 pb-6">
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button onClick={handleSave} disabled={loading || saving}>
            {saving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
            {t('datarooms.folderAccessSave')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
