import { expect, it } from 'vitest';
import { directionStats, patternPeriods, successors } from '../src/utils/rotationPatterns';
import {
  comparisonSeries,
  rangeStart,
  rotationPeriods,
  type Snapshot,
} from '../src/utils/rotation';

const data: Snapshot = {
  codes: ['a', 'b'],
  names: ['电子', '银行'],
  days: {
    '2025-01-06': [
      [0.04, 3e8],
      [-0.01, 7e8],
    ],
    '2024-12-30': [
      [0.1, 1e8],
      [0.01, -3e8],
    ],
    '2024-12-31': [
      [-0.1, -2e8],
      [0, 2e8],
    ],
    '2025-01-02': [
      [0.02, 5e8],
      [-0.03, 0],
    ],
  },
};

it('uses seven inclusive calendar days and clamps month-end presets', () => {
  expect(rangeStart('2026-01-03', 0)).toBe('2025-12-28');
  expect(rangeStart('2024-03-31', 1)).toBe('2024-02-29');
  expect(rangeStart('2024-02-29', 12)).toBe('2023-02-28');
});

it('counts only observed next periods, resetting runs on a flat close', () => {
  expect(directionStats([1, 2, 0, -1, -2, 1, -1])).toMatchObject({
    run: -1,
    longestUp: 2,
    longestDown: 2,
    up: 3,
    down: 3,
    afterUp: { hits: 1, total: 3 },
    afterDown: { hits: 1, total: 2 },
  });
  expect(directionStats([1]).afterUp.total).toBe(0);
});

it('excludes partial months and observations outside the selected range', () => {
  const sample = { ...data, days: { ...data.days, '2025-02-03': data.days['2025-01-06'] } };
  expect(patternPeriods(sample, ['2025-01-02', '2025-01-06'], 'month').map((p) => p.key)).toEqual([
    '2025-01',
  ]);
  expect(patternPeriods(sample, ['2025-01-06'], 'month')).toEqual([]);
  expect(patternPeriods(sample, ['2025-01-06'], 'day')).toHaveLength(1);
});

it('counts positive new entrants after leadership, not retained peers or negative returns', () => {
  const periods = rotationPeriods(data, 'day', 'change');
  expect(successors(periods, 'b')).toEqual({ total: 1, retained: 0, top: [] });
  expect(successors(periods, 'a')).toEqual({ total: 2, retained: 1, top: [] });
  const snapshot: Snapshot = {
    ...data,
    days: {
      '2025-01-01': [
        [0.01, 0],
        [-0.01, 0],
      ],
      '2025-01-02': [
        [0.01, 0],
        [0.02, 0],
      ],
      '2025-01-03': [
        [0, 0],
        [0.03, 0],
      ],
    },
  };
  expect(successors(rotationPeriods(snapshot, 'day', 'change'), 'a')).toEqual({
    total: 2,
    retained: 1,
    top: [['b', 1]],
  });
});

it('compares multiple industries on a common date range without carrying older values', () => {
  const dates = ['2024-12-31', '2025-01-02'];
  const change = comparisonSeries(data, dates, ['b', 'a'], 'change');
  expect(change.map((row) => row.name)).toEqual(['银行', '电子']);
  expect(change[0].values[1]).toBeCloseTo(-3);
  expect(change[1].values[1]).toBeCloseTo(-8.2);
  expect(comparisonSeries(data, dates, ['a', 'b'], 'net').map((row) => row.values)).toEqual([
    [-2, 3],
    [2, 2],
  ]);
});

it('ranks trading days in chronological order and tracks movement by industry', () => {
  const periods = rotationPeriods(data, 'day', 'change');
  expect(periods.map((p) => p.rows[0].code)).toEqual(['a', 'b', 'a', 'a']);
  expect(periods.map((p) => p.rows[0].move)).toEqual([null, 1, 1, 0]);
});

it('compounds across a year boundary within a Monday-based trading week', () => {
  const weeks = rotationPeriods(data, 'week', 'change');
  expect(weeks.map((p) => p.count)).toEqual([3, 1]);
  expect(weeks[0].rows[0].change).toBeCloseTo(0.98);
  expect(weeks[0].end).toEqual('2025-01-02');
});

it('sums net flows in hundred million yuan by calendar month and breaks ties by code', () => {
  const months = rotationPeriods(data, 'month', 'net');
  expect(months.map((p) => p.key)).toEqual(['2024-12', '2025-01']);
  expect(months[0].rows[0]).toMatchObject({ code: 'a', net: -1 });
  expect(months[0].rows[0].change).toBeCloseTo(-1);
  expect(months[1].rows.map((r) => r.net)).toEqual([8, 7]);
});
