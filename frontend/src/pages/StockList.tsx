import { useEffect, useMemo, useState } from 'react';
import {
  dimensions,
  fields,
  loadDirectory,
  type Field,
  type Listing,
} from '../utils/stockDirectory';

const pageSize = 50;
const initial = {
  BOARD_NAME_1LEVEL: '',
  BOARD_NAME_2LEVEL: '',
  TRADE_MARKET: '',
  PROVINCE: '',
  search: '',
};

export default function StockList() {
  const [rows, setRows] = useState<Listing[]>([]);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [filters, setFilters] = useState(initial);
  const [page, setPage] = useState(1);
  useEffect(() => {
    const ctrl = new AbortController();
    setFailed(false);
    loadDirectory(ctrl.signal)
      .then((data) => {
        if (!ctrl.signal.aborted) setRows(data);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setFailed(true);
        ctrl.abort();
      });
    return () => ctrl.abort();
  }, [attempt]);

  const options = useMemo(
    () =>
      fields.map((key) => {
        const source =
          key === 'BOARD_NAME_2LEVEL' && filters.BOARD_NAME_1LEVEL
            ? rows.filter((row) => row.BOARD_NAME_1LEVEL === filters.BOARD_NAME_1LEVEL)
            : rows;
        return [...new Set(source.map((row) => row[key]).filter((s): s is string => !!s))].sort(
          (a, b) => a.localeCompare(b, 'zh-CN')
        );
      }),
    [rows, filters.BOARD_NAME_1LEVEL]
  );

  function change(key: Field | 'search', value: string) {
    setFilters({
      ...filters,
      [key]: value,
      ...(key === 'BOARD_NAME_1LEVEL' && { BOARD_NAME_2LEVEL: '' }),
    });
    setPage(1);
  }
  const query = filters.search.trim().toUpperCase();
  const matches = rows.filter(
    (row) =>
      fields.every((key) => !filters[key] || row[key] === filters[key]) &&
      (row.SECURITY_CODE.includes(query) || row.SECURITY_NAME_ABBR.toUpperCase().includes(query))
  );
  const pages = Math.ceil(matches.length / pageSize);

  return (
    <article className="strategy">
      <h1>股票列表</h1>
      <p>东方财富 · 沪深北 A 股。点击沪深股票名称，在新标签页查看证券综合研判。</p>
      {failed ? (
        <p role="alert">
          股票名录加载不完整。 <button onClick={() => setAttempt(attempt + 1)}>重试</button>
        </p>
      ) : !rows.length ? (
        <p role="status">正在加载股票名录…</p>
      ) : (
        <section>
          <div className="st-filter flex flex-wrap">
            {fields.map((key, i) => (
              <label key={key} htmlFor={key}>
                {dimensions[key]}
                <select id={key} value={filters[key]} onChange={(e) => change(key, e.target.value)}>
                  <option value="">全部{dimensions[key]}</option>
                  {options[i].map((item) => (
                    <option key={item}>{item}</option>
                  ))}
                </select>
              </label>
            ))}
            <label htmlFor="stock-search">
              代码或名称
              <input
                id="stock-search"
                type="search"
                value={filters.search}
                onChange={(e) => change('search', e.target.value)}
              />
            </label>
            <button
              onClick={() => {
                setFilters(initial);
                setPage(1);
              }}
            >
              重置
            </button>
          </div>
          <div className="st-line my-4">
            <span role="status">
              {matches.length
                ? `共 ${matches.length} 只 · 第 ${page} / ${pages} 页`
                : '没有匹配的股票，请调整筛选条件。'}
            </span>
            {pages > 1 && (
              <div className="st-controls">
                <button disabled={page === 1} onClick={() => setPage(page - 1)}>
                  上一页
                </button>
                <button disabled={page === pages} onClick={() => setPage(page + 1)}>
                  下一页
                </button>
              </div>
            )}
          </div>
          {!!matches.length && (
            <div className="st-table-wrap">
              <table className="st-matrix" aria-label="股票列表">
                <thead>
                  <tr>
                    <th scope="col">名称 / 代码</th>
                    {fields.map((key) => (
                      <th scope="col" key={key}>
                        {dimensions[key]}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {matches.slice((page - 1) * pageSize, page * pageSize).map((row) => {
                    const code = row.SECURITY_CODE;
                    const label = `${row.SECURITY_NAME_ABBR} ${code}`;
                    return (
                      <tr key={code}>
                        <th scope="row">
                          {/^[036]/.test(code) ? (
                            <a
                              className="underline"
                              target="_blank"
                              rel="noopener noreferrer"
                              href={`?view=strategy&code=${code}`}
                            >
                              {label}
                            </a>
                          ) : (
                            label
                          )}
                        </th>
                        {fields.map((key) => (
                          <td key={key}>{row[key] || '—'}</td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </article>
  );
}
