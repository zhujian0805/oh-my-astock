import { expect, it } from 'vitest';
import { amount, compareFilings, metrics } from '../src/utils/fundamentals';

const filing = (period: string, notice: string) => ({
  SECUCODE: '600519.SH',
  ORG_TYPE: '通用',
  REPORT_DATE: period + ' 00:00:00',
  NOTICE_DATE: notice + ' 00:00:00',
  REPORT_DATE_NAME: period,
});

it('compares matching periods using only disclosed reports across missing quarters', () => {
  const q3 = filing('2026-09-30', '2026-10-31');
  const half = filing('2026-06-30', '2026-08-10');
  const prior = filing('2025-09-30', '2025-10-30');
  const rows = [q3, half, prior];
  expect(compareFilings(rows, '2026-10-30')).toEqual({ current: half, previous: undefined });
  expect(compareFilings(rows, '2026-10-31')).toEqual({ current: q3, previous: prior });
  expect(compareFilings(rows, '2025-09-30').current).toBeUndefined();
});

it('distinguishes missing data from zero and preserves negative cash flow', () => {
  expect(amount(null, '%')).toBe('—');
  expect(amount(0, '%')).toBe('0.00%');
  expect(amount(-123000000, '亿')).toBe('-1.23亿');
});

it('uses credit quality rather than inventory or liquidity ratios for banks', () => {
  const keys = metrics('银行').map((row) => row[0]);
  expect(keys).toContain('NONPERLOAN');
  expect(keys).not.toContain('LD');
});
