import ReactEChartsCore from "echarts-for-react/lib/core";
import * as echarts from "echarts/core";
import { GaugeChart } from "echarts/charts";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([GaugeChart, CanvasRenderer]);

interface ConfidenceChartProps {
  decision: string;
  confidence?: number;
}

const DECISION_COLORS: Record<string, string> = {
  BUY: "#3fb950",
  OVERWEIGHT: "#3fb950",
  SELL: "#f85149",
  UNDERWEIGHT: "#f85149",
  HOLD: "#d29922",
};

export function ConfidenceChart({ decision, confidence = 0.5 }: ConfidenceChartProps) {
  const color = DECISION_COLORS[decision] || "#58a6ff";
  const option = {
    backgroundColor: "transparent",
    series: [
      {
        type: "gauge",
        startAngle: 180,
        endAngle: 0,
        min: 0,
        max: 1,
        splitNumber: 4,
        radius: "100%",
        center: ["50%", "70%"],
        pointer: { show: false },
        progress: {
          show: true,
          width: 12,
          roundCap: true,
          itemStyle: { color },
        },
        axisLine: {
          lineStyle: { width: 12, color: [[1, "#21262d"]] },
        },
        axisTick: { show: false },
        splitLine: { show: false },
        axisLabel: { show: false },
        detail: {
          valueAnimation: true,
          formatter: `{value|${decision}}\n{sub|${(confidence * 100).toFixed(0)}% confidence 置信度}`,
          rich: {
            value: { fontSize: 20, fontWeight: "bold", color },
            sub: { fontSize: 12, color: "#8b949e", padding: [8, 0, 0, 0] },
          },
          offsetCenter: [0, "-10%"],
        },
        data: [{ value: confidence }],
      },
    ],
  };

  return (
    <ReactEChartsCore
      echarts={echarts}
      option={option}
      style={{ height: 180, width: "100%" }}
      opts={{ renderer: "canvas" }}
    />
  );
}
