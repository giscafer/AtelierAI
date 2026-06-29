import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Coins } from 'lucide-react';

import { Button } from '@/components/ui/button.jsx';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog.jsx';

export default function InsufficientCreditsDialog({ open, onOpenChange, message, contactEmail }) {
  const { t } = useTranslation();

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-destructive/10 text-destructive">
              <Coins className="h-5 w-5" />
            </span>
            <div className="space-y-1 text-left">
              <DialogTitle className="font-serif">{t('billing.insufficientCredits.title')}</DialogTitle>
              <DialogDescription>{message || t('billing.insufficientCredits.description')}</DialogDescription>
            </div>
          </div>
        </DialogHeader>

        {contactEmail && (
          <p className="text-sm text-muted-foreground">
            {t('billing.insufficientCredits.contactHint', { email: contactEmail })}
          </p>
        )}

        <DialogFooter className="gap-2 sm:gap-0">
          <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
            {t('common.close')}
          </Button>
          <Button type="button" asChild>
            <Link to="/account" onClick={() => onOpenChange(false)}>
              {t('billing.insufficientCredits.viewAccount')}
            </Link>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
