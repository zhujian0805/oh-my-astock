import type { ReactNode } from 'react';
import { trendDirection } from '../utils/formatters';

export default function Trend({ delta, children }: { delta?: number | null; children: ReactNode }) {
  const direction = trendDirection(delta);
  const marker = { up: '↑', down: '↓', flat: '=', unknown: '' }[direction];
  return (
    <span className={`st-trend st-${direction}`}>
      {marker}
      {children}
    </span>
  );
}
