import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import {
  Calendar,
  Film,
  Globe,
  ImageIcon,
  Loader2,
  RefreshCw,
  Search,
  Star,
  Trash2,
  X,
  ZoomIn,
} from 'lucide-react';

import { useAgentStreamContext } from '@/contexts/AgentStreamContext/index.jsx';
import { useAuth } from '@/contexts/AuthContext/index.jsx';
import VideoUpgradeDialog from '@/components/VideoUpgradeDialog/index.jsx';
import ModelSelector from '@/components/ModelSelector/index.jsx';
import { Alert, AlertDescription } from '@/components/ui/alert';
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Separator } from '@/components/ui/separator';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';
import { apiJson } from '@/lib/apiClient.js';
import { useVideoEntitlement } from '@/hooks/useVideoEntitlement.js';
import {
  getStoredModelKey,
  VIDEO_MODEL_STORAGE_KEY,
} from '@/hooks/useMediaModels.js';
import { downloadLibraryItem, downloadLibraryItemSync, resolveLibraryDownloadUrl } from '@/lib/libraryMedia.js';
import { LibraryImage, LibraryVideo } from '@/components/LibraryMedia/index.jsx';
import LibraryLightbox from '@/components/LibraryLightbox/index.jsx';
import {
  isFabricWeaverWorkflow,
  normalizeFabricWeaverWorkflow,
  WORKFLOW_FABRIC_WEAVER,
  WORKFLOW_FABRIC_WEAVER_LEGACY,
} from '@/constants/workflows.js';

async function fetchLibrary(params) {
  const qs = new URLSearchParams();
  if (params.favoritesOnly) qs.set('favorites_only', 'true');
  if (params.search) qs.set('search', params.search);
  if (params.scope === 'public') qs.set('scope', 'public');
  else if (params.allUsers) qs.set('all_users', 'true');
  else if (params.userId) qs.set('user_id', params.userId);
  return apiJson(`/api/library?${qs.toString()}`);
}

async function fetchAdminUsers() {
  return apiJson('/api/admin/users?limit=100&page=1');
}

