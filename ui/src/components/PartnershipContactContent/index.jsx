import { useTranslation } from 'react-i18next';

import { SALES_CONTACT_EMAIL, TECH_CONTACT_EMAIL } from '@/config/site.js';

export default function PartnershipContactContent({ className = '' }) {
  const { t } = useTranslation();

  return (
    <div className={`space-y-4 text-sm ${className}`.trim()}>
      <div className="space-y-1">
        <p className="font-medium text-foreground">{t('landing.contactSalesLabel')}</p>
        <a href={`mailto:${SALES_CONTACT_EMAIL}`} className="text-primary hover:underline">
          {SALES_CONTACT_EMAIL}
        </a>
      </div>
      <div className="space-y-1">
        <p className="font-medium text-foreground">{t('landing.contactTechLabel')}</p>
        <a href={`mailto:${TECH_CONTACT_EMAIL}`} className="text-primary hover:underline">
          {TECH_CONTACT_EMAIL}
        </a>
      </div>
    </div>
  );
}
