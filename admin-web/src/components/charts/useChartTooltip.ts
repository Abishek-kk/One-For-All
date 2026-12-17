import { useCallback, useState, type FocusEvent, type MouseEvent, type ReactNode } from 'react';

export interface TooltipState {
  x: number;
  y: number;
  content: ReactNode;
}

/** Per-mark tooltip shown on hover and on keyboard focus, positioned in the chart's box. */
export function useChartTooltip() {
  const [tooltip, setTooltip] = useState<TooltipState | null>(null);
  const hide = useCallback(() => setTooltip(null), []);
  const bind = useCallback(
    (content: ReactNode) => ({
      tabIndex: 0,
      onMouseMove: (event: MouseEvent<HTMLElement>) => {
        const box = (event.currentTarget.closest('[data-chart]') as HTMLElement).getBoundingClientRect();
        setTooltip({ x: event.clientX - box.left, y: event.clientY - box.top, content });
      },
      onFocus: (event: FocusEvent<HTMLElement>) => {
        const box = (event.currentTarget.closest('[data-chart]') as HTMLElement).getBoundingClientRect();
        const mark = event.currentTarget.getBoundingClientRect();
        setTooltip({ x: mark.left - box.left + mark.width / 2, y: mark.top - box.top, content });
      },
      onMouseLeave: hide,
      onBlur: hide,
    }),
    [hide],
  );
  return { tooltip, bind };
}
