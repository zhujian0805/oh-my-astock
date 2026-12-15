import { it, expect, vi } from 'vitest';
import { getMarket, performanceRows, valuationRows, filterNotices } from '../src/utils/research';
import { similarity, streak } from '../src/utils/stockTools';

const bars = [10, 12, 9, 11, 13, 15, 1].map((close, i) => ({
  date: `2026-01-0${i + 1}`,
  close,
  high: close,
  low: close,
  volume: 1,
}));

it('loads index quotes through the same-origin market API', async () => {
  const symbol = 'sh000001';
  const quote = ['index quote'];
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({
    data: { [symbol]: { day: [['2025-01-02', '9', '10', '11', '9', '1']], qt: { [symbol]: quote } } },
  })));
  try {
    const data = await getMarket(symbol, new AbortController().signal);
    expect(fetchMock).toHaveBeenCalledWith('/api/market/quote/sh000001', expect.anything());
    expect(data.bars[0]).toMatchObject({ date: '2025-01-02', close: 10 });
    expect(data.quote).toEqual(quote);
  } finally {
    fetchMock.mockRestore();
  }
});
it('uses the running peak and matching index endpoints, never a future bar', () => {
  const [row] = performanceRows(bars, 5, bars);
  expect(row).toMatchObject({ drawdown: -25, gain: 50, excess: 0 });
  expect(performanceRows(bars, 5, bars.slice(1))[0].market).toBeUndefined();
  expect(performanceRows(bars, 5, bars)[1].gain).toBeUndefined();
});
it('excludes future values, nonpositive multiples and self from medians', () => {
  const r = {
    TRADE_DATE: '2026-01-03',
    BOARD_CODE: '1',
    BOARD_NAME: '银行',
    SECURITY_CODE: '000001',
    PE_TTM: 9,
  };
  const peers = [-3, 2, 4, 6, 10].map((PE_TTM, i) => ({ ...r, PE_TTM, SECURITY_CODE: String(i) }));
  const { rows } = valuationRows(
    [r],
    [r, ...peers, { ...peers[0], TRADE_DATE: '2026-01-04', PE_TTM: 99 }],
    r.TRADE_DATE
  );
  expect(rows[0]).toMatchObject({ median: 5, companies: 4, rank: undefined });
});
it('matches earlier patterns and does not interpret flat series as matches', () => {
  expect(similarity(bars.slice(0, 5), bars, 4)?.score).toBeCloseTo(1);
  expect(similarity(Array(6).fill(bars[0]), bars, 4)).toBeUndefined();
  expect(streak(bars.slice(0, 6))).toBe(3);
});
it('only flags disclosed notices for the requested stock', () => {
  const n = {
    art_code: 'AN123',
    title: '减持',
    notice_date: '2026-01-02',
    codes: [{ stock_code: '600519' }],
  };
  expect(
    filterNotices(
      [n, { ...n, notice_date: '2026-01-03' }, { ...n, codes: [] }],
      '600519',
      n.notice_date
    )
  ).toEqual([expect.objectContaining({ flagged: true })]);
});
