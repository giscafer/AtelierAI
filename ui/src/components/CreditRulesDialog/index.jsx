import { useTranslation } from 'react-i18next';
import { Info } from 'lucide-react';

import { Button } from '@/components/ui/button.jsx';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog.jsx';
import { creditEstimateLabel } from '@/lib/billingLabels.js';

export default function CreditRulesDialog({ open, onOpenChange, creditCatalog }) {
  const { t } = useTranslation();

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle className="font-serif">{t('account.creditRulesTitle')}</DialogTitle>
          <DialogDescription>{t('account.creditEstimatesHint')}</DialogDescription>
        </DialogHeader>
        <ul className="space-y-1 text-sm">
          {creditCatalog.map((item) => (
            <li
              key={item.id}
              className="flex items-start justify-between gap-3 rounded-md bg-secondary/30 px-3 py-2"
            >
              <span className="text-muted-foreground">{creditEstimateLabel(item.id, t)}</span>
              <span className="shrink-0 font-medium tabular-nums text-destructive">
                {t('account.creditEstimatesCharge', { credits: item.credits })}
              </span>
            </li>
          ))}
        </ul>
        <p className="text-xs text-muted-foreground">{t('account.creditEstimatesVideoNote')}</p>
      </DialogContent>
    </Dialog>
  );
}

export function CreditRulesTrigger({ onClick }) {
  const { t } = useTranslation();
  return (
    <Button type="button" variant="outline" size="sm" className="gap-1.5" onClick={onClick}>
      <Info className="h-3.5 w-3.5" />
      {t('account.creditRulesTitle')}
    </Button>
  );
}
