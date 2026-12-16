import { useId, useMemo, useState, type CSSProperties, type PointerEvent } from 'react';
import { comparisonSeries, rangeStart, type Metric, type Snapshot } from '../utils/rotation';
import RotationPatterns from './RotationPatterns';

const presets = [
  [0, '一周'],
  [1, '一月'],
  [3, '三个月'],
  [6, '六个月'],
  [12, '一年'],
] as const;
const dashes = ['', '8 4', '3 3', '10 4 2 4'];
const signed = (n: number) => `${n >= 0.005 ? '+' : ''}${(Math.abs(n) < 0.005 ? 0 : n).toFixed(2)}`;

function Chart({
  series,
  dates,
  unit,
}: {
  series: ReturnType<typeof comparisonSeries>;
  dates: string[];
  unit: string;
}) {
  const labelId = useId();
  const [cursor, setCursor] = useState<number>();
  const point = Math.min(cursor ?? dates.length, dates.length);
  const values = series.flatMap(({ values }) => values);
  const floor = Math.min(0, ...values);
  const ceil = Math.max(0, ...values);
  const roughStep = (ceil - floor || 1) / 4;
  const scale = 10 ** Math.floor(Math.log10(roughStep));
  const step = ([1, 2, 2.5, 5, 10].find((n) => n * scale >= roughStep) ?? 10) * scale;
  const low = floor === ceil ? -step : Math.floor(floor / step) * step;
  const high = floor === ceil ? step : Math.ceil(ceil / step) * step;
  const ticks = Array.from(
    { length: Math.round((high - low) / step) + 1 },
    (_, i) => high - i * step
  );
  const x = (i: number) => (1000 * i) / dates.length;
  const y = (n: number) => 12 + (236 * (high - n)) / (high - low);
  const mark = (event: PointerEvent<SVGSVGElement>) => {
    const { left, width } = event.currentTarget.getBoundingClientRect();
    const index = Math.round(((event.clientX - left) / width) * dates.length);
    setCursor(Math.max(0, Math.min(dates.length, index)));
  };
  const xLabels = [...new Set([0, Math.floor((dates.length - 1) / 2), dates.length - 1])];
  const dateLabel = point ? dates[point - 1] : '期初基准';
  return (
    <figure className="rot-figure" aria-labelledby={labelId}>
      <figcaption className="rot-figure-header">
        <span id={labelId}>
          行业累计走势 <small>单位：{unit}</small>
        </span>
        <strong>{dateLabel}</strong>
      </figcaption>
      <div className="rot-chart-grid">
        <div className="rot-y-axis" aria-hidden="true">
          {ticks.map((tick, i) => (
            <span key={i} style={{ top: `${y(tick) / 2.6}%` }}>
              {Number(tick.toPrecision(6)).toLocaleString('zh-CN', { maximumFractionDigits: 3 })}
            </span>
          ))}
        </div>
        <svg
          className="rot-chart"
          viewBox="0 0 1000 260"
          preserveAspectRatio="none"
          aria-hidden="true"
          onPointerMove={(event) => {
            if (event.pointerType === 'mouse') mark(event);
          }}
          onPointerDown={mark}
        >
          {ticks.map((tick, i) => (
            <line
              key={i}
              x1={0}
              x2={1000}
              y1={y(tick)}
              y2={y(tick)}
              className={Math.abs(tick) < step / 100 ? 'rot-zero' : 'rot-gridline'}
            />
          ))}
          <line className="rot-crosshair" x1={x(point)} x2={x(point)} y1={12} y2={248} />
          {series.map((item) => (
            <polyline
              key={item.code}
              className="rot-series"
              stroke={`var(--rot-series-${item.index % 8})`}
              strokeDasharray={dashes[Math.floor(item.index / 8) % dashes.length]}
              points={[0, ...item.values].map((n, i) => `${x(i)},${y(n)}`).join(' ')}
            />
          ))}
        </svg>
        <div className="rot-chart-dates">
          {xLabels.map((i) => (
            <span key={i}>{dates[i]}</span>
          ))}
        </div>
      </div>
      <label className="rot-scrubber">
        <span>查看交易日</span>
        <input
          type="range"
          min={0}
          max={dates.length}
          value={point}
          aria-valuetext={dateLabel}
          onChange={(event) => setCursor(Number(event.target.value))}
        />
      </label>
      <ul className="rot-legend" aria-label={`${dateLabel} 各行业数值`}>
        {series.map((item) => (
          <li
            key={item.code}
            style={{ '--series': `var(--rot-series-${item.index % 8})` } as CSSProperties}
          >
            <svg viewBox="0 0 24 6" aria-hidden="true">
              <line
                x1={0}
                x2={24}
                y1={3}
                y2={3}
                stroke="currentColor"
                strokeWidth={2}
                strokeDasharray={dashes[Math.floor(item.index / 8) % dashes.length]}
              />
            </svg>
            <span>{item.name}</span>
            <strong>
              {signed(point ? item.values[point - 1] : 0)}
              {unit}
            </strong>
          </li>
        ))}
      </ul>
    </figure>
  );
}

