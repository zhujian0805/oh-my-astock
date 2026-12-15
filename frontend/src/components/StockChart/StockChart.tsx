import React, { useEffect, useRef, useState } from 'react';
import type { ECharts } from 'echarts';
import { ApiError, StockChartProps } from '../../types';
import { disposeChart, endRenderTimer, getChartOption, startRenderTimer } from '../../utils/charts';
import LoadingSpinner from '../common/LoadingSpinner';
import ErrorMessage from '../common/ErrorMessage';
import EmptyState from '../common/EmptyState';
import { useTheme } from '../../contexts/ThemeContext';

const StockChart: React.FC<StockChartProps> = ({
  chartData,
  stockCode,
  isLoading = false,
  error,
  onError,
  startDate,
  endDate,
}) => {
  const { theme } = useTheme();
  const container = useRef<HTMLDivElement>(null);
  const [chart, setChart] = useState<ECharts>();
  const [renderError, setRenderError] = useState<ApiError>();
  const reportError = useRef(onError);

  useEffect(() => {
    reportError.current = onError;
  }, [onError]);

  useEffect(() => {
    const element = container.current;
    if (!element) return;
    let active = true;
    let instance: ECharts | undefined;
    let observer: ResizeObserver | undefined;
    import('echarts')
      .then(({ init }) => {
        if (!active) return;
        instance = init(element, undefined, { renderer: 'canvas', useDirtyRect: true });
        observer = new ResizeObserver(() => instance?.resize());
        observer.observe(element);
        setChart(instance);
      })
      .catch((cause) => {
        if (!active) return;
        const failure = {
          code: 'CHART_INIT_ERROR',
          message: '图表初始化失败',
          details: { error: String(cause) },
        };
        setRenderError(failure);
        reportError.current?.(failure);
      });
    return () => {
      active = false;
      observer?.disconnect();
      disposeChart(instance ?? null);
    };
  }, []);

  useEffect(() => {
    if (!chart || !chartData?.dates.length) return;
    try {
      startRenderTimer();
      chart.setOption(getChartOption(chartData, window.innerWidth < 768, theme === 'dark'), true);
      endRenderTimer(chartData.dates.length);
      setRenderError(undefined);
    } catch (cause) {
      const failure = {
        code: 'CHART_UPDATE_ERROR',
        message: '图表更新失败',
        details: { error: String(cause) },
      };
      setRenderError(failure);
      reportError.current?.(failure);
    }
  }, [chart, chartData, theme]);

  const activeError = error ?? renderError;
  const hasData = Boolean(chartData?.dates.length);
  const ready = chart && hasData && !isLoading && !activeError;

  return (
    <div className="p-2 h-full flex flex-col">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 className="text-lg font-normal text-gray-900 dark:text-white">
          {stockCode} <span className="text-gray-500 dark:text-gray-400 text-sm">历史行情</span>
        </h2>
        <p className="text-xs text-gray-500 dark:text-gray-400">
          {startDate && endDate ? `${startDate} 至 ${endDate}` : '可用日线数据'}
        </p>
      </div>
      <div className="relative flex-1 min-h-[260px]">
        {/* Keep the same measured canvas container through stock and date changes. */}
        <div ref={container} className={`absolute inset-0 ${ready ? '' : 'invisible'}`} />
        {!ready && (
          <div className="absolute inset-0 grid place-items-center">
            {activeError ? (
              <ErrorMessage error={activeError} />
            ) : isLoading || (!chart && hasData) ? (
              <LoadingSpinner message="正在加载历史行情…" />
            ) : (
              <EmptyState
                title="暂无历史行情"
                description={stockCode ? '该日期范围内没有日线数据。' : '请选择股票。'}
              />
            )}
          </div>
        )}
      </div>
    </div>
  );
};

export default React.memo(StockChart);
