import { useTranslation } from 'react-i18next';
import { CheckCircle2, Code2, HelpCircle, Info, MessageSquare } from 'lucide-react';

import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Badge } from '@/components/ui/badge';

const EVENT_META = {
  function_call: { variant: 'info', icon: Code2 },
  function_response: { variant: 'success', icon: CheckCircle2 },
  text_response: { variant: 'default', icon: MessageSquare },
  log: { variant: 'secondary', icon: Info },
};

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
          summaryText = t('logs.log', { text: data });
          detailContent = String(data);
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
