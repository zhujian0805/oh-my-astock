import { useEffect, useState } from 'react';
import { compareFilings, getFilings } from './fundamentals';
import {
  getHistory,
  getMarket,
  getNotices,
  getPeers,
  performanceRows,
  valuationRows,
} from './research';
import { type Bar, isETF } from './strategy';

// Each provider can fail or retry independently. Hide the previous response immediately
// when switching dates, even before the new request's effect runs.
function useSource<T>(
  load: (signal: AbortSignal, key: string, date: string) => Promise<T>,
  key: string,
  date = ''
) {
  const [attempt, retry] = useState(0);
  const id = `${key}:${date}:${attempt}`;
  const [result, setResult] = useState<{ id: string; data?: T }>();
  useEffect(() => {
    if (!key) return;
    const controller = new AbortController();
    load(controller.signal, key, date)
      .then((data) => {
        if (!controller.signal.aborted) setResult({ id, data });
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ id });
      });
    return () => controller.abort();
  }, [load, key, date, id]);
  const data = result?.id === id ? result.data : undefined;
  return { data, failed: result?.id === id && !data, retry: () => retry((n) => n + 1) };
}

const filings = (signal: AbortSignal, code: string) => getFilings(code, signal);
const valuations = (signal: AbortSignal, code: string) => getHistory(code, signal);
const peers = (signal: AbortSignal, board: string, date: string) => getPeers(board, date, signal);
const news = (signal: AbortSignal, code: string, date: string) => getNotices(code, date, signal);
const benchmark = async (signal: AbortSignal) => {
  const { bars } = await getMarket('sh000300', signal);
  if (!bars.length) throw new Error();
  return bars;
};

export function useResearch(code: string, bars: Bar[], i: number) {
  const bar = bars[i];
  const date = bar.date;
  const latest = i === bars.length - 1;
  const asOf = latest
    ? new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
    : date;
  const etf = isETF(code);
  const stock = etf ? '' : code;
  const reports = useSource(filings, stock);
  const financials = compareFilings(reports.data ?? [], asOf);
  const history = useSource(valuations, stock, bars[bars.length - 1].date);
  const point = history.data?.find((r) => r.TRADE_DATE === date);
  const sector = useSource(peers, point?.BOARD_CODE ?? '', date);
  const multiples = valuationRows(history.data ?? [], sector.data ?? [], date);
  const notices = useSource(news, stock, asOf);
  // Keep the index in step with the 30-second quote refresh during trading.
  const index = useSource(
    benchmark,
    bar.provisional ? `${date}:${Math.floor(Date.now() / 30000)}` : date.slice(0, 4)
  );
  const performance = performanceRows(bars, i, index.data ?? []);
  return { etf, reports, financials, history, sector, multiples, notices, index, performance, asOf };
}

export type Research = ReturnType<typeof useResearch>;
