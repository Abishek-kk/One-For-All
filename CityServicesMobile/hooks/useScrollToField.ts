import { useCallback, useRef } from 'react';
import type { ScrollViewInstance } from 'react-native';

const SCROLL_MARGIN = 16;

/**
 * Remembers where form fields sit in a scroll view so a failed submit can scroll
 * to the first field with an error. Fields must be direct children of the scroll
 * content for their layout y to be correct.
 */
export function useScrollToField<Field extends string>() {
  const scrollRef = useRef<ScrollViewInstance>(null);
  const positions = useRef<Partial<Record<Field, number>>>({});

  const recordPosition = useCallback((fields: Field[], y: number) => {
    fields.forEach((field) => {
      positions.current[field] = y;
    });
  }, []);

  const scrollToFirst = useCallback((fields: readonly string[]) => {
    const offsets = fields
      .map((field) => positions.current[field as Field])
      .filter((y): y is number => typeof y === 'number');
    if (offsets.length === 0) return;
    scrollRef.current?.scrollTo({
      y: Math.max(0, Math.min(...offsets) - SCROLL_MARGIN),
      animated: true,
    });
  }, []);

  return { scrollRef, recordPosition, scrollToFirst };
}
