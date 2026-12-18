import { useSession } from '@/auth/useAuth';
import { useUserSummary } from '@/data/live';
import { actorLabel } from '@/lib/labels';

/**
 * A user's name and employee ID, looked up once per user and cached. Shows "You" for the
 * signed-in user, "System" when there is no user, and the short ID while loading, in demo mode
 * or when the lookup fails.
 */
export function PersonName({ id, detailed = false }: { id: string | null | undefined; detailed?: boolean }) {
  const { user } = useSession();
  const lookup = useUserSummary(id && id !== user.id ? id : null);
  const fallback = actorLabel(id, user.id);
  const person = lookup.data;
  if (!person) return <>{fallback}</>;
  const title = [person.role.name, person.department?.name].filter(Boolean).join(' · ');
  return (
    <span title={title}>
      {person.full_name} ({person.employee_id}){detailed && title ? ` · ${title}` : ''}
    </span>
  );
}

/** Contact details for a user, when the server includes them for the signed-in administrator. */
export function PersonContact({ id }: { id: string | null | undefined }) {
  const { user } = useSession();
  const lookup = useUserSummary(id && id !== user.id ? id : null);
  const person = lookup.data;
  if (!person) return <>—</>;
  const parts = [person.phone_number, person.email].filter(Boolean);
  if (!parts.length) return <span className="text-slate-500">Not shared outside the person’s department</span>;
  return (
    <span className="flex flex-col">
      {person.phone_number ? (
        <a href={`tel:${person.phone_number}`} className="text-brand-700 hover:underline">
          {person.phone_number}
        </a>
      ) : null}
      {person.email ? (
        <a href={`mailto:${person.email}`} className="text-brand-700 hover:underline">
          {person.email}
        </a>
      ) : null}
    </span>
  );
}
