import { expect, it } from 'vitest';
import { analyze, parseBars } from '../src/utils/strategy';

const base = { date: '2026-12-11', low: 100, high: 110, close: 106, volume: 100 };
const prior = [...Array(19).fill(base), { ...base, close: 101 }];

it('requires a rebound above support even with shrinking volume', () => {
  const today = { ...base, close: 103, volume: 80 };
  expect(analyze([...prior, today], 20).signal).toBe('左侧候选');
  expect(analyze([...prior, { ...today, close: 101 }], 20).signal).toBe('观望');
});

it('requires a close above prior highs, ignores future bars and excludes today from volume baseline', () => {
  const today = { ...base, high: 115, close: 111, volume: 150 };
  expect(analyze([...prior, today, { ...base, high: 200 }], 20).signal).toBe('右侧候选');
  expect(analyze([...prior, { ...today, close: 110 }], 20).signal).toBe('观望');
  expect(analyze([...prior, { ...today, volume: 149 }], 20).signal).toBe('观望');
});

it('includes unfinished Shanghai sessions without treating partial volume as contraction', () => {
  const row = ['2026-12-11', '102', '103', '104', '100', '500'];
  const after = new Date('2026-12-11T15:05:00+08:00');
  const [live] = parseBars([row], new Date('2026-12-11T14:59:00+08:00'));
  expect(live.provisional).toBe(true);
  expect(analyze([...prior, { ...live, volume: 50 }], 20).left[2].pass).toBeNull();
  expect(parseBars([row], after)[0].provisional).toBe(false);
  expect(parseBars([row, row], after)).toHaveLength(0);
});

it('adds or updates today once using the quote timestamp, but ignores stale quotes', () => {
  const now = new Date('2026-12-14T11:40:22+08:00');
  const quote = Object.assign([], {
    3: '108',
    6: '200',
    30: '20261214114018',
    33: '109',
    34: '100',
  });
  const row = ['2026-12-14', '102', '103', '104', '100', '150'];
  for (const rows of [[], [row]]) {
    expect(parseBars(rows, now, quote)).toMatchObject([
      { date: '2026-12-14', time: '11:40:18', close: 108, volume: 200, provisional: true },
    ]);
  }
  expect(parseBars([[...row.slice(0, 5), '250']], now, quote)[0].close).toBe(103);
  expect(parseBars([], new Date('2026-12-15T10:00:00+08:00'), quote)).toEqual([]);
});
