/** Which groups, layers and feature types are shown. Each can be switched independently. */
import { useCallback, useState } from 'react';
import type { LayerGroupId } from '../core/types';

const DEFAULT_GROUPS: LayerGroupId[] = ['master', 'districts', 'roads', 'educational', 'healthcare', 'public', 'transport'];

export interface LayerVisibility {
  groups: Set<string>;
  hiddenLayers: Set<string>;
  hiddenTypes: Set<string>;
  toggleGroup: (id: string) => void;
  setGroup: (id: string, on: boolean) => void;
  toggleLayer: (id: string) => void;
  toggleType: (featureType: string) => void;
  showOnly: (ids: string[]) => void;
  isLayerVisible: (layerId: string, group: string) => boolean;
}

const toggle = (set: Set<string>, key: string) => {
  const next = new Set(set);
  if (next.has(key)) next.delete(key);
  else next.add(key);
  return next;
};

export function useLayerVisibility(): LayerVisibility {
  const [groups, setGroups] = useState<Set<string>>(() => new Set(DEFAULT_GROUPS));
  const [hiddenLayers, setHiddenLayers] = useState<Set<string>>(() => new Set());
  const [hiddenTypes, setHiddenTypes] = useState<Set<string>>(() => new Set());

  const toggleGroup = useCallback((id: string) => setGroups((g) => toggle(g, id)), []);
  const setGroup = useCallback((id: string, on: boolean) => setGroups((g) => {
    const next = new Set(g);
    if (on) next.add(id);
    else next.delete(id);
    return next;
  }), []);
  const toggleLayer = useCallback((id: string) => setHiddenLayers((h) => toggle(h, id)), []);
  const toggleType = useCallback((t: string) => setHiddenTypes((h) => toggle(h, t)), []);
  const showOnly = useCallback((ids: string[]) => setGroups(new Set(['master', ...ids])), []);
  const isLayerVisible = useCallback(
    (layerId: string, group: string) => (groups.has(group) || layerId.startsWith('imported:')) && !hiddenLayers.has(layerId),
    [groups, hiddenLayers],
  );

  return { groups, hiddenLayers, hiddenTypes, toggleGroup, setGroup, toggleLayer, toggleType, showOnly, isLayerVisible };
}
