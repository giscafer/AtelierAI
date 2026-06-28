import { useCallback, useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { ReadyState } from 'react-use-websocket';
import {
  Calendar,
  Film,
  ImageIcon,
  Loader2,
  RefreshCw,
  Search,
  Star,
  Trash2,
} from 'lucide-react';

import { useWebSocketContext } from '@/contexts/WebSocketContext/index.jsx';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent } from '@/components/ui/card';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Separator } from '@/components/ui/separator';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';

async function fetchLibrary(params) {
  const qs = new URLSearchParams();
  if (params.favoritesOnly) qs.set('favorites_only', 'true');
  if (params.search) qs.set('search', params.search);
  const res = await fetch(`/api/library?${qs.toString()}`);
  if (!res.ok) throw new Error('Failed to load library');
  return res.json();
}

async function patchLibraryItem(itemId, body) {
  const res = await fetch(`/api/library/items/${encodeURIComponent(itemId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error('Failed to update item');
  return res.json();
}

async function deleteLibraryItem(itemId) {
  const res = await fetch(`/api/library/items/${encodeURIComponent(itemId)}`, {
    method: 'DELETE',
  });
  if (!res.ok) throw new Error('Failed to delete item');
  return res.json();
}

function formatDate(iso, locale) {
  if (!iso) return '';
  return new Intl.DateTimeFormat(locale, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(iso));
}

export default function LibraryPage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { sendJsonMessage, lastJsonMessage, readyState } = useWebSocketContext();

  const [previewItem, setPreviewItem] = useState(null);
  const [workflowFilter, setWorkflowFilter] = useState('all');
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [searchInput, setSearchInput] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [editCaption, setEditCaption] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [sceneDescription, setSceneDescription] = useState('');
  const [videoArtifact, setVideoArtifact] = useState(null);
  const [loadingVideo, setLoadingVideo] = useState(false);
  const [videoError, setVideoError] = useState('');
  const [deleteTarget, setDeleteTarget] = useState(null);

  const locale = i18n.resolvedLanguage?.startsWith('zh') ? 'zh-CN' : 'en-US';
  const isWsReady = readyState === ReadyState.OPEN;

  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ['library', favoritesOnly, searchQuery],
    queryFn: () => fetchLibrary({ favoritesOnly, search: searchQuery }),
    staleTime: 60_000,
  });

  const updateMutation = useMutation({
    mutationFn: ({ itemId, body }) => patchLibraryItem(itemId, body),
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ['library'] });
      setPreviewItem((prev) => (prev?.id === updated.id ? updated : prev));
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteLibraryItem,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['library'] });
      setDeleteTarget(null);
      setPreviewItem(null);
    },
  });

  const items = data?.items ?? [];
  const retentionDays = data?.retention_days ?? 30;

  const filteredItems = useMemo(() => {
    if (workflowFilter === 'all') return items;
    return items.filter((item) => item.workflow === workflowFilter);
  }, [items, workflowFilter]);

  const workflowCounts = useMemo(() => {
    const counts = { all: items.length };
    items.forEach((item) => {
      counts[item.workflow] = (counts[item.workflow] || 0) + 1;
    });
    return counts;
  }, [items]);

  const filters = [
    { id: 'all', labelKey: 'library.filterAll' },
    { id: 'lace_visual', labelKey: 'library.workflow.laceVisual' },
    { id: 'garment_three_view', labelKey: 'library.workflow.threeView' },
    { id: 'marketing', labelKey: 'library.workflow.marketing' },
  ];

  useEffect(() => {
    if (previewItem) {
      setEditCaption(previewItem.caption || '');
      setEditNotes(previewItem.notes || '');
      setSceneDescription('');
      setVideoArtifact(null);
      setVideoError('');
    }
  }, [previewItem]);

  useEffect(() => {
    if (!lastJsonMessage || !previewItem) return;
    const { event, data: msgData } = lastJsonMessage;
    if (msgData?.workflow !== 'library_video') return;
    if (msgData?.library_item_id && msgData.library_item_id !== previewItem.id) return;

    if (event === 'artifact' && msgData.mime_type?.startsWith('video/')) {
      setVideoArtifact(msgData);
      setLoadingVideo(false);
    }
    if (event === 'library_video_complete') {
      setLoadingVideo(false);
    }
    if (event === 'error') {
      setVideoError(msgData.message || t('library.videoError'));
      setLoadingVideo(false);
    }
  }, [lastJsonMessage, previewItem, t]);

  const toggleFavorite = useCallback(
    (item, e) => {
      e?.stopPropagation();
      updateMutation.mutate({
        itemId: item.id,
        body: { favorite: !item.favorite },
      });
    },
    [updateMutation],
  );

  const handleSaveMeta = () => {
    if (!previewItem) return;
    updateMutation.mutate({
      itemId: previewItem.id,
      body: { caption: editCaption, notes: editNotes },
    });
  };

  const handleGenerateVideo = () => {
    if (!previewItem || !isWsReady) {
      setVideoError(t('library.wsError'));
      return;
    }
    if (!sceneDescription.trim()) {
      setVideoError(t('library.needScene'));
      return;
    }
    setVideoError('');
    setVideoArtifact(null);
    setLoadingVideo(true);
    sendJsonMessage({
      event: 'library_generate_video',
      data: { item_id: previewItem.id, scene_description: sceneDescription.trim() },
    });
  };

  const videoSrc = videoArtifact?.content
    ? `data:${videoArtifact.mime_type};base64,${videoArtifact.content}`
    : null;

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary">{t('library.eyebrow')}</p>
          <h1 className="font-serif text-4xl font-semibold">{t('library.title')}</h1>
          <p className="max-w-2xl text-muted-foreground">{t('library.subtitle', { days: retentionDays })}</p>
        </div>
        <Button variant="outline" size="sm" onClick={() => refetch()} disabled={isFetching}>
          {isFetching ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
          {t('library.refresh')}
        </Button>
      </header>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder={t('library.searchPlaceholder')}
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && setSearchQuery(searchInput.trim())}
          />
        </div>
        <Button variant="secondary" onClick={() => setSearchQuery(searchInput.trim())}>
          {t('library.search')}
        </Button>
        <Button
          variant={favoritesOnly ? 'default' : 'outline'}
          size="sm"
          onClick={() => setFavoritesOnly((v) => !v)}
        >
          <Star className={cn('h-4 w-4', favoritesOnly && 'fill-current')} />
          {t('library.favoritesOnly')}
        </Button>
      </div>

      <div className="flex flex-wrap gap-2">
        {filters.map(({ id, labelKey }) => (
          <Button
            key={id}
            variant={workflowFilter === id ? 'default' : 'outline'}
            size="sm"
            onClick={() => setWorkflowFilter(id)}
          >
            {t(labelKey)}
            {workflowCounts[id] != null && (
              <Badge variant="secondary" className="ml-1.5 px-1.5 py-0 text-xs">
                {workflowCounts[id]}
              </Badge>
            )}
          </Button>
        ))}
      </div>

      {isLoading && (
        <div className="flex items-center justify-center gap-2 py-24 text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin" />
          {t('common.loading')}
        </div>
      )}

      {isError && (
        <Card>
          <CardContent className="py-10 text-center text-muted-foreground">{t('library.loadError')}</CardContent>
        </Card>
      )}

      {!isLoading && !isError && filteredItems.length === 0 && (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-16 text-center text-muted-foreground">
            <ImageIcon className="h-10 w-10 opacity-40" />
            <p>{t('library.empty')}</p>
          </CardContent>
        </Card>
      )}

      {!isLoading && !isError && filteredItems.length > 0 && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {filteredItems.map((item) => (
            <div
              key={item.id}
              className={cn(
                'group relative overflow-hidden rounded-xl border border-border bg-card',
                'transition-shadow hover:shadow-md',
              )}
            >
              <button
                type="button"
                onClick={() => setPreviewItem(item)}
                className="block w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <div className="aspect-[3/4] overflow-hidden bg-muted">
                  <img
                    src={item.url}
                    alt={item.caption || item.filename}
                    className="h-full w-full object-cover transition-transform group-hover:scale-[1.02]"
                    loading="lazy"
                  />
                </div>
                <div className="space-y-1.5 p-3">
                  <Badge variant="secondary" className="text-[10px] font-normal">
                    {t(`library.workflow.${item.workflow}`, { defaultValue: item.workflow })}
                  </Badge>
                  <p className="line-clamp-1 text-xs text-muted-foreground">
                    {item.caption || item.section_name || item.filename}
                  </p>
                  <p className="flex items-center gap-1 text-[10px] text-muted-foreground/80">
                    <Calendar className="h-3 w-3" />
                    {formatDate(item.created_at, locale)}
                  </p>
                </div>
              </button>
              <div className="absolute right-2 top-2 flex gap-1 opacity-0 transition-opacity group-hover:opacity-100">
                <Button
                  type="button"
                  size="icon"
                  variant="secondary"
                  className="h-8 w-8 shadow-sm"
                  onClick={(e) => toggleFavorite(item, e)}
                  disabled={updateMutation.isPending}
                >
                  <Star className={cn('h-4 w-4', item.favorite && 'fill-amber-400 text-amber-500')} />
                </Button>
                <Button
                  type="button"
                  size="icon"
                  variant="secondary"
                  className="h-8 w-8 shadow-sm"
                  onClick={(e) => {
                    e.stopPropagation();
                    setDeleteTarget(item);
                  }}
                >
                  <Trash2 className="h-4 w-4 text-destructive" />
                </Button>
              </div>
              {item.favorite && (
                <Star className="absolute left-2 top-2 h-4 w-4 fill-amber-400 text-amber-500 drop-shadow" />
              )}
            </div>
          ))}
        </div>
      )}

      {/* Preview & edit dialog */}
      <Dialog open={!!previewItem} onOpenChange={(open) => !open && setPreviewItem(null)}>
        <DialogContent className="max-h-[90vh] max-w-3xl overflow-y-auto">
          {previewItem && (
            <>
              <DialogHeader>
                <DialogTitle className="font-serif">
                  {previewItem.caption || previewItem.section_name || previewItem.filename}
                </DialogTitle>
              </DialogHeader>
              <div className="overflow-hidden rounded-lg border border-border bg-muted">
                <img
                  src={previewItem.url}
                  alt={previewItem.caption || previewItem.filename}
                  className="mx-auto max-h-[50vh] w-auto object-contain"
                />
              </div>
              <div className="flex flex-wrap gap-2 text-sm text-muted-foreground">
                <Badge variant="outline">
                  {t(`library.workflow.${previewItem.workflow}`, { defaultValue: previewItem.workflow })}
                </Badge>
                <span>{formatDate(previewItem.created_at, locale)}</span>
              </div>

              <div className="space-y-3">
                <div className="space-y-1.5">
                  <Label htmlFor="lib-caption">{t('library.captionLabel')}</Label>
                  <Input
                    id="lib-caption"
                    value={editCaption}
                    onChange={(e) => setEditCaption(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="lib-notes">{t('library.notesLabel')}</Label>
                  <Textarea
                    id="lib-notes"
                    rows={2}
                    value={editNotes}
                    onChange={(e) => setEditNotes(e.target.value)}
                    placeholder={t('library.notesPlaceholder')}
                  />
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={handleSaveMeta}
                  disabled={updateMutation.isPending}
                >
                  {updateMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  {t('library.saveMeta')}
                </Button>
              </div>

              <Separator />

              <div className="space-y-3">
                <div className="flex items-center gap-2">
                  <Film className="h-4 w-4 text-primary" />
                  <p className="text-sm font-medium">{t('library.videoSection')}</p>
                </div>
                <p className="text-xs text-muted-foreground">{t('library.videoHint')}</p>
                <div className="space-y-1.5">
                  <Label htmlFor="lib-scene">{t('library.sceneLabel')}</Label>
                  <Textarea
                    id="lib-scene"
                    rows={2}
                    value={sceneDescription}
                    onChange={(e) => setSceneDescription(e.target.value)}
                    placeholder={t('library.scenePlaceholder')}
                  />
                </div>
                {videoError && <p className="text-sm text-destructive">{videoError}</p>}
                <Button onClick={handleGenerateVideo} disabled={loadingVideo || !isWsReady}>
                  {loadingVideo ? <Loader2 className="h-4 w-4 animate-spin" /> : <Film className="h-4 w-4" />}
                  {loadingVideo ? t('library.generatingVideo') : t('library.generateVideo')}
                </Button>
                {videoSrc && (
                  <div className="overflow-hidden rounded-lg border border-border bg-black">
                    <video src={videoSrc} controls className="mx-auto max-h-64 w-full" />
                  </div>
                )}
              </div>

              <DialogFooter className="gap-2 sm:gap-0">
                <Button
                  variant="ghost"
                  className="text-destructive hover:text-destructive"
                  onClick={() => setDeleteTarget(previewItem)}
                >
                  <Trash2 className="h-4 w-4" />
                  {t('library.delete')}
                </Button>
                <Button variant="outline" onClick={() => setPreviewItem(null)}>
                  {t('common.close')}
                </Button>
                <Button asChild>
                  <a href={previewItem.url} download={previewItem.filename} target="_blank" rel="noreferrer">
                    {t('common.download')}
                  </a>
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>

      {/* Delete confirmation */}
      <Dialog open={!!deleteTarget} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{t('library.deleteConfirmTitle')}</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">{t('library.deleteConfirmBody')}</p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              {t('common.close')}
            </Button>
            <Button
              variant="destructive"
              onClick={() => deleteMutation.mutate(deleteTarget.id)}
              disabled={deleteMutation.isPending}
            >
              {deleteMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {t('library.delete')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
