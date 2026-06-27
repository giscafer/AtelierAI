import { useMemo, useState } from 'react';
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
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Button } from '@/components/ui/button';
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

export default function AgentArtifactGallery({ artifacts, layout = 'grouped' }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const [selectedItem, setSelectedItem] = useState(null);

  const getMediaSource = (item) => {
    if (item.content && item.mime_type) {
      return `data:${item.mime_type};base64,${item.content}`;
    }
    return item.url;
  };

  const getIcon = (mimeType) => {
    if (!mimeType) return null;
    if (mimeType.startsWith('image/')) return <ImageIcon className="h-4 w-4" />;
    if (mimeType.startsWith('video/')) return <Film className="h-4 w-4" />;
    if (mimeType === 'text/csv') return <FileSpreadsheet className="h-4 w-4" />;
    return null;
  };

  const parsedCsv = useMemo(() => {
    if (selectedItem?.mime_type === 'text/csv' && selectedItem.content) {
      try {
        const csvString = atob(selectedItem.content);
        return Papa.parse(csvString, { header: true, skipEmptyLines: true }).data;
      } catch {
        return null;
      }
    }
    return null;
  }, [selectedItem]);

  const sortedArtifacts = useMemo(() => {
    if (!artifacts?.length) return [];
    return [...artifacts].sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0));
  }, [artifacts]);

  const groupedArtifacts = useMemo(() => {
    const groups = {};
    sortedArtifacts.forEach((item) => {
      const section = item.section_name || t('logs.other');
      if (!groups[section]) groups[section] = [];
      groups[section].push(item);
    });
    return groups;
  }, [sortedArtifacts, t]);

  const renderArtifactCard = (item, i) => (
    <div key={item.filename || i} className="min-w-0 overflow-hidden rounded-lg border bg-background">
      {item.mime_type?.startsWith('image/') && (
        <button
          type="button"
          onClick={() => { setSelectedItem(item); setOpen(true); }}
          className={cn(
            'flex w-full items-center justify-center bg-muted/30 p-2',
            layout === 'row' ? 'aspect-[4/3]' : item.is_grid ? 'aspect-square' : 'aspect-[3/4]',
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
        <button
          type="button"
          onClick={() => { setSelectedItem(item); setOpen(true); }}
          className="flex aspect-video w-full items-center justify-center bg-muted/30 p-2"
        >
          <video src={getMediaSource(item)} className="max-h-full max-w-full object-contain" />
        </button>
      )}
      {item.mime_type === 'text/csv' && (
        <div className="p-4">
          <p className="text-sm font-medium">{item.filename}</p>
          <Button variant="outline" size="sm" className="mt-2" onClick={() => { setSelectedItem(item); setOpen(true); }}>
            {t('common.viewCsv')}
          </Button>
        </div>
      )}
      <div className="flex items-center gap-2 border-t px-3 py-2 text-xs text-muted-foreground">
        {getIcon(item.mime_type)}
        <span>
          {item.is_grid
            ? t('lace.gridImage', { defaultValue: 'Four-panel grid' })
            : (item.caption || item.filename)}
        </span>
      </div>
    </div>
  );

  if (!artifacts?.length) {
    return <p className="text-sm text-muted-foreground">{t('common.noArtifacts')}</p>;
  }

  if (layout === 'row') {
    return (
      <>
        <div className="grid grid-cols-2 gap-4">
          {sortedArtifacts.map((item, i) => renderArtifactCard(item, i))}
        </div>
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogContent className="max-h-[90vh] overflow-y-auto">
            <DialogHeader>
              <DialogTitle>{selectedItem?.filename || 'Preview'}</DialogTitle>
            </DialogHeader>

            {selectedItem?.mime_type?.startsWith('image/') && (
              <img
                src={getMediaSource(selectedItem)}
                alt={selectedItem.caption || 'Preview'}
                className="max-h-[60vh] w-full object-contain"
              />
            )}
            {selectedItem?.mime_type?.startsWith('video/') && (
              <video src={getMediaSource(selectedItem)} controls className="max-h-[60vh] w-full" />
            )}
            {selectedItem?.mime_type === 'text/csv' && parsedCsv && (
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
              {selectedItem && (
                <a href={getMediaSource(selectedItem)} download={selectedItem.filename || 'download'}>
                  <Button>{t('common.download')}</Button>
                </a>
              )}
              <Button variant="outline" onClick={() => setOpen(false)}>
                {t('common.close')}
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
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

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{selectedItem?.filename || 'Preview'}</DialogTitle>
          </DialogHeader>

          {selectedItem?.mime_type?.startsWith('image/') && (
            <img
              src={getMediaSource(selectedItem)}
              alt={selectedItem.caption || 'Preview'}
              className="max-h-[60vh] w-full object-contain"
            />
          )}
          {selectedItem?.mime_type?.startsWith('video/') && (
            <video src={getMediaSource(selectedItem)} controls className="max-h-[60vh] w-full" />
          )}
          {selectedItem?.mime_type === 'text/csv' && parsedCsv && (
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
            {selectedItem && (
              <a href={getMediaSource(selectedItem)} download={selectedItem.filename || 'download'}>
                <Button>{t('common.download')}</Button>
              </a>
            )}
            <Button variant="outline" onClick={() => setOpen(false)}>
              {t('common.close')}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
