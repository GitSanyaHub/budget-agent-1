import * as echarts from "echarts";
import { useEffect, useRef } from "react";

type Props = {
  option: echarts.EChartsOption;
  height?: number | string;
  className?: string;
  onClick?: (p: echarts.ECElementEvent) => void;
};

/** Обёртка ECharts: пересоздаёт опции при изменении, подстраивается под размер контейнера. */
export function Chart({ option, height = 280, className, onClick }: Props) {
  const el = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);
  const clickRef = useRef(onClick);
  clickRef.current = onClick;

  useEffect(() => {
    if (!el.current) return;
    const c = echarts.init(el.current, null, { renderer: "svg" });
    chart.current = c;
    c.on("click", (p) => clickRef.current?.(p as echarts.ECElementEvent));
    const ro = new ResizeObserver(() => c.resize());
    ro.observe(el.current);
    return () => { ro.disconnect(); c.dispose(); };
  }, []);

  useEffect(() => {
    chart.current?.setOption({ animationDuration: 700, animationEasing: "cubicOut", ...option }, { notMerge: true });
  }, [option]);

  return <div ref={el} className={className} style={{ height, width: "100%" }} />;
}

export const tooltipBase = (t: { tooltip: string; border: string; text: string }) => ({
  backgroundColor: t.tooltip,
  borderColor: t.border,
  borderWidth: 1,
  padding: [10, 12],
  textStyle: { color: t.text, fontFamily: "Inter Variable", fontSize: 12 },
  extraCssText: "border-radius:12px;box-shadow:0 12px 32px -12px rgba(0,0,0,.5);backdrop-filter:blur(12px)",
});
