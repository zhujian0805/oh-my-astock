import { expect, it } from 'vitest';
import { cmf, flowSum, parseFlows, snapshotFlow, volumeStats } from '../src/utils/volume';

it('uses only the two largest buckets and rejects inconsistent snapshots', () => {
  const data = {
    volume: '10000',
    r0: 100,
    r0_in: 70,
    r0_out: 30,
    r1: 60,
    r1_in: 20,
    r1_out: 40,
    r2: 30,
    r2_in: 5,
    r2_out: 25,
    r3: 10,
    r3_in: 5,
    r3_out: 5,
  };
  expect(snapshotFlow(data, 100)).toMatchObject({ main: 20, share: 10, medium: -20 });
  expect(snapshotFlow(data, 200)).toBeUndefined();
  expect(snapshotFlow({ ...data, r1_in: null }, 100)).toBeUndefined();
});

const bars = Array.from({ length: 21 }, (_, i) => ({
  date: `2026-11-${String(i + 1).padStart(2, '0')}`,
  volume: i === 20 ? 200 : 100,
  high: 10,
  low: 8,
  close: 10,
}));

it('excludes today from all volume baselines', () => {
  const { averages, change } = volumeStats(bars, 20);
  expect(averages.map((a) => a.ratio)).toEqual([2, 2, 2]);
  expect(change).toBe(100);
});

it('distinguishes unavailable data from zero and never sums across missing sessions', () => {
  const data = parseFlows([
    '2026-11-21,-30,5,25,-10,-20,-2.2',
    '2026-11-20,0,0,0,0,0,0',
    '2026-11-19,-,0,0,0,0,0',
  ]);
  expect(data.get('2026-11-21')).toEqual({
    main: -30,
    small: 5,
    medium: 25,
    large: -10,
    extra: -20,
    share: -2.2,
  });
  expect(flowSum(bars, data, 2)).toBe(-30);
  expect(flowSum(bars, data, 3)).toBeUndefined();
  expect(flowSum(bars.slice(0, 20), data, 1)).toBe(0);
});

it('weights close location by volume and handles flat sessions', () => {
  expect(cmf(bars, 18)).toBeUndefined();
  expect(cmf(bars, 19)).toBe(1);
  expect(cmf([bars[0], { ...bars[20], close: 8 }], 1, 2)).toBeCloseTo(-1 / 3);
  expect(cmf([{ ...bars[0], low: 10 }], 0, 1)).toBe(0);
});
