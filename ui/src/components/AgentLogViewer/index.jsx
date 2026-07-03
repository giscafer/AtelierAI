import { useTranslation } from 'react-i18next';
import { CheckCircle2, Code2, HelpCircle, ImageIcon, Info, MessageSquare, AlertCircle } from 'lucide-react';

import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Badge } from '@/components/ui/badge';

const EVENT_META = {
  function_call: { variant: 'info', icon: Code2 },
  function_response: { variant: 'success', icon: CheckCircle2 },
  text_response: { variant: 'default', icon: MessageSquare },
  log: { variant: 'secondary', icon: Info },
  artifact: { variant: 'info', icon: ImageIcon },
  error: { variant: 'outline', icon: AlertCircle },
  fabric_weaver_images_complete: { variant: 'success', icon: CheckCircle2 },
  fabric_weaver_pattern_variations_complete: { variant: 'success', icon: CheckCircle2 },
  fabric_weaver_garment_cad_complete: { variant: 'success', icon: CheckCircle2 },
  fabric_weaver_try_on_complete: { variant: 'success', icon: CheckCircle2 },
  fabric_weaver_video_complete: { variant: 'success', icon: CheckCircle2 },
  done: { variant: 'outline', icon: CheckCircle2 },
};

function sanitizePayload(data) {
  if (!data || typeof data !== 'object') return data;
  const { content, ...rest } = data;
  if (content) {
    return { ...rest, content: `[${Math.round(String(content).length / 1024)} KB omitted]` };
  }
  return rest;
}

export default function AgentLogViewer({ logs }) {
  const { t } = useTranslation();

  return (
    <Accordion type="multiple" className="w-full">
      {logs.map((log, index) => {
        const { event, data } = log;
        const meta = EVENT_META[event] || { variant: 'outline', icon: HelpCircle };
        const Icon = meta.icon;

        let summaryText = '';
        let detailContent = '';

        if (event === 'function_call') {
          summaryText = t('logs.calling', { name: data.function_name });
          detailContent = JSON.stringify(data.arguments, null, 2);
        } else if (event === 'function_response') {
          summaryText = t('logs.responseFrom', { name: data.function_name });
          detailContent = JSON.stringify(data.response, null, 2);
        } else if (event === 'text_response') {
          summaryText = t('logs.says', { author: data.author, text: data.text });
          detailContent = data.text;
        } else if (event === 'log') {
          const message = typeof data === 'string' ? data : data?.message || JSON.stringify(data);
          summaryText = message;
          detailContent = typeof data === 'object' ? JSON.stringify(sanitizePayload(data), null, 2) : String(data);
        } else if (event === 'artifact') {
          summaryText = t('logs.artifactGenerated', {
            name: data.filename || data.section_name || 'media',
          });
          detailContent = JSON.stringify(sanitizePayload(data), null, 2);
        } else if (event === 'error') {
          summaryText = typeof data === 'string' ? data : data.message || t('logs.error');
          detailContent = typeof data === 'object' ? JSON.stringify(data, null, 2) : String(data);
        } else if (
          event === 'fabric_weaver_images_complete'
          || event === 'fabric_weaver_pattern_variations_complete'
          || event === 'fabric_weaver_garment_cad_complete'
          || event === 'fabric_weaver_try_on_complete'
          || event === 'fabric_weaver_video_complete'
        ) {
          summaryText = t('logs.complete');
          detailContent = JSON.stringify(sanitizePayload(data), null, 2);
        } else if (event === 'done') {
          summaryText = t('logs.done');
          detailContent = JSON.stringify(sanitizePayload(data), null, 2);
        } else {
          summaryText = t('logs.event', { name: event });
          detailContent = JSON.stringify(data, null, 2);
        }

        return (
          <AccordionItem key={index} value={`log-${index}`}>
            <AccordionTrigger className="hover:no-underline">
              <div className="flex flex-wrap items-center gap-2 text-left">
                <Icon className="h-4 w-4 shrink-0 text-muted-foreground" />
                <Badge variant={meta.variant}>{event}</Badge>
                <span className="text-sm font-medium">{summaryText}</span>
              </div>
            </AccordionTrigger>
            <AccordionContent>
              <pre className="overflow-x-auto rounded-md bg-muted/50 p-3 text-xs text-muted-foreground whitespace-pre-wrap font-mono">
                {detailContent}
              </pre>
            </AccordionContent>
          </AccordionItem>
        );
      })}
    </Accordion>
  );
}
