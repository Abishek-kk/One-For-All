import type { Href } from 'expo-router';

import type { AppLink } from '@/types/dashboard';

/** Route for an in-app link carried by alerts, notifications and history. */
export function hrefForLink(link: AppLink): Href {
  switch (link.kind) {
    case 'task':
      return { pathname: '/task-details/[id]', params: { id: link.id } };
    case 'plan':
      return { pathname: '/action-plans/[id]', params: { id: link.id } };
    case 'verification':
      return { pathname: '/verification/[id]', params: { id: link.id } };
    case 'analysis':
      return { pathname: '/analysis/[id]', params: { id: link.id } };
    case 'history':
      return '/history';
  }
}

export const linkLabel: Record<AppLink['kind'], string> = {
  task: 'Open task',
  plan: 'Open action plan',
  verification: 'Open verification request',
  analysis: 'Open impact analysis',
  history: 'Open history',
};
