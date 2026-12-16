import { expect, it } from 'vitest';
import { rotationPeriods, type Snapshot } from '../src/utils/rotation';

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
