import { useCallback, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { FileSpreadsheet, Film, ImageIcon } from 'lucide-react';
import Papa from 'papaparse';

import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import LibraryLightbox from '@/components/LibraryLightbox/index.jsx';
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Button } from '@/components/ui/button';
import { resolveArtifactMediaSrc } from '@/lib/libraryMedia.js';
import { cn } from '@/lib/utils';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';

const columnsToShow = [
  'object_id',
  'object_name',
  'object_begin_date',
  'object_end_date',
  'distance',
  'gcs_url',
];

const STUDIO_CSV = 'met_rag_results.csv';
const STUDIO_IMAGE_ROW = ['moodboard.png', 'generated_image.png'];

function getSectionLabel(item, t) {
  if (item.section_key) {
    return t(`home.gallery.${item.section_key}`, { defaultValue: item.section_name || item.section_key });
  }
  return item.section_name || t('logs.other');
}

export default function AgentArtifactGallery({ artifacts, layout = 'grouped', accordionTitleKey }) {
  const { t } = useTranslation();
  const [csvOpen, setCsvOpen] = useState(false);
  const [selectedCsvItem, setSelectedCsvItem] = useState(null);
  const [lightboxOpen, setLightboxOpen] = useState(false);
  const [lightboxIndex, setLightboxIndex] = useState(0);

  const getMediaSource = (item) => resolveArtifactMediaSrc(item);

  const getIcon = (mimeType) => {
    if (!mimeType) return null;
    if (mimeType.startsWith('image/')) return <ImageIcon className="h-4 w-4" />;
    if (mimeType.startsWith('video/')) return <Film className="h-4 w-4" />;
    if (mimeType === 'text/csv') return <FileSpreadsheet className="h-4 w-4" />;
    return null;
  };

  const parsedCsv = useMemo(() => {
    if (selectedCsvItem?.mime_type === 'text/csv' && selectedCsvItem.content) {
      try {
        const csvString = atob(selectedCsvItem.content);
        return Papa.parse(csvString, { header: true, skipEmptyLines: true }).data;
      } catch {
        return null;
      }
    }
    return null;
  }, [selectedCsvItem]);

  const sortedArtifacts = useMemo(() => {
    if (!artifacts?.length) return [];
    return [...artifacts].sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0));
  }, [artifacts]);

  const groupedArtifacts = useMemo(() => {
    const groups = {};
    sortedArtifacts.forEach((item) => {
      const section = getSectionLabel(item, t);
      if (!groups[section]) groups[section] = [];
      groups[section].push(item);
    });
    return groups;
  }, [sortedArtifacts, t]);

  const lightboxItems = useMemo(
    () => sortedArtifacts.filter((item) => item.mime_type?.startsWith('image/')),
    [sortedArtifacts],
  );

  const getArtifactSlideTitle = useCallback(
    (item) => {
      if (item.is_grid) {
        return t('panoramaWeaver.gridImage', { defaultValue: 'Four-panel grid' });
      }
      return item.caption || item.filename || '';
    },
    [t],
  );

  const openImageLightbox = useCallback(
    (item) => {
      const index = lightboxItems.findIndex(
        (entry) => entry.filename === item.filename && entry.sort_order === item.sort_order,
      );
      setLightboxIndex(index >= 0 ? index : 0);
      setLightboxOpen(true);
    },
    [lightboxItems],
  );

  const studioRows = useMemo(() => {
    const byFilename = Object.fromEntries(
      sortedArtifacts.filter((item) => item.filename).map((item) => [item.filename, item]),
    );
    const csvItem = byFilename[STUDIO_CSV];
    const imageRow = STUDIO_IMAGE_ROW.map((name) => byFilename[name]).filter(Boolean);
    const used = new Set([STUDIO_CSV, ...STUDIO_IMAGE_ROW]);
    const extras = sortedArtifacts.filter((item) => !used.has(item.filename));
    return { csvItem, imageRow, extras };
  }, [sortedArtifacts]);

  const renderArtifactCard = (item, i) => {
    const equalHeight = layout === 'fabric-garments' || layout === 'try-on-row';

    return (
    <div
      key={item.filename || i}
      className={cn(
        'min-w-0 overflow-hidden rounded-lg border bg-background',
        equalHeight && 'flex h-full flex-col',
      )}
    >
      {item.mime_type?.startsWith('image/') && (
        <button
          type="button"
          onClick={() => openImageLightbox(item)}
          className={cn(
            'flex w-full items-center justify-center bg-muted/30 p-2',
            equalHeight
              ? 'min-h-[300px] flex-1 sm:min-h-[380px]'
              : layout === 'row'
                ? 'aspect-[4/3]'
                : item.is_grid
                  ? 'aspect-square'
                  : 'aspect-[3/4]',
          )}
        >
          <img
            src={getMediaSource(item)}
            alt={item.caption || 'Image'}
            className="max-h-full max-w-full object-contain transition-opacity hover:opacity-90"
          />
        </button>
      )}
      {item.mime_type?.startsWith('video/') && (
        <div className="flex aspect-video w-full items-center justify-center bg-muted/30 p-2">
          <video src={getMediaSource(item)} controls className="max-h-full max-w-full object-contain" />
        </div>
      )}
      {item.mime_type === 'text/csv' && (
        <div className="p-4">
          <p className="text-sm font-medium">{item.filename}</p>
          <Button
            variant="outline"
            size="sm"
            className="mt-2"
            onClick={() => { setSelectedCsvItem(item); setCsvOpen(true); }}
          >
            {t('common.viewCsv')}
          </Button>
        </div>
      )}
      <div
        className={cn(
          'flex items-center gap-2 border-t px-3 py-2 text-xs text-muted-foreground',
          equalHeight && 'mt-auto shrink-0',
        )}
      >
        {getIcon(item.mime_type)}
        <span>
          {item.is_grid
            ? t('panoramaWeaver.gridImage', { defaultValue: 'Four-panel grid' })
            : (item.caption || item.filename)}
        </span>
      </div>
    </div>
    );
  };

  if (!artifacts?.length) {
    return <p className="text-sm text-muted-foreground">{t('common.noArtifacts')}</p>;
  }

  const csvDialog = (
    <Dialog open={csvOpen} onOpenChange={setCsvOpen}>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>{selectedCsvItem?.filename || 'Preview'}</DialogTitle>
        </DialogHeader>

        {selectedCsvItem?.mime_type === 'text/csv' && parsedCsv && (
          <Table>
            <TableHeader>
              <TableRow>
                {columnsToShow.map((col) => (
                  <TableHead key={col}>{col}</TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {parsedCsv.map((row, rowIdx) => (
                <TableRow key={rowIdx}>
                  {columnsToShow.map((col) => (
                    <TableCell key={col}>{row[col] ?? ''}</TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={() => setCsvOpen(false)}>
            {t('common.close')}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );

  const imageLightbox = (
    <LibraryLightbox
      open={lightboxOpen}
      index={lightboxIndex}
      items={lightboxItems}
      onClose={() => setLightboxOpen(false)}
      getSlideTitle={getArtifactSlideTitle}
    />
  );

  const renderStudioCard = (item, i) => (
    <div key={item.filename || i} className="min-w-0 space-y-2">
      <p className="font-serif text-sm font-medium text-foreground">{getSectionLabel(item, t)}</p>
      {renderArtifactCard(item, i)}
    </div>
  );

  if (layout === 'try-on-row') {
    const multi = sortedArtifacts.length > 1;
    return (
      <>
        <div
          className={cn(
            'grid grid-cols-1 items-stretch gap-4',
            multi && 'sm:grid-cols-2',
          )}
        >
          {sortedArtifacts.map((item, i) => renderStudioCard(item, i))}
        </div>
        {csvDialog}
        {imageLightbox}
      </>
    );
  }

  if (layout === 'fabric-garments') {
    return (
      <>
        <Accordion type="single" collapsible defaultValue="garments" className="w-full">
          <AccordionItem value="garments">
            <AccordionTrigger className="font-serif text-lg">
              {t(accordionTitleKey || 'panoramaWeaver.garmentSection')}
            </AccordionTrigger>
            <AccordionContent>
              <div className="grid grid-cols-1 items-stretch gap-4 sm:grid-cols-2">
                {sortedArtifacts.map((item, i) => renderArtifactCard(item, i))}
              </div>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
        {csvDialog}
        {imageLightbox}
      </>
    );
  }

  if (layout === 'studio') {
    const { csvItem, imageRow, extras } = studioRows;
    return (
      <>
        <div className="space-y-6">
          {csvItem && (
            <section>{renderStudioCard(csvItem, 0)}</section>
          )}
          {imageRow.length > 0 && (
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {imageRow.map((item, i) => renderStudioCard(item, i))}
            </section>
          )}
          {extras.length > 0 && (
            <section className="grid gap-4 sm:grid-cols-2">
              {extras.map((item, i) => renderStudioCard(item, i))}
            </section>
          )}
        </div>
        {csvDialog}
        {imageLightbox}
      </>
    );
  }

  if (layout === 'row') {
    return (
      <>
        <div className="grid grid-cols-2 gap-4">
          {sortedArtifacts.map((item, i) => renderArtifactCard(item, i))}
        </div>
        {csvDialog}
        {imageLightbox}
      </>
    );
  }

  return (
    <>
      <Accordion type="multiple" defaultValue={Object.keys(groupedArtifacts)} className="w-full">
        {Object.entries(groupedArtifacts).map(([sectionName, sectionArtifacts]) => (
          <AccordionItem key={sectionName} value={sectionName}>
            <AccordionTrigger className="font-serif text-lg">{sectionName}</AccordionTrigger>
            <AccordionContent>
              <div className="grid gap-4 sm:grid-cols-2">
                {sectionArtifacts.map((item, i) => renderArtifactCard(item, i))}
              </div>
            </AccordionContent>
          </AccordionItem>
        ))}
      </Accordion>
      {csvDialog}
      {imageLightbox}
    </>
  );
}
