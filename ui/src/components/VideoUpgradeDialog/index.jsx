import { Link } from 'react-router';
import { useTranslation } from 'react-i18next';
import { Film, Sparkles } from 'lucide-react';

import { Button } from '@/components/ui/button.jsx';
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog.jsx';
import { planDescription, planLabel } from '@/lib/billingLabels.js';

function planPriceLabel(plan, t) {
  if (!plan) return '';
  if (plan.price_usd_monthly == null) return t('account.priceCustom');
  if (plan.price_usd_monthly === 0) return t('account.priceFree');
  return t('account.pricePerMonth', { price: plan.price_usd_monthly });
}

export default function VideoUpgradeDialog({
  open,
  onOpenChange,
  currentPlan,
  upgradePlan,
  contactEmail,
}) {
  const { t } = useTranslation();

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <Film className="h-5 w-5" />
            </span>
            <div className="space-y-1 text-left">
              <DialogTitle className="font-serif">{t('billing.videoUpgrade.title')}</DialogTitle>
              <DialogDescription>{t('billing.videoUpgrade.description')}</DialogDescription>
            </div>
          </div>
        </DialogHeader>

        <div className="space-y-3 text-sm">
          {currentPlan && (
            <p className="rounded-lg bg-secondary/40 px-3 py-2 text-muted-foreground">
              {t('billing.videoUpgrade.currentPlan', {
                plan: planLabel(currentPlan.plan_id, t),
              })}
            </p>
          )}

          {upgradePlan && (
            <div className="rounded-xl border border-primary/30 bg-primary/5 px-4 py-3">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-primary" />
                <span className="font-medium">{t('billing.videoUpgrade.recommendedPlan')}</span>
              </div>
              <p className="mt-2 font-serif text-lg">{planLabel(upgradePlan.plan_id, t)}</p>
              {planDescription(upgradePlan.plan_id, t) && (
                <p className="mt-1 text-xs text-muted-foreground">
                  {planDescription(upgradePlan.plan_id, t)}
                </p>
              )}
              <p className="mt-2 text-xs text-muted-foreground">
                {t('billing.videoUpgrade.recommendedHint', {
                  videos: upgradePlan.max_video_per_month,
                  credits: upgradePlan.monthly_credits,
                  price: planPriceLabel(upgradePlan, t),
                })}
              </p>
            </div>
          )}

          <p className="text-xs text-muted-foreground">
            {t('billing.videoUpgrade.contactHint', {
              email: contactEmail || t('account.priceCustom'),
            })}
          </p>
        </div>

        <DialogFooter className="gap-2 sm:gap-0">
          <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
            {t('billing.videoUpgrade.later')}
          </Button>
          <Button type="button" asChild>
            <Link to="/account" onClick={() => onOpenChange(false)}>
              {t('billing.videoUpgrade.viewPlans')}
            </Link>
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
