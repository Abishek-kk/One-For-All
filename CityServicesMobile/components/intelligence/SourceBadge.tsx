import { Badge } from '@/components/ui';
import { sourceAppearance } from '@/constants/intelligence';
import type { ResultSource } from '@/types/intelligence';

/** Marks a result as AI-generated (Gemini) or rule-based (deterministic). */
export function SourceBadge({ source }: { source: ResultSource | 'SIMULATED' }) {
  const appearance = sourceAppearance[source];
  return (
    <Badge
      label={appearance.label}
      color={appearance.color}
      background={appearance.subtleColor}
      dot={false}
    />
  );
}
