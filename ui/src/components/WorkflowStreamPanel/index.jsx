import { useEffect, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import {
  CheckCircle2,
  Circle,
  Loader2,
  ScrollText,
} from 'lucide-react';

import AgentLogViewer from '@/components/AgentLogViewer/index.jsx';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog';
import { cn } from '@/lib/utils';

const IMAGE_STEP_ORDER = ['upload', 'analyze', 'generate', 'save', 'done'];
const VIDEO_STEP_ORDER = ['prepare', 'generate', 'save', 'done'];

function getLatestStage(logs) {
  for (let i = logs.length - 1; i >= 0; i -= 1) {
    const stage = logs[i]?.data?.stage;
    if (stage) return stage;
  }
  return null;
}

function buildStepStates(stepOrder, logs, isRunning) {
  const latestStage = getLatestStage(logs);
  const latestIndex = latestStage ? stepOrder.indexOf(latestStage) : -1;

  if (latestIndex === -1 && isRunning) {
    return stepOrder.map((id, index) => ({
      id,
      status: index === 0 ? 'active' : 'pending',
    }));
  }

  return stepOrder.map((id, index) => {
    if (latestIndex >= index) {
      if (isRunning && index === latestIndex && id !== 'done') {
        return { id, status: 'active' };
      }
      return { id, status: 'done' };
    }
    if (isRunning && index === latestIndex + 1) {
      return { id, status: 'active' };
    }
    return { id, status: 'pending' };
  });
}

function ProgressSteps({ steps, phase, t }) {
  return (
    <ol className="grid gap-2 sm:grid-cols-2">
      {steps.map(({ id, status }) => (
        <li
          key={id}
          className={cn(
            'flex items-center gap-2.5 rounded-lg border px-3 py-2 text-sm transition-colors',
            status === 'active' && 'border-primary/40 bg-primary/5 text-foreground',
            status === 'done' && 'border-border/80 bg-muted/30 text-muted-foreground',
            status === 'pending' && 'border-border/60 bg-background text-muted-foreground/70',
          )}
        >
          {status === 'done' && <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />}
          {status === 'active' && <Loader2 className="h-4 w-4 shrink-0 animate-spin text-primary" />}
          {status === 'pending' && <Circle className="h-4 w-4 shrink-0 opacity-40" />}
          <span className="leading-snug">
            {t(`panoramaWeaver.progress.${phase}.${id}`, { defaultValue: id })}
          </span>
        </li>
      ))}
    </ol>
  );
}

export default function WorkflowStreamPanel({
  visible,
  isRunning,
  open,
  onOpenChange,
  logs,
  phase = 'images',
  title,
  subtitle,
}) {
  const { t } = useTranslation();
  const logEndRef = useRef(null);

  const stepOrder = phase === 'video' ? VIDEO_STEP_ORDER : IMAGE_STEP_ORDER;
  const steps = useMemo(
    () => buildStepStates(stepOrder, logs, isRunning),
    [stepOrder, logs, isRunning],
  );

  useEffect(() => {
    if (open && logEndRef.current) {
      logEndRef.current.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
  }, [open, logs.length]);

  if (!visible) return null;

  return (
    <>
      <div className="fixed bottom-6 right-6 z-40 flex flex-col items-end gap-2">
        {isRunning && (
          <p className="rounded-full border border-border/80 bg-background/95 px-3 py-1.5 text-xs text-muted-foreground shadow-sm backdrop-blur-sm">
            {t('panoramaWeaver.progressHint')}
          </p>
        )}
        <Button
          type="button"
          size="lg"
          className={cn(
            'relative h-14 w-14 rounded-full shadow-lg',
            isRunning && 'ring-2 ring-primary/30 ring-offset-2 ring-offset-background',
          )}
          aria-label={t('panoramaWeaver.openProgress')}
          onClick={() => onOpenChange(true)}
        >
          {isRunning && (
            <span className="absolute inset-0 animate-ping rounded-full bg-primary/20" aria-hidden />
          )}
          <ScrollText className="relative h-5 w-5" />
          {logs.length > 0 && (
            <Badge
              variant="secondary"
              className="absolute -right-1 -top-1 h-5 min-w-5 justify-center rounded-full px-1 text-[10px]"
            >
              {logs.length}
            </Badge>
          )}
        </Button>
      </div>

      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="flex max-h-[min(88vh,720px)] max-w-2xl flex-col gap-0 overflow-hidden p-0">
          <DialogHeader className="space-y-3 border-b border-border px-6 py-5">
            <div className="flex items-start justify-between gap-3 pr-8">
              <div className="space-y-1">
                <DialogTitle className="font-serif text-xl">
                  {title || t('panoramaWeaver.progressTitle')}
                </DialogTitle>
                <DialogDescription>
                  {subtitle || (isRunning
                    ? t('panoramaWeaver.progressRunning')
                    : t('panoramaWeaver.progressDone'))}
                </DialogDescription>
              </div>
              {isRunning ? (
                <Badge variant="default" className="shrink-0 gap-1">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  {t('panoramaWeaver.progressActive')}
                </Badge>
              ) : (
                <Badge variant="secondary" className="shrink-0 gap-1">
                  <CheckCircle2 className="h-3 w-3" />
                  {t('panoramaWeaver.progressFinished')}
                </Badge>
              )}
            </div>
            <ProgressSteps steps={steps} phase={phase} t={t} />
          </DialogHeader>

          <div className="min-h-0 flex-1 overflow-y-auto px-6 py-4">
            {logs.length === 0 ? (
              <p className="py-8 text-center text-sm text-muted-foreground">
                {t('panoramaWeaver.progressEmpty')}
              </p>
            ) : (
              <AgentLogViewer logs={logs} />
            )}
            <div ref={logEndRef} />
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
