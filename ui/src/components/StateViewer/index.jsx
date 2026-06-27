import { useTranslation } from 'react-i18next';
import { Copy } from 'lucide-react';
import ReactMarkdown from 'react-markdown';

import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from '@/components/ui/accordion';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';

export default function StateViewer({ state }) {
  const { t } = useTranslation();

  const handleCopy = (value) => {
    navigator.clipboard.writeText(value);
  };

  return (
    <Accordion type="multiple" className="w-full">
      {Object.entries(state).map(([key, value], index) => (
        <AccordionItem key={index} value={`state-${index}`}>
          <AccordionTrigger className="hover:no-underline">
            <div className="flex flex-1 items-center gap-2 pr-2">
              <Badge variant="info">{t('logs.state')}</Badge>
              <span className="text-sm font-medium">{key}</span>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                className="ml-auto h-7 w-7 shrink-0"
                onClick={(e) => {
                  e.stopPropagation();
                  handleCopy(value);
                }}
              >
                <Copy className="h-3.5 w-3.5" />
              </Button>
            </div>
          </AccordionTrigger>
          <AccordionContent>
            <div className="prose prose-sm max-w-none text-muted-foreground dark:prose-invert">
              <ReactMarkdown>{value}</ReactMarkdown>
            </div>
          </AccordionContent>
        </AccordionItem>
      ))}
    </Accordion>
  );
}
