/** Endpoints the console needs that the Urban ATC server does not offer yet. Shown on the pages
 * that need them, so a missing feature is never presented as working. */
export const PLAN_DECISION_ENDPOINTS = [
  'POST /action-plans/{id}/approve (record approver and time, make the plan available for tasks)',
  'POST /action-plans/{id}/reject (mandatory reason)',
  'POST /action-plans/{id}/modify (edited actions, departments, schedule and instructions, with reason; new version submitted for approval)',
];
