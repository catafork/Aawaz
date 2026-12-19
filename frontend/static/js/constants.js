export const CATEGORY_ORDER = [
  'road_damage',
  'waste',
  'drainage',
  'road_safety',
  'street_lighting',
  'water_supply',
  'public_infrastructure',
  'other',
];

export const CATEGORY_META = {
  road_damage: { label: 'Road Damage & Potholes', labelNe: 'सडक क्षति र खाल्डो', icon: '🛣️' },
  waste: { label: 'Waste Management', labelNe: 'फोहोरमैला व्यवस्थापन', icon: '🗑️' },
  drainage: { label: 'Blocked Drainage & Flooding', labelNe: 'ढल निकास र डुबान', icon: '🌊' },
  road_safety: { label: 'Road Safety Hazards', labelNe: 'सडक सुरक्षा जोखिम', icon: '⚠️' },
  street_lighting: { label: 'Street Lighting', labelNe: 'स्ट्रिट लाइट', icon: '💡' },
  water_supply: { label: 'Water Supply', labelNe: 'खानेपानी आपूर्ति', icon: '🚰' },
  public_infrastructure: { label: 'Public Infrastructure', labelNe: 'सार्वजनिक पूर्वाधार', icon: '🏛️' },
  other: { label: 'Other Civic Issue', labelNe: 'अन्य नागरिक समस्या', icon: '📋' },
};

export function categoryLabel(key) {
  return CATEGORY_META[key]?.label ?? 'Civic issue';
}

export const STATUS_LABELS = {
  submitted: 'Submitted',
  under_review: 'Under review',
  in_progress: 'In progress',
  resolved: 'Resolved',
  rejected: 'Rejected',
  duplicate: 'Duplicate',
};

export const STATUS_HELP = {
  submitted: 'Received by Aawaz and routed to the suggested department. Waiting for the municipality to review it.',
  under_review: 'The municipality has seen the report and is checking it.',
  in_progress: 'The responsible department has started work.',
  resolved: 'The municipality marked this as fixed. Citizens can confirm or dispute the fix.',
  rejected: 'The municipality decided this report will not be acted on. The reason is recorded in the timeline.',
  duplicate: 'An officer confirmed this is the same incident as another report.',
};

export const SEVERITY_LABELS = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  critical: 'Critical',
};

export const VERIFICATION_LABELS = {
  confirm: 'Still there',
  resolved: 'Fixed',
  disputed: 'Not fixed',
  duplicate: 'Duplicate',
};

export const MUNICIPALITY_TYPES = {
  metropolitan: 'Metropolitan City',
  sub_metropolitan: 'Sub-Metropolitan City',
  municipality: 'Municipality',
  rural_municipality: 'Rural Municipality',
};

export const OPEN_STATUSES = ['submitted', 'under_review', 'in_progress'];

export const STATUS_TRANSITIONS = {
  submitted: ['under_review', 'in_progress', 'resolved', 'rejected', 'duplicate'],
  under_review: ['in_progress', 'resolved', 'rejected', 'duplicate'],
  in_progress: ['resolved', 'rejected', 'duplicate'],
  resolved: ['in_progress'],
  rejected: ['under_review'],
  duplicate: ['under_review'],
};

export const TRANSITION_LABELS = {
  submitted: 'Reopen as submitted',
  under_review: 'Take under review',
  in_progress: 'Start work (in progress)',
  resolved: 'Mark as resolved',
  rejected: 'Reject report',
  duplicate: 'Mark as duplicate',
};

export function formatDate(iso) {
  return new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
}

export function formatDateTime(iso) {
  return new Date(iso).toLocaleString('en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function timeAgo(iso, now = Date.now()) {
  const diff = Math.max(0, now - Date.parse(iso));
  const mins = Math.floor(diff / 60_000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} day${days === 1 ? '' : 's'} ago`;
  return formatDate(iso);
}

export function formatHours(hours) {
  if (hours == null) return '—';
  if (hours < 24) return `${hours.toFixed(1)} h`;
  return `${(hours / 24).toFixed(1)} days`;
}

export function wardIdFor(municipalityId, wardNumber) {
  return municipalityId * 1000 + wardNumber;
}

export function clientId() {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return crypto.randomUUID();
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === 'x' ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export function initials(name) {
  return (name || 'U')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => (p[0] || '').toUpperCase())
    .join('');
}

export function esc(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