async function patchLibraryItem(itemId, body) {
  return apiJson(`/api/library/items/${encodeURIComponent(itemId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

async function deleteLibraryItem(itemId) {
  return apiJson(`/api/library/items/${encodeURIComponent(itemId)}`, {
    method: 'DELETE',
  });
}

function formatDate(iso, locale) {
  if (!iso) return '';
  return new Intl.DateTimeFormat(locale, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(iso));
}

const MARKETING_FILE_ORDER = {
  'moodboard.png': 0,
  'generated_image.png': 1,
};

const FABRIC_WEAVER_FILE_ORDER = {
  'pattern_reference_1.png': 0,
  'pattern_reference_2.png': 1,
  'fabric_pattern_variation_1.png': 2,
  'fabric_pattern_variation_2.png': 3,
  'fabric_pattern_variation_grid.png': 4,
  'try_on_model_1.png': 5,
  'try_on_garment_ref_1.png': 6,
  'try_on_garment_1.png': 7,
  'try_on_image_1.png': 8,
  'garment_image_1.png': 9,
  'garment_image_2.png': 10,
};

const THREE_VIEW_FILE_ORDER = {
  'garment_front_view.png': 0,
  'garment_three_view_sheet.png': 1,
};

function sortByFileOrder(items, orderMap) {
  return [...items].sort(
    (a, b) => (orderMap[a.filename] ?? 99) - (orderMap[b.filename] ?? 99),
  );
}

function sortMarketingItems(items) {
  return sortByFileOrder(items, MARKETING_FILE_ORDER);
}

function sortFabricWeaverItems(items) {
  return sortByFileOrder(items, FABRIC_WEAVER_FILE_ORDER);
}

function sortThreeViewItems(items) {
  return sortByFileOrder(items, THREE_VIEW_FILE_ORDER);
}

const LIBRARY_PAGE_SIZE = 8;

const SESSION_GROUP_CONFIG = {
  marketing: {
    sort: sortMarketingItems,
    primaryFilename: 'generated_image.png',
  },
  [WORKFLOW_FABRIC_WEAVER]: {
    sort: sortFabricWeaverItems,
    primaryFilename: 'try_on_image_1.png',
  },
  [WORKFLOW_FABRIC_WEAVER_LEGACY]: {
    sort: sortFabricWeaverItems,
    primaryFilename: 'try_on_image_1.png',
  },
  garment_three_view: {
    sort: sortThreeViewItems,
    primaryFilename: 'garment_three_view_sheet.png',
  },
};

function extractPatternFileIndex(filename, prefix) {
  const match = filename?.match(new RegExp(`^${prefix}(\\d+)\\.png$`));
  return match ? Number(match[1]) : null;
}

function isPatternReferenceItem(item) {
  return item.section_key === 'pattern_reference'
    || item.filename?.startsWith('pattern_reference_');
}

function isPatternResultItem(item) {
  return item.section_key === 'pattern_result'
    || (item.filename?.startsWith('fabric_pattern_variation_')
      && item.filename !== 'fabric_pattern_variation_grid.png');
}

function isCadReferenceItem(item) {
  return item.section_key === 'cad_reference'
    || item.filename?.startsWith('cad_reference_');
}

function isCadResultItem(item) {
  return item.section_key === 'cad_result'
    || item.filename?.startsWith('garment_cad_');
}

function isPatternVariationGroup(items) {
  return items.some(isPatternReferenceItem) && items.some(isPatternResultItem);
}

function isGarmentCadGroup(items) {
  return items.some(isCadReferenceItem) || items.some(isCadResultItem);
}

function buildGarmentCadPairs(referenceItems, resultItems) {
  const refsByIndex = new Map();
  referenceItems.forEach((item) => {
    const index = extractPatternFileIndex(item.filename, 'cad_reference_');
    if (index != null) refsByIndex.set(index, item);
  });

  const resultsByIndex = new Map();
  resultItems.forEach((item) => {
    const index = extractPatternFileIndex(item.filename, 'garment_cad_');
    if (index != null) resultsByIndex.set(index, item);
  });

  const indices = [...new Set([...refsByIndex.keys(), ...resultsByIndex.keys()])].sort(
    (a, b) => a - b,
  );

  return indices.map((index) => ({
    index,
    reference: refsByIndex.get(index) ?? null,
    result: resultsByIndex.get(index) ?? null,
  }));
}

function buildPatternVariationPairs(referenceItems, resultItems) {
  const refsByIndex = new Map();
  referenceItems.forEach((item) => {
    const index = extractPatternFileIndex(item.filename, 'pattern_reference_');
    if (index != null) refsByIndex.set(index, item);
  });

  const resultsByIndex = new Map();
  resultItems.forEach((item) => {
    const index = extractPatternFileIndex(item.filename, 'fabric_pattern_variation_');
    if (index != null) resultsByIndex.set(index, item);
  });

  const indices = [...new Set([...refsByIndex.keys(), ...resultsByIndex.keys()])].sort(
    (a, b) => a - b,
  );

  return indices.map((index) => ({
    index,
    reference: refsByIndex.get(index) ?? null,
    result: resultsByIndex.get(index) ?? null,
  }));
}

function isTryOnGroup(items) {
  return items.some((item) => item.filename === 'try_on_image_1.png');
}

function getGallerySectionLabel(item, t) {
  if (item.mime_type?.startsWith('video/')) {
    return t('library.savedVideoTitle');
  }
  const key = item.section_key || item.section_name;
  if (key === 'designInspirations' || key === 'fashionImage') {
    return t(`home.gallery.${key}`);
  }
  if (isFabricWeaverWorkflow(item.workflow)) {
    if (isPatternReferenceItem(item)) {
      const index = extractPatternFileIndex(item.filename, 'pattern_reference_');
      return index != null
        ? t('panoramaWeaver.patternReferenceN', { n: index })
        : t('panoramaWeaver.patternReferenceImage');
    }
    if (isPatternResultItem(item)) {
      const index = extractPatternFileIndex(item.filename, 'fabric_pattern_variation_');
      return index != null
        ? t('panoramaWeaver.patternResultN', { n: index })
        : t('panoramaWeaver.patternResultImage');
    }
    if (isCadReferenceItem(item)) {
      return t('panoramaWeaver.cadReferenceImage');
    }
    if (isCadResultItem(item)) {
      return t('panoramaWeaver.cadResultImage');
    }
    if (item.filename === 'fabric_pattern_variation_grid.png') {
      return t('panoramaWeaver.patternGridImage');
    }
    if (item.filename === 'try_on_model_1.png') {
      return t('panoramaWeaver.tryOnModelLabel');
    }
    if (item.filename === 'try_on_garment_ref_1.png') {
      return item.section_key === 'try_on_fabric_ref'
        ? t('panoramaWeaver.tryOnFabricRefLabel')
        : t('panoramaWeaver.tryOnGarmentRefLabel');
    }
    if (item.filename === 'try_on_garment_1.png') {
      return t('panoramaWeaver.tryOnGarmentResultTitle');
    }
    if (item.filename === 'try_on_image_1.png') {
      return t('panoramaWeaver.tryOnResultLabel');
    }
    if (item.filename === 'garment_image_2.png') return t('panoramaWeaver.gridImage');
    return t('panoramaWeaver.imageN', { n: 1 });
  }
  return item.caption || item.section_name || item.filename;
}

const FABRIC_WEAVER_KNOWN_FILENAMES = new Set([
  'pattern_reference_1.png',
  'pattern_reference_2.png',
  'fabric_pattern_variation_1.png',
  'fabric_pattern_variation_2.png',
  'fabric_pattern_variation_grid.png',
  'cad_reference_1.png',
  'garment_cad_1.png',
  'try_on_model_1.png',
  'try_on_garment_ref_1.png',
  'try_on_garment_1.png',
  'try_on_image_1.png',
  'garment_image_1.png',
  'garment_image_2.png',
]);

const FABRIC_WEAVER_SYSTEM_CAPTIONS = new Set([
  'Fabric Pattern Variation Board',
  'try_on_model_1.png',
  'try_on_garment_ref_1.png',
  'try_on_garment_1.png',
  'try_on_image_1.png',
  'garment_image_1.png',
  'garment_image_2.png',
  '模特图',
  '服装图',
  '布料参考图',
  '生成的成衣图',
  '换装结果',
]);

function getItemDisplayTitle(item, t) {
  const caption = item.caption?.trim();
  const localized = getGallerySectionLabel(item, t);

  if (
    isFabricWeaverWorkflow(item.workflow)
    && FABRIC_WEAVER_KNOWN_FILENAMES.has(item.filename)
    && (!caption || FABRIC_WEAVER_SYSTEM_CAPTIONS.has(caption) || caption === item.filename)
  ) {
    return localized;
  }

  return caption || localized;
}

function getGroupSessionTitle(group, t) {
  const { workflow } = group.primary;
  if (workflow === 'marketing') return t('library.sessionTitle');
  if (isFabricWeaverWorkflow(workflow)) {
    if (isPatternVariationGroup(group.items)) {
      return t('library.sessionTitlePatternVariation');
    }
    if (isGarmentCadGroup(group.items)) {
      return t('library.sessionTitleGarmentCad');
    }
    if (isTryOnGroup(group.items)) {
      return t('library.sessionTitleTryOn');
    }
    return t('library.sessionTitleFabricWeaver');
  }
  if (workflow === 'garment_three_view') return t('library.sessionTitleThreeView');
  return getItemDisplayTitle(group.primary, t);
}

function getGroupDesignBrief(group) {
  const item = group.items.find((i) => i.design_brief) || group.primary;
  return item?.design_brief?.trim() || '';
}

function getGroupCardSubtitle(group, t) {
  const designBrief = getGroupDesignBrief(group);
  if (designBrief) return designBrief;
  if (group.items.length > 1) return getGroupSessionTitle(group, t);
  return getItemDisplayTitle(group.primary, t);
}

function groupLibraryItems(items) {
  const used = new Set();
  const groups = [];

  for (const item of items) {
    if (used.has(item.id)) continue;

    const sessionConfig = SESSION_GROUP_CONFIG[item.workflow];
    if (sessionConfig) {
      let sessionItems;
      if (item.session_id) {
        sessionItems = items.filter(
          (i) => i.workflow === item.workflow && i.session_id === item.session_id,
        );
      } else {
        const timeKey = item.created_at?.slice(0, 19);
        sessionItems = items.filter(
          (i) => i.workflow === item.workflow
            && !i.session_id
            && timeKey
            && i.created_at?.slice(0, 19) === timeKey,
        );
        if (sessionItems.length < 2) {
          used.add(item.id);
          groups.push({ key: item.id, items: [item], primary: item });
          continue;
        }
      }

      sessionItems = sessionConfig.sort(sessionItems);
      sessionItems.forEach((i) => used.add(i.id));
      groups.push({
        key: item.session_id
          ? `${item.workflow}-${item.session_id}`
          : `${item.workflow}-time-${item.created_at?.slice(0, 19)}`,
        items: sessionItems,
        primary:
          sessionItems.find((i) => i.filename === sessionConfig.primaryFilename) || sessionItems[0],
      });
      continue;
    }

    used.add(item.id);
    groups.push({ key: item.id, items: [item], primary: item });
  }

  return groups;
}

async function deleteLibraryItems(itemIds) {
  await Promise.all(itemIds.map((id) => deleteLibraryItem(id)));
}

export default function LibraryPage() {
  const { t, i18n } = useTranslation();
  const queryClient = useQueryClient();
  const { profile, isAdmin, isSuperAdmin, loading: authLoading } = useAuth();
  const { isApiHealthy, runWorkflowJob } = useAgentStreamContext();
  const {
    billingEnabled,
    videoAllowed,
    currentPlan,
    upgradePlan,
    contactEmail,
    upgradeOpen,
    setUpgradeOpen,
    requireVideo,
  } = useVideoEntitlement();

  const [previewItem, setPreviewItem] = useState(null);
  const [previewGroup, setPreviewGroup] = useState([]);
  const [lightboxOpen, setLightboxOpen] = useState(false);
  const [lightboxIndex, setLightboxIndex] = useState(0);
  const [lightboxItems, setLightboxItems] = useState([]);
  const [workflowFilter, setWorkflowFilter] = useState('all');
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const [searchInput, setSearchInput] = useState('');
  const [searchQuery, setSearchQuery] = useState('');
  const [editCaption, setEditCaption] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [sceneDescription, setSceneDescription] = useState('');
  const [videoModel, setVideoModel] = useState(() =>
    getStoredModelKey(VIDEO_MODEL_STORAGE_KEY, 'seedance-2-fast'));
  const [videoArtifact, setVideoArtifact] = useState(null);
  const [freshLinkedVideo, setFreshLinkedVideo] = useState(null);
  const [loadingVideo, setLoadingVideo] = useState(false);
  const [videoError, setVideoError] = useState('');
  const savedVideoSectionRef = useRef(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [saveFeedback, setSaveFeedback] = useState(null);
  const [libraryScope, setLibraryScope] = useState('mine');
  const [libraryPage, setLibraryPage] = useState(1);

  const browsePublic = libraryScope === 'public';
  const browseAllUsers = libraryScope === 'all';
  const browseUserId = libraryScope !== 'mine' && libraryScope !== 'all' && libraryScope !== 'public'
    ? libraryScope
    : null;
  const readOnlyBrowse = libraryScope !== 'mine';

  const locale = i18n.resolvedLanguage?.startsWith('zh') ? 'zh-CN' : 'en-US';

  const userId = profile?.uid;

  const { data: adminUsersData } = useQuery({
    queryKey: ['admin', 'users', 'library-scope', userId],
    queryFn: fetchAdminUsers,
    enabled: isSuperAdmin && Boolean(userId) && !authLoading,
    staleTime: 120_000,
  });

  const adminUsers = adminUsersData?.users ?? [];

  const { data, isLoading, isError, refetch, isFetching } = useQuery({
    queryKey: ['library', userId, favoritesOnly, searchQuery, libraryScope],
    queryFn: () => fetchLibrary({
      favoritesOnly: browsePublic ? false : favoritesOnly,
      search: searchQuery,
      scope: browsePublic ? 'public' : undefined,
      allUsers: browseAllUsers,
      userId: browseUserId,
    }),
    enabled: Boolean(userId) && !authLoading,
    staleTime: 60_000,
  });

  useEffect(() => {
    if (!userId) return;
    setLibraryScope('mine');
    setLibraryPage(1);
    setPreviewItem(null);
    setPreviewGroup([]);
    setLightboxOpen(false);
    setLightboxItems([]);
    setFavoritesOnly(false);
    setSearchInput('');
    setSearchQuery('');
    setDeleteTarget(null);
  }, [userId]);

  useEffect(() => {
    setLibraryPage(1);
  }, [workflowFilter, favoritesOnly, searchQuery, libraryScope]);

  const updateMutation = useMutation({
    mutationFn: ({ itemId, body }) => patchLibraryItem(itemId, body),
    onSuccess: (updated, variables) => {
      queryClient.invalidateQueries({ queryKey: ['library'] });
      setPreviewItem((prev) => (
        prev?.id === updated.id ? { ...updated, linked_video: prev.linked_video ?? updated.linked_video } : prev
      ));
      if (variables.body.public !== undefined) {
        setPreviewGroup((prev) => prev.map((item) => (
          item.id === updated.id ? { ...item, public: updated.public } : item
        )));
      }
      if (variables.body.caption !== undefined || variables.body.notes !== undefined) {
        setSaveFeedback('success');
      }
    },
    onError: (_error, variables) => {
      if (variables.body.caption !== undefined || variables.body.notes !== undefined) {
        setSaveFeedback('error');
      }
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteLibraryItems,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['library'] });
      setDeleteTarget(null);
      setPreviewItem(null);
      setPreviewGroup([]);
    },
  });

  const items = data?.items ?? [];
  const retentionDays = data?.retention_days ?? 30;

  const filteredItems = useMemo(() => {
    if (workflowFilter === 'all') return items;
    if (workflowFilter === WORKFLOW_FABRIC_WEAVER) {
      return items.filter((item) => isFabricWeaverWorkflow(item.workflow));
    }
    return items.filter((item) => item.workflow === workflowFilter);
  }, [items, workflowFilter]);

  const displayGroups = useMemo(() => groupLibraryItems(filteredItems), [filteredItems]);

  const libraryTotalPages = Math.max(1, Math.ceil(displayGroups.length / LIBRARY_PAGE_SIZE));

  useEffect(() => {
    if (libraryPage > libraryTotalPages) {
      setLibraryPage(libraryTotalPages);
    }
  }, [libraryPage, libraryTotalPages]);

  const paginatedGroups = useMemo(() => {
    const start = (libraryPage - 1) * LIBRARY_PAGE_SIZE;
    return displayGroups.slice(start, start + LIBRARY_PAGE_SIZE);
  }, [displayGroups, libraryPage]);

  const showLibraryLoading = authLoading || (Boolean(userId) && isLoading);
  const showLibraryError = !authLoading && Boolean(userId) && isError;
  const showLibraryEmpty = !showLibraryLoading && !showLibraryError && displayGroups.length === 0;
  const showLibraryGrid = !showLibraryLoading && !showLibraryError && displayGroups.length > 0;

  const videoSourceItem = useMemo(() => {
    if (!previewGroup.length) return previewItem;
    const workflow = previewGroup[0]?.workflow;
    if (workflow === 'marketing') {
      return previewGroup.find((item) => item.filename === 'generated_image.png') || previewItem;
    }
    if (isFabricWeaverWorkflow(workflow)) {
      return previewGroup.find((item) => item.filename === 'try_on_image_1.png')
        || previewGroup.find((item) => item.filename === 'garment_image_1.png')
        || previewItem;
    }
    return previewItem;
  }, [previewGroup, previewItem]);

  const linkedVideo = useMemo(() => {
    if (freshLinkedVideo) return freshLinkedVideo;
    if (videoSourceItem?.linked_video) return videoSourceItem.linked_video;
    return previewGroup.find((item) => item.linked_video)?.linked_video ?? null;
  }, [freshLinkedVideo, videoSourceItem, previewGroup]);

  const groupHasLinkedVideo = useCallback(
    (group) => group.items.some((item) => item.linked_video),
    [],
  );

  const workflowCounts = useMemo(() => {
    const counts = { all: items.length };
    items.forEach((item) => {
      const key = normalizeFabricWeaverWorkflow(item.workflow);
      counts[key] = (counts[key] || 0) + 1;
    });
    return counts;
  }, [items]);

  const filters = [
    { id: 'all', labelKey: 'library.filterAll' },
    { id: WORKFLOW_FABRIC_WEAVER, labelKey: 'library.workflow.fabricWeaver' },
    { id: 'garment_three_view', labelKey: 'library.workflow.threeView' },
    { id: 'marketing', labelKey: 'library.workflow.marketing' },
  ];

  const handleDownloadItem = useCallback((item, e) => {
    e?.preventDefault();
    e?.stopPropagation();
    if (downloadLibraryItemSync(item)) return;
    void downloadLibraryItem(item);
  }, []);

  const openLightbox = useCallback((item) => {
    const group = previewGroup.some((entry) => entry.id === item.id) ? previewGroup : [item];
    const index = group.findIndex((entry) => entry.id === item.id);
    setLightboxItems(group);
    setLightboxIndex(index >= 0 ? index : 0);
    setLightboxOpen(true);
  }, [previewGroup]);

  const closeLightbox = useCallback(() => {
    setLightboxOpen(false);
    setLightboxItems([]);
  }, []);

  const closePreview = useCallback(() => {
    closeLightbox();
    setPreviewItem(null);
    setPreviewGroup([]);
  }, [closeLightbox]);

  const openPreview = useCallback((group) => {
    closeLightbox();
    setPreviewItem(group.primary);
    setPreviewGroup(group.items);
  }, [closeLightbox]);

  const getLightboxSlideTitle = useCallback(
    (item) => getGallerySectionLabel(item, t),
    [t],
  );

  const renderDetailImage = (item, { compact = false } = {}) => (
    <div className="group/image relative overflow-hidden rounded-lg border border-border bg-muted">
      <LibraryImage
        item={item}
        alt={getGallerySectionLabel(item, t)}
        className={cn(
          'mx-auto w-full min-w-0 object-contain',
          compact ? 'max-h-[22vh] sm:max-h-[30vh]' : 'max-h-[40vh] sm:max-h-[36vh]',
        )}
      />
      <Button
        type="button"
        size="icon"
        variant="secondary"
        className="absolute right-2 top-2 h-8 w-8 shadow-sm opacity-90 transition-opacity hover:opacity-100"
        aria-label={t('library.zoomPreview')}
        onClick={() => openLightbox(item)}
      >
        <ZoomIn className="h-4 w-4" />
      </Button>
    </div>
  );

  const renderDetailImageTile = (item, { compact = false } = {}) => (
    <div key={item.id} className="min-w-0 space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <p className="font-serif text-sm font-medium text-foreground">
          {getGallerySectionLabel(item, t)}
        </p>
        {isPatternReferenceItem(item) && (
          <Badge variant="secondary">{t('library.patternReferenceBadge')}</Badge>
        )}
        {isPatternResultItem(item) && (
          <Badge variant="default">{t('library.patternResultBadge')}</Badge>
        )}
      </div>
      {renderDetailImage(item, { compact })}
    </div>
  );

  const renderPatternVariationPairRow = (pair) => (
    <div
      key={`pattern-pair-${pair.index}`}
      className="grid min-w-0 grid-cols-2 items-start gap-3 sm:gap-4"
    >
      {pair.reference ? (
        renderDetailImageTile(pair.reference, { compact: true })
      ) : (
        <div aria-hidden className="min-w-0" />
      )}
      {pair.result ? (
        renderDetailImageTile(pair.result, { compact: true })
      ) : (
        <div aria-hidden className="min-w-0" />
      )}
    </div>
  );

  const renderPreviewImages = () => {
    if (previewGroup.length <= 1) {
      return renderDetailImage(previewItem);
    }

    if (!isPatternVariationGroup(previewGroup) && !isGarmentCadGroup(previewGroup)) {
      return (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {previewGroup.map((item) => renderDetailImageTile(item))}
        </div>
      );
    }

    if (isGarmentCadGroup(previewGroup)) {
      const referenceItems = previewGroup.filter(isCadReferenceItem);
      const resultItems = previewGroup.filter(isCadResultItem);
      const cadPairs = buildGarmentCadPairs(referenceItems, resultItems);

      return (
        <div className="space-y-4">
          {cadPairs.length > 0 ? (
            cadPairs.map((pair) => renderPatternVariationPairRow(pair))
          ) : (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {previewGroup.map((item) => renderDetailImageTile(item))}
            </div>
          )}
        </div>
      );
    }

    const referenceItems = previewGroup.filter(isPatternReferenceItem);
    const resultItems = previewGroup.filter(isPatternResultItem);
    const otherItems = previewGroup.filter(
      (item) => !isPatternReferenceItem(item) && !isPatternResultItem(item),
    );
    const patternPairs = buildPatternVariationPairs(referenceItems, resultItems);

    return (
      <div className="space-y-4">
        {patternPairs.length > 0 && (
          <section className="space-y-4">
            {patternPairs.map((pair) => renderPatternVariationPairRow(pair))}
          </section>
        )}
        {otherItems.length > 0 && (
          <section className="space-y-3">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {otherItems.map((item) => renderDetailImageTile(item))}
            </div>
          </section>
        )}
      </div>
    );
  };

  useEffect(() => {
    if (previewItem) {
      setEditCaption(previewItem.caption || '');
      setEditNotes(previewItem.notes || '');
      setSceneDescription('');
      setVideoArtifact(null);
      setFreshLinkedVideo(null);
      setVideoError('');
      setSaveFeedback(null);
    }
  }, [previewItem]);

  useEffect(() => {
    if (saveFeedback !== 'success') return undefined;
    const timer = setTimeout(() => setSaveFeedback(null), 3000);
    return () => clearTimeout(timer);
  }, [saveFeedback]);

  const scrollToSavedVideo = useCallback(() => {
    savedVideoSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, []);

  const toggleFavorite = useCallback(
    (group, e) => {
      e?.stopPropagation();
      const nextFavorite = !group.primary.favorite;
      group.items.forEach((item) => {
        updateMutation.mutate({
          itemId: item.id,
          body: { favorite: nextFavorite },
        });
      });
    },
    [updateMutation],
  );

  const togglePublic = useCallback(
    (group, e) => {
      e?.stopPropagation();
      const nextPublic = !group.primary.public;
      group.items.forEach((item) => {
        updateMutation.mutate({
          itemId: item.id,
          body: { public: nextPublic },
        });
      });
    },
    [updateMutation],
  );

  const handleDeleteGroup = (group) => {
    setDeleteTarget({ ids: group.items.map((item) => item.id), label: group.primary });
  };

  const handleSaveMeta = () => {
    if (!previewItem) return;
    setSaveFeedback(null);
    updateMutation.mutate({
      itemId: previewItem.id,
      body: { caption: editCaption, notes: editNotes },
    });
  };

  const startVideoGeneration = async () => {
    if (!videoSourceItem || !isApiHealthy) {
      setVideoError(t('library.apiError'));
      return;
    }
    if (!sceneDescription.trim()) {
      setVideoError(t('library.needScene'));
      return;
    }
    setVideoError('');
    setVideoArtifact(null);
    setLoadingVideo(true);

    const sourceItemId = videoSourceItem.id;

    try {
      await runWorkflowJob(
        'library/video',
        { item_id: sourceItemId, scene_description: sceneDescription.trim(), video_model: videoModel },
        (event, msgData) => {
          if (msgData?.workflow !== 'library_video') return;
          if (msgData?.library_item_id && msgData.library_item_id !== sourceItemId) return;

          if (event === 'artifact' && msgData.mime_type?.startsWith('video/')) {
            setVideoArtifact(msgData);
            setLoadingVideo(false);
          }
          if (event === 'library_video_complete') {
            setLoadingVideo(false);
            if (msgData.library_video) {
              setFreshLinkedVideo(msgData.library_video);
              queryClient.invalidateQueries({ queryKey: ['library'] });
              setTimeout(() => {
                savedVideoSectionRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
              }, 150);
            }
          }
          if (event === 'error') {
            setVideoError(msgData.message || t('library.videoError'));
            setLoadingVideo(false);
          }
          if (event === 'done') {
            setLoadingVideo(false);
          }
        },
      );
    } catch {
      setLoadingVideo(false);
      setVideoError(t('library.videoError'));
    }
  };

  const handleGenerateVideo = () => {
    requireVideo(startVideoGeneration);
  };

  return (
    <div className="mx-auto max-w-6xl space-y-8">
      <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <p className="text-xs font-medium uppercase tracking-[0.2em] text-primary">{t('library.eyebrow')}</p>
          <h1 className="font-serif text-4xl font-semibold">{t('library.title')}</h1>
          <p className="max-w-2xl text-muted-foreground">
            {browsePublic
              ? t('library.subtitlePublic')
              : readOnlyBrowse
                ? t('library.subtitleAdmin', { days: retentionDays })
                : t('library.subtitle', { days: retentionDays })}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => refetch()} disabled={isFetching}>
          {isFetching ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
          {t('library.refresh')}
        </Button>
      </header>

      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <Label htmlFor="library-scope" className="shrink-0 text-sm text-muted-foreground">
          {t('library.scopeLabel')}
        </Label>
        <Select value={libraryScope} onValueChange={setLibraryScope}>
          <SelectTrigger id="library-scope" className="h-9 w-full max-w-md sm:w-[280px]" aria-label={t('library.scopeLabel')}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="mine">{t('library.scopeMine')}</SelectItem>
            <SelectItem value="public">{t('library.scopePublic')}</SelectItem>
            {isSuperAdmin && (
              <SelectItem value="all">{t('library.scopeAllUsers')}</SelectItem>
            )}
            {isSuperAdmin && adminUsers
              .filter((u) => u.uid !== profile?.uid)
              .map((u) => (
                <SelectItem key={u.uid} value={u.uid}>
                  {u.email || u.display_name || u.uid}
                </SelectItem>
              ))}
          </SelectContent>
        </Select>
        {readOnlyBrowse && (
          <Badge variant="outline" className="w-fit text-xs font-normal">
            {t('library.readOnlyHint')}
          </Badge>
        )}
      </div>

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
        {!browsePublic && (
          <Button
            variant={favoritesOnly ? 'default' : 'outline'}
            size="sm"
            onClick={() => setFavoritesOnly((v) => !v)}
          >
            <Star className={cn('h-4 w-4', favoritesOnly && 'fill-current')} />
            {t('library.favoritesOnly')}
          </Button>
        )}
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

      {showLibraryLoading && (
        <div className="flex items-center justify-center gap-2 py-24 text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin" />
          {t('common.loading')}
        </div>
      )}

      {showLibraryError && (
        <Card>
          <CardContent className="py-10 text-center text-muted-foreground">{t('library.loadError')}</CardContent>
        </Card>
      )}

      {showLibraryEmpty && (
        <Card>
          <CardContent className="flex flex-col items-center gap-3 py-16 text-center text-muted-foreground">
            <ImageIcon className="h-10 w-10 opacity-40" />
            <p>{browsePublic ? t('library.emptyPublic') : t('library.empty')}</p>
          </CardContent>
        </Card>
      )}

      {showLibraryGrid && (
        <div className="space-y-4">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {paginatedGroups.map((group) => (
            <div
              key={group.key}
              className={cn(
                'group relative overflow-hidden rounded-xl border border-border bg-card',
                'transition-shadow hover:shadow-md',
              )}
            >
              <button
                type="button"
                onClick={() => openPreview(group)}
                className="block w-full text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <div className="aspect-[3/4] overflow-hidden bg-muted">
                  {group.items.length > 1 ? (
                    <div className="grid h-full grid-cols-2 gap-px bg-border">
                      {group.items.map((item) => (
                        <LibraryImage
                          key={item.id}
                          item={item}
                          alt={getGallerySectionLabel(item, t)}
                          className="h-full w-full object-cover transition-transform group-hover:scale-[1.02]"
                          loading="lazy"
                        />
                      ))}
                    </div>
                  ) : (
                    <LibraryImage
                      item={group.primary}
                      alt={group.primary.caption || group.primary.filename}
                      className="h-full w-full object-cover transition-transform group-hover:scale-[1.02]"
                      loading="lazy"
                    />
                  )}
                </div>
                <div className="space-y-1.5 p-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant="secondary" className="text-[10px] font-normal">
                      {t(`library.workflow.${group.primary.workflow}`, { defaultValue: group.primary.workflow })}
                    </Badge>
                    {group.items.length > 1 && (
                      <Badge variant="outline" className="text-[10px] font-normal">
                        {t('library.groupImages', { count: group.items.length })}
                      </Badge>
                    )}
                    {groupHasLinkedVideo(group) && (
                      <Badge variant="outline" className="gap-0.5 text-[10px] font-normal">
                        <Film className="h-3 w-3" />
                        {t('library.savedVideoTitle')}
                      </Badge>
                    )}
                    {readOnlyBrowse && group.primary.owner_email && (
                      <Badge variant="outline" className="max-w-[140px] truncate text-[10px] font-normal">
                        {group.primary.owner_email}
                      </Badge>
                    )}
                    {!readOnlyBrowse && group.primary.public && (
                      <Badge variant="outline" className="gap-0.5 text-[10px] font-normal">
                        <Globe className="h-3 w-3" />
                        {t('library.publicBadge')}
                      </Badge>
                    )}
                  </div>
                  <p className="line-clamp-2 text-xs text-muted-foreground">
                    {getGroupCardSubtitle(group, t)}
                  </p>
                  <p className="flex items-center gap-1 text-[10px] text-muted-foreground/80">
                    <Calendar className="h-3 w-3" />
                    {formatDate(group.primary.created_at, locale)}
                  </p>
                </div>
              </button>
              <div className="absolute right-2 top-2 flex gap-1 opacity-0 transition-opacity group-hover:opacity-100">
                {!readOnlyBrowse && (
                  <>
                    {isAdmin && (
                      <Button
                        type="button"
                        size="icon"
                        variant="secondary"
                        className="h-8 w-8 shadow-sm"
                        aria-label={group.primary.public ? t('library.unpublish') : t('library.publish')}
                        onClick={(e) => togglePublic(group, e)}
                        disabled={updateMutation.isPending}
                      >
                        <Globe className={cn('h-4 w-4', group.primary.public && 'text-primary')} />
                      </Button>
                    )}
                    <Button
                      type="button"
                      size="icon"
                      variant="secondary"
                      className="h-8 w-8 shadow-sm"
                      onClick={(e) => toggleFavorite(group, e)}
                      disabled={updateMutation.isPending}
                    >
                      <Star className={cn('h-4 w-4', group.primary.favorite && 'fill-amber-400 text-amber-500')} />
                    </Button>
                    <Button
                      type="button"
                      size="icon"
                      variant="secondary"
                      className="h-8 w-8 shadow-sm"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteGroup(group);
                      }}
                    >
                      <Trash2 className="h-4 w-4 text-destructive" />
                    </Button>
                  </>
                )}
              </div>
              {group.primary.favorite && (
                <Star className="absolute left-2 top-2 h-4 w-4 fill-amber-400 text-amber-500 drop-shadow" />
              )}
              {!readOnlyBrowse && group.primary.public && !group.primary.favorite && (
                <Globe className="absolute left-2 top-2 h-4 w-4 text-primary drop-shadow" />
              )}
            </div>
          ))}
        </div>
        {libraryTotalPages > 1 && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-muted/20 px-4 py-3">
            <p className="text-sm text-muted-foreground">
              {t('admin.paginationSummary', {
                from: (libraryPage - 1) * LIBRARY_PAGE_SIZE + 1,
                to: Math.min(libraryPage * LIBRARY_PAGE_SIZE, displayGroups.length),
                total: displayGroups.length,
              })}
            </p>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="bg-background"
                disabled={libraryPage <= 1 || isFetching}
                onClick={() => setLibraryPage((p) => Math.max(1, p - 1))}
              >
                {t('admin.prevPage')}
              </Button>
              <span className="min-w-[4.5rem] text-center text-sm tabular-nums text-muted-foreground">
                {libraryPage} / {libraryTotalPages}
              </span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="bg-background"
                disabled={libraryPage >= libraryTotalPages || isFetching}
                onClick={() => setLibraryPage((p) => p + 1)}
              >
                {t('admin.nextPage')}
              </Button>
            </div>
          </div>
        )}
        </div>
      )}

      {/* Preview & edit dialog */}
      <Dialog
        open={!!previewItem}
        onOpenChange={(open) => {
          if (!open) {
            if (lightboxOpen) {
              closeLightbox();
              return;
            }
            closePreview();
          }
        }}
      >
        <DialogContent
          hideCloseButton
          className="flex max-h-[90vh] max-w-3xl flex-col gap-0 overflow-hidden p-0"
          onInteractOutside={(e) => e.preventDefault()}
          onPointerDownOutside={(e) => e.preventDefault()}
          onEscapeKeyDown={(e) => {
            if (lightboxOpen) {
              e.preventDefault();
            }
          }}
        >
          {previewItem && (
            <>
              <DialogHeader className="flex shrink-0 flex-row items-center justify-between space-y-0 border-b px-6 py-4 text-left">
                <DialogTitle className="font-serif pr-4">
                  {previewGroup.length > 1
                    ? getGroupSessionTitle({ primary: previewItem, items: previewGroup }, t)
                    : getItemDisplayTitle(previewItem, t)}
                </DialogTitle>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8 shrink-0"
                  aria-label={t('common.close')}
                  onClick={closePreview}
                >
                  <X className="h-4 w-4" />
                </Button>
              </DialogHeader>

              <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-6 py-4">
              {renderPreviewImages()}

              {linkedVideo && (
                <div className="flex flex-wrap items-center gap-2">
                  <Button type="button" size="sm" variant="secondary" onClick={scrollToSavedVideo}>
                    <Film className="h-4 w-4" />
                    {t('library.viewSavedVideo')}
                  </Button>
                  <Button type="button" size="sm" variant="outline" asChild>
                    <a href={resolveLibraryDownloadUrl(linkedVideo)} target="_blank" rel="noreferrer">
                      {t('common.download')}
                    </a>
                  </Button>
                </div>
              )}

              <div className="flex flex-wrap gap-2 text-sm text-muted-foreground">
                <Badge variant="outline">
                  {t(`library.workflow.${previewItem.workflow}`, { defaultValue: previewItem.workflow })}
                </Badge>
                <span>{formatDate(previewItem.created_at, locale)}</span>
                {readOnlyBrowse && previewItem.owner_email && (
                  <Badge variant="secondary">{previewItem.owner_email}</Badge>
                )}
                {!readOnlyBrowse && previewItem.public && (
                  <Badge variant="outline" className="gap-1">
                    <Globe className="h-3 w-3" />
                    {t('library.publicBadge')}
                  </Badge>
                )}
              </div>

              {isAdmin && !readOnlyBrowse && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="w-fit"
                  disabled={updateMutation.isPending}
                  onClick={() => togglePublic({ items: previewGroup, primary: previewItem })}
                >
                  <Globe className={cn('h-4 w-4', previewItem.public && 'text-primary')} />
                  {previewItem.public ? t('library.unpublish') : t('library.publish')}
                </Button>
              )}

              {getGroupDesignBrief({ items: previewGroup, primary: previewItem }) && (
                <div className="space-y-1.5">
                  <p className="text-sm font-medium">{t('library.designBriefLabel')}</p>
                  <p className="whitespace-pre-wrap text-sm text-muted-foreground">
                    {getGroupDesignBrief({ items: previewGroup, primary: previewItem })}
                  </p>
                </div>
              )}

              {!readOnlyBrowse && (
                <div className="space-y-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="lib-caption">{t('library.captionLabel')}</Label>
                    <Input
                      id="lib-caption"
                      value={editCaption}
                      onChange={(e) => {
                        setEditCaption(e.target.value);
                        setSaveFeedback(null);
                      }}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="lib-notes">{t('library.notesLabel')}</Label>
                    <Textarea
                      id="lib-notes"
                      rows={2}
                      className="min-h-16"
                      value={editNotes}
                      onChange={(e) => {
                        setEditNotes(e.target.value);
                        setSaveFeedback(null);
                      }}
                      placeholder={t('library.notesPlaceholder')}
                    />
                  </div>
                  {saveFeedback === 'success' && (
                    <Alert variant="success">
                      <AlertDescription>{t('library.saveSuccess')}</AlertDescription>
                    </Alert>
                  )}
                  {saveFeedback === 'error' && (
                    <Alert variant="destructive">
                      <AlertDescription>{t('library.saveError')}</AlertDescription>
                    </Alert>
                  )}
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
              )}

              {!readOnlyBrowse && <Separator />}

              {linkedVideo && (
                <div ref={savedVideoSectionRef} className="space-y-3">
                  <div className="flex items-center gap-2">
                    <Film className="h-4 w-4 text-primary" />
                    <p className="text-sm font-medium">{t('library.savedVideoTitle')}</p>
                  </div>
                  {linkedVideo.scene_description && (
                    <p className="text-xs text-muted-foreground">{linkedVideo.scene_description}</p>
                  )}
                  <div className="overflow-hidden rounded-lg border border-border bg-black">
                    <LibraryVideo item={linkedVideo} controls className="mx-auto max-h-64 w-full" />
                  </div>
                </div>
              )}

              {linkedVideo && !readOnlyBrowse && <Separator />}

              {!readOnlyBrowse && (
              <div className="space-y-3">
                <div className="flex items-center gap-2">
                  <Film className="h-4 w-4 text-primary" />
                  <p className="text-sm font-medium">{t('library.videoSection')}</p>
                </div>
                <p className="text-xs text-muted-foreground">{t('library.videoHint')}</p>
                <ModelSelector
                  id="library-video-model"
                  type="video"
                  value={videoModel}
                  onChange={setVideoModel}
                />
                <div className="space-y-1.5">
                  <Label htmlFor="lib-scene">{t('library.sceneLabel')}</Label>
                  <Textarea
                    id="lib-scene"
                    rows={2}
                    className="min-h-18"
                    value={sceneDescription}
                    onChange={(e) => setSceneDescription(e.target.value)}
                    placeholder={t('library.scenePlaceholder')}
                  />
                </div>
                {videoError && <p className="text-sm text-destructive">{videoError}</p>}
                {billingEnabled && !videoAllowed && (
                  <p className="text-xs text-muted-foreground">{t('billing.videoUpgrade.lockedHint')}</p>
                )}
                <Button onClick={handleGenerateVideo} disabled={loadingVideo || !isApiHealthy}>
                  {loadingVideo ? <Loader2 className="h-4 w-4 animate-spin" /> : <Film className="h-4 w-4" />}
                  {loadingVideo ? t('library.generatingVideo') : t('library.generateVideo')}
                </Button>
                {videoArtifact?.content && (
                  <div className="overflow-hidden rounded-lg border border-border bg-black">
                    <video
                      src={`data:${videoArtifact.mime_type};base64,${videoArtifact.content}`}
                      controls
                      className="mx-auto max-h-64 w-full"
                    />
                  </div>
                )}
                {freshLinkedVideo && !loadingVideo && (
                  <Alert variant="success">
                    <AlertDescription>{t('library.videoSaved')}</AlertDescription>
                  </Alert>
                )}
              </div>
              )}

              </div>

              <DialogFooter className="shrink-0 gap-2 border-t px-6 py-4 sm:gap-0">
                {!readOnlyBrowse && (
                  <Button
                    variant="ghost"
                    className="text-destructive hover:text-destructive"
                    onClick={() => handleDeleteGroup({ items: previewGroup, primary: previewItem })}
                  >
                    <Trash2 className="h-4 w-4" />
                    {t('library.delete')}
                  </Button>
                )}
                <Button type="button" variant="outline" onClick={closePreview}>
                  {t('common.close')}
                </Button>
                <Button
                  type="button"
                  onClick={(e) => handleDownloadItem(previewItem, e)}
                >
                  {t('common.download')}
                </Button>
              </DialogFooter>
            </>
          )}
        </DialogContent>
      </Dialog>

      <LibraryLightbox
        open={lightboxOpen}
        index={lightboxIndex}
        items={lightboxItems}
        onClose={closeLightbox}
        getSlideTitle={getLightboxSlideTitle}
      />

      {/* Delete confirmation */}
      <Dialog open={!!deleteTarget} onOpenChange={(open) => !open && setDeleteTarget(null)}>
        <DialogContent className="max-w-sm">
          <DialogHeader>
            <DialogTitle>{t('library.deleteConfirmTitle')}</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-muted-foreground">
            {deleteTarget?.ids?.length > 1
              ? t('library.deleteConfirmBodyGroup', { count: deleteTarget.ids.length })
              : t('library.deleteConfirmBody')}
          </p>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDeleteTarget(null)}>
              {t('common.close')}
            </Button>
            <Button
              variant="destructive"
              onClick={() => deleteMutation.mutate(deleteTarget.ids || [deleteTarget.id])}
              disabled={deleteMutation.isPending}
            >
              {deleteMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {t('library.delete')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <VideoUpgradeDialog
        open={upgradeOpen}
        onOpenChange={setUpgradeOpen}
        currentPlan={currentPlan}
        upgradePlan={upgradePlan}
        contactEmail={contactEmail}
      />
    </div>
  );
}
