import type { ReactNode } from 'react';

export default function Trend({ delta, children }: { delta?: number | null; children: ReactNode }) {
  const direction =
    delta == null || !Number.isFinite(delta)
      ? 'unknown'
      : delta > 0
        ? 'up'
        : delta < 0
          ? 'down'
          : 'flat';
  const marker = { up: '↑', down: '↓', flat: '=', unknown: '' }[direction];
  return (
    <span className={`st-trend st-${direction}`}>
      {marker}
      {children}
    </span>
  );
}
