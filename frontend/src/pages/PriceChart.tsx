import { useState } from 'react';
import { Bar, ma, price } from '../utils/strategy';
import { formatPercent } from '../utils/formatters';
import Trend from './Trend';

type Props = { bars: Bar[]; i: number; support: number; resistance: number; avg: number };

export default function PriceChart({ bars, i, support, resistance, avg }: Props) {
  const [days, setDays] = useState(60);
  const [cursor, setCursor] = useState<number>();
  const start = Math.max(0, i - days + 1);
  const series = bars.slice(start, i + 1);
  const closes = series.map((b) => b.close);
  const maStart = Math.max(0, 19 - start);
  const averages = series.slice(maStart).map((_, j) => ma(bars, start + maStart + j));
  const min = Math.min(support, ...closes, ...averages);
  const max = Math.max(resistance, ...closes, ...averages);
  const pad = (max - min || max * 0.01) * 0.1;
  const span = max - min + pad * 2;
  const x = (j: number) => (j * 1000) / (series.length - 1);
  const y = (value: number) => (240 * (max + pad - value)) / span;
  const points = (values: number[], offset = 0) =>
    values.map((v, j) => `${x(j + offset)},${y(v)}`).join(' ');
  const j = Math.min(cursor ?? series.length - 1, series.length - 1);
  const point = series[j];
  const previous = bars[start + j - 1];
  const change = previous?.close ? (point.close / previous.close - 1) * 100 : undefined;
  const ticks = [0, 1, 2, 3, 4];
  return (
    <figure className="st-chart">
      <div className="st-line">
        <h3>价格走势</h3>
        <div className="st-ranges" role="group" aria-label="价格区间">
          {[20, 60, 120].map((n) => (
            <button
              key={n}
              aria-pressed={days === n}
              onClick={() => {
                setDays(n);
                setCursor(undefined);
              }}
            >
              近{n}日
            </button>
          ))}
        </div>
      </div>
      <figcaption className="st-legend">
        <b>━ {bars[i].provisional ? '收盘 / 最新' : '收盘价'}</b>
        <span>━ MA20 {price(avg)}</span>
        <span className="st-left">┄ 前低 {price(support)}</span>
        <span className="st-right">┄ 前高 {price(resistance)}</span>
      </figcaption>
      <div
        className="st-plot"
        onPointerLeave={() => setCursor(undefined)}
        onPointerMove={(e) => {
          if (e.pointerType !== 'mouse') return;
          const rect = e.currentTarget.getBoundingClientRect();
          setCursor(
            Math.round(
              Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)) * (series.length - 1)
            )
          );
        }}
      >
        {ticks.map((t) => (
          <small key={t} className="st-y" style={{ top: `${t * 25}%` }}>
            {price(max + pad - (t * span) / 4)}
          </small>
        ))}
        <svg
          viewBox="0 0 1000 240"
          preserveAspectRatio="none"
          role="img"
          aria-label={`截至 ${bars[i].date} 的 ${series.length} 日价格与均线，起始价 ${price(closes[0])}，最新 ${price(bars[i].close)}`}
        >
          <defs>
            <linearGradient id="price-fill" x2="0" y2="1">
              <stop className="st-price-stop" stopColor="#2464e4" stopOpacity="0.18" />
              <stop className="st-price-stop" offset="1" stopColor="#2464e4" stopOpacity="0.01" />
            </linearGradient>
          </defs>
          {ticks.map((t) => (
            <line
              key={t}
              className="st-price-grid"
              x2="1000"
              y1={t * 60}
              y2={t * 60}
              stroke="#dce5ef"
            />
          ))}
          <polygon points={`0,240 ${points(closes)} 1000,240`} fill="url(#price-fill)" />
          {[support, resistance].map((v, k) => (
            <line
              key={k}
              className={k ? 'st-price-resistance' : 'st-price-support'}
              x2="1000"
              y1={y(v)}
              y2={y(v)}
              stroke={k ? '#ae5013' : '#08796b'}
              strokeDasharray="6 5"
            />
          ))}
          <polyline
            className="st-price-average"
            points={points(averages, maStart)}
            stroke="#798998"
          />
          <polyline className="st-price-close" points={points(closes)} stroke="#215ed5" />
        </svg>
        <span
          className="st-spot"
          style={{ left: `${x(j) / 10}%`, top: `${y(point.close) / 2.4}%` }}
        />
        {cursor != null && (
          <div className="st-cursor" style={{ left: `${x(j) / 10}%` }}>
            <span style={x(j) > 500 ? { right: 4 } : { left: 4 }}>
              {point.date} · ¥{price(point.close)}
              <br />
              日涨跌 <Trend delta={change}>{change == null ? '—' : formatPercent(change)}</Trend>
              <br />
              MA20 {j < maStart ? '—' : price(averages[j - maStart])}
            </span>
          </div>
        )}
        <input
          type="range"
          min={0}
          max={series.length - 1}
          value={j}
          aria-label="逐日查看股价"
          aria-valuetext={`${point.date} 价格 ${price(point.close)}，日涨跌 ${change == null ? '未知' : formatPercent(change)}`}
          onChange={(e) => setCursor(Number(e.target.value))}
          onBlur={() => setCursor(undefined)}
        />
        <div className="st-line">
          {ticks.map((t) => (
            <small key={t}>{series[Math.round((t * (series.length - 1)) / 4)].date.slice(5)}</small>
          ))}
        </div>
      </div>
    </figure>
  );
}
