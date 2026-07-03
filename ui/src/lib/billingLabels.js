const WORKFLOW_LABEL_KEYS = {
  marketing: 'account.workflowLabels.designStudio',
  start_design: 'account.workflowLabels.designStudio',
  fabric_weaver: 'account.workflowLabels.panoramaWeaver',
  lace_visual: 'account.workflowLabels.panoramaWeaver',
  garment_three_view: 'account.workflowLabels.garmentThreeView',
  library: 'account.workflowLabels.library',
  library_video: 'account.workflowLabels.video',
};

const CREDIT_ESTIMATE_LABEL_KEYS = {
  start_design: 'account.creditEstimateLabels.start_design',
  'fabric_weaver:images': 'account.creditEstimateLabels.fabric_weaver_images',
  'fabric_weaver:try_on': 'account.creditEstimateLabels.fabric_weaver_try_on',
  'fabric_weaver:try_on_from_fabric': 'account.creditEstimateLabels.fabric_weaver_try_on_from_fabric',
  'fabric_weaver:pattern_variations': 'account.creditEstimateLabels.fabric_weaver_pattern_variations',
  'fabric_weaver:garment_cad': 'account.creditEstimateLabels.fabric_weaver_garment_cad',
  garment_three_view: 'account.creditEstimateLabels.garment_three_view',
  video: 'account.creditEstimateLabels.video',
};

const PLAN_NAME_KEYS = {
  free: 'account.planNameFree',
  studio: 'account.planNameStudio',
  team: 'account.planNameTeam',
  enterprise: 'account.planNameEnterprise',
};

const PLAN_DESCRIPTION_KEYS = {
  free: 'account.planDescFree',
  studio: 'account.planDescStudio',
  team: 'account.planDescTeam',
  enterprise: 'account.planDescEnterprise',
};

function normalizePlanId(planId) {
  return String(planId || '').trim().toLowerCase();
}

export function workflowCountLabel(workflow, t) {
  const key = WORKFLOW_LABEL_KEYS[workflow];
  return key ? t(key) : workflow;
}

export function creditEstimateLabel(estimateId, t) {
  const key = CREDIT_ESTIMATE_LABEL_KEYS[estimateId];
  return key ? t(key) : estimateId;
}

export function creditActivityLabel(item, t) {
  const { reason, label_key: labelKey } = item;
  if (reason === 'usage_charge' && labelKey) {
    return creditEstimateLabel(labelKey, t);
  }
  if (reason === 'usage_refund' && labelKey) {
    return t('account.creditActivity.refundWorkflow', {
      workflow: creditEstimateLabel(labelKey, t),
    });
  }
  return t(`account.txReason.${reason}`, { defaultValue: reason });
}

export function planLabel(planId, t) {
  const id = normalizePlanId(planId);
  const key = PLAN_NAME_KEYS[id];
  if (!key) return planId || '—';
  return t(key);
}

export function planDescription(planId, t) {
  const id = normalizePlanId(planId);
  const key = PLAN_DESCRIPTION_KEYS[id];
  return key ? t(key) : '';
}

/** Credits included per billing period (or signup-only for free). */
export function planPeriodCreditsLabel(plan, t, { signupCredits = 0 } = {}) {
  if (!plan) return '';

  const id = normalizePlanId(plan.plan_id);
  const monthlyCredits = Number(plan.monthly_credits) || 0;

  if (id === 'free') {
    if (signupCredits > 0) {
      return t('account.monthlyCreditsSignupValue', { credits: signupCredits });
    }
    return t('account.monthlyCreditsSignupOnly');
  }

  if (id === 'enterprise' && monthlyCredits <= 0) {
    return t('account.monthlyCreditsCustom');
  }

  if (monthlyCredits > 0) {
    return t('account.monthlyCreditsValue', { credits: monthlyCredits });
  }

  return '';
}
