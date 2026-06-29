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
  garment_three_view: 'account.creditEstimateLabels.garment_three_view',
  video: 'account.creditEstimateLabels.video',
};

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
  if (!planId) return '—';
  return t(`account.planNames.${planId}`, { defaultValue: planId });
}
