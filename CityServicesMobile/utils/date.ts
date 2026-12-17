const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function getGreeting(date: Date = new Date()): string {
  const hour = date.getHours();
  if (hour < 12) return 'Good Morning';
  if (hour < 17) return 'Good Afternoon';
  return 'Good Evening';
}

const startOfDay = (date: Date) =>
  new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();

/** Short, glanceable timestamp: "Just now", "35 min ago", "2 h ago", "Yesterday", "12 Dec". */
export function formatRelativeTime(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const minutes = Math.floor((now.getTime() - date.getTime()) / 60_000);

  if (minutes < 1) return 'Just now';
  if (minutes < 60) return `${minutes} min ago`;

  const isToday = startOfDay(date) === startOfDay(now);
  if (isToday) return `${Math.floor(minutes / 60)} h ago`;

  const dayDiff = Math.round((startOfDay(now) - startOfDay(date)) / 86_400_000);
  if (dayDiff === 1) return 'Yesterday';

  const label = `${date.getDate()} ${MONTHS[date.getMonth()]}`;
  return date.getFullYear() === now.getFullYear() ? label : `${label} ${date.getFullYear()}`;
}

const pad = (value: number) => String(value).padStart(2, '0');

export const formatClock = (iso: string): string => {
  const date = new Date(iso);
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
};

/** "Today", "Tomorrow", "Yesterday" or "Thu 19 Dec". */
export function formatDayLabel(iso: string, now: Date = new Date()): string {
  const date = new Date(iso);
  const diff = Math.round((startOfDay(date) - startOfDay(now)) / 86_400_000);
  if (diff === 0) return 'Today';
  if (diff === 1) return 'Tomorrow';
  if (diff === -1) return 'Yesterday';
  const weekday = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][date.getDay()];
  return `${weekday} ${date.getDate()} ${MONTHS[date.getMonth()]}`;
}

/** "Today, 21:00" */
export const formatDateTime = (iso: string, now: Date = new Date()): string =>
  `${formatDayLabel(iso, now)}, ${formatClock(iso)}`;

/** "Today 21:00 – Tomorrow 06:30", or "Today 09:00 – 12:00" within a day. */
export function formatTimeRange(startIso: string, endIso: string, now: Date = new Date()): string {
  const sameDay = startOfDay(new Date(startIso)) === startOfDay(new Date(endIso));
  return sameDay
    ? `${formatDayLabel(startIso, now)} ${formatClock(startIso)} – ${formatClock(endIso)}`
    : `${formatDayLabel(startIso, now)} ${formatClock(startIso)} – ${formatDayLabel(endIso, now)} ${formatClock(endIso)}`;
}

export interface DueInfo {
  label: string;
  overdue: boolean;
}

/** Due-date wording for open work; completed work should not use this. */
export function describeDue(iso: string, now: Date = new Date()): DueInfo {
  const overdue = new Date(iso).getTime() < now.getTime();
  return { label: `${overdue ? 'Overdue since' : 'Due'} ${formatDateTime(iso, now)}`, overdue };
}
