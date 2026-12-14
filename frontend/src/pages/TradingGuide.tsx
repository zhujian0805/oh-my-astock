import { useEffect, useRef, useState } from 'react';

const comparison = [
  ['进场 / 离场时机', '提前预判转折点（逆势）', '确认信号后跟随（顺势）'],
  ['成本位置', '买点可能更低、卖点可能更高', '买点通常高于最低点、卖点低于最高点'],
  ['主要风险', '趋势延续，买入像接“飞刀”，卖出可能过早', '假突破或假反转导致追高杀跌，反应滞后'],
  [
    '纪律要求',
    '管理仓位，分批建仓或止盈，严格止损',
    '定义清晰的确认和止损信号，避免受短期波动干扰',
  ],
];

export default function TradingGuide() {
  const [mode, setMode] = useState<'closed' | 'preview' | 'pinned'>('closed');
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const open = mode !== 'closed';
  function close() {
    if (root.current?.contains(document.activeElement))
      trigger.current?.focus({ preventScroll: true });
    setMode('closed');
  }
  useEffect(() => {
    if (!open) return;
    function outside(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setMode('closed');
    }
    function escape(event: KeyboardEvent) {
      if (event.key === 'Escape') close();
    }
    document.addEventListener('pointerdown', outside);
    document.addEventListener('keydown', escape);
    return () => {
      document.removeEventListener('pointerdown', outside);
      document.removeEventListener('keydown', escape);
    };
  }, [open]);

  return (
    <div
      ref={root}
      onPointerLeave={(e) => {
        if (e.pointerType === 'mouse' && mode === 'preview') setMode('closed');
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setMode('closed');
      }}
    >
      <button
        ref={trigger}
        type="button"
        aria-expanded={open}
        aria-controls="trading-guide"
        onPointerEnter={(e) => {
          if (e.pointerType === 'mouse' && !open) setMode('preview');
        }}
        onClick={() => setMode(mode === 'pinned' ? 'closed' : 'pinned')}
      >
        ⓘ 买卖时机详解
      </button>
      {open && (
        <section id="trading-guide" aria-label="左右侧买卖时机详解" tabIndex={0}>
          <div className="st-line guide-title">
            <h2>左侧和右侧，区别在时机</h2>
            <button type="button" onClick={close} aria-label="关闭买卖时机详解">
              ×
            </button>
          </div>
          <p>
            <b>“左侧”和“右侧”并不分别代表“卖”和“买”。</b>
            买卖在两侧都可以发生。关键在于你进场或离场时，价格走势是否已经出现反转信号。真正的最低点和最高点只能事后确认。
          </p>
          <h3 className="st-left">左侧交易 · 逆势预判，抄底与摸顶</h3>
          <p>
            <b>左侧买入（抄底）：</b>价格一路下跌，还没确认止跌就分批买入，预期价格会反弹或反转。
          </p>
          <p>
            <b>左侧卖出（摸顶）：</b>价格一路上涨，还没确认见顶就分批卖出，预期价格会回调或反转。
          </p>
          <h3 className="st-right">右侧交易 · 确认转势后顺势跟随</h3>
          <p>
            <b>右侧买入（确认突破）：</b>价格止跌，形成底部结构或突破阻力，趋势转向上升后再买入。
          </p>
          <p>
            <b>右侧卖出（破位离场）：</b>价格上涨后出现滞涨、跌破关键支撑，趋势转向下跌后再卖出。
          </p>
          <h3>左侧 vs 右侧：核心对比</h3>
          <table>
            <thead>
              <tr>
                <th>维度</th>
                <th className="st-left">左侧交易</th>
                <th className="st-right">右侧交易</th>
              </tr>
            </thead>
            <tbody>
              {comparison.map(([name, left, right]) => (
                <tr key={name}>
                  <th scope="row">{name}</th>
                  <td>{left}</td>
                  <td>{right}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <h3>实操中的常见误区</h3>
          <ol>
            <li>
              <b>把左侧等同于便宜或买入。</b>
              高位分批减仓也可以是左侧卖出；突破平台后顺势加仓则是右侧买入。
            </li>
            <li>
              <b>左侧一次性重仓。</b>
              如果下跌趋势延续，一次性抄底可能带来很大回撤。分批操作也需要设定风险上限。
            </li>
            <li>
              <b>右侧频繁追涨杀跌。</b>
              把短期波动当成趋势反转，容易在震荡市反复买高卖低。先确定交易周期和确认条件。
            </li>
          </ol>
        </section>
      )}
    </div>
  );
}