export default function RotationComparison({ data, metric }: { data: Snapshot; metric: Metric }) {
  const dates = useMemo(() => Object.keys(data.days).sort(), [data]);
  const earliest = dates[0];
  const latest = dates[dates.length - 1];
  const [preset, setPreset] = useState<number | null>(1);
  const [custom, setCustom] = useState({ start: '', end: '' });
  const [selected, setSelected] = useState(() => {
    const defaults = ['电子', '银行', '机械设备'];
    const known = data.codes.filter((_, i) => defaults.includes(data.names[i]));
    return known.length ? known : data.codes.slice(0, 3);
  });
  const requested = rangeStart(latest, preset ?? 1);
  const start = preset === null ? custom.start : requested < earliest ? earliest : requested;
  const end = preset === null ? custom.end : latest;
  const valid = start && end && start >= earliest && end <= latest && start <= end;
  const window = useMemo(
    () => (valid ? dates.filter((date) => date >= start && date <= end) : []),
    [valid, dates, start, end]
  );
  const series = useMemo(
    () => comparisonSeries(data, window, selected, metric),
    [data, window, selected, metric]
  );
  const unit = metric === 'change' ? '%' : '亿元';

  function edit(field: 'start' | 'end', value: string) {
    setCustom({ start, end, [field]: value });
    setPreset(null);
  }

  return (
    <>
      <section className="rot-comparison" aria-labelledby="rot-comparison-title">
        <div className="rot-section-heading">
          <div>
            <small className="rot-kicker">01 / 行业对比</small>
            <h2 id="rot-comparison-title">多行业走势</h2>
          </div>
          <small>
            {window.length
              ? `${window[0]} 至 ${window[window.length - 1]} · ${window.length} 个交易日`
              : '支持自定义交易区间'}
          </small>
        </div>
        <div className="rot-range">
          <div className="st-controls rot-segment" role="group" aria-label="日期范围预设">
            {presets.map(([n, name]) => (
              <button key={n} aria-pressed={preset === n} onClick={() => setPreset(n)}>
                {name}
              </button>
            ))}
          </div>
          <div className="rot-date-fields">
            <label>
              开始日期
              <input
                type="date"
                min={earliest}
                max={latest}
                value={start}
                onChange={(event) => edit('start', event.target.value)}
              />
            </label>
            <label>
              结束日期
              <input
                type="date"
                min={earliest}
                max={latest}
                value={end}
                onChange={(event) => edit('end', event.target.value)}
              />
            </label>
          </div>
        </div>
        <details className="rot-picker">
          <summary>
            选择行业{' '}
            <span>
              已选 {selected.length} / {data.codes.length}
            </span>
          </summary>
          <div className="rot-options">
            {data.codes.map((code, i) => (
              <label key={code}>
                <input
                  type="checkbox"
                  checked={selected.includes(code)}
                  onChange={(event) => {
                    const checked = event.target.checked;
                    setSelected((previous) =>
                      checked ? [...previous, code] : previous.filter((item) => item !== code)
                    );
                  }}
                />
                {data.names[i]}
              </label>
            ))}
          </div>
        </details>
        {!valid ? (
          <p className="rot-empty" role="status">
            请选择有效的起止日期（{earliest} 至 {latest}）。
          </p>
        ) : !window.length ? (
          <p className="rot-empty" role="status">
            这个日期区间内没有交易日。
          </p>
        ) : !selected.length ? (
          <p className="rot-empty" role="status">
            选择至少一个行业，即可查看走势。
          </p>
        ) : (
          <Chart key={`${start}:${end}`} series={series} dates={window} unit={unit} />
        )}
        <p className="rot-method">
          期初归零。
          {metric === 'change'
            ? '以板块日均涨跌幅复合计算，便于比较同一时期的相对表现。'
            : '逐日加总资金净流入，便于比较同一时期的资金变化。'}
        </p>
      </section>
      <RotationPatterns data={data} dates={window} selected={selected} />
    </>
  );
}
