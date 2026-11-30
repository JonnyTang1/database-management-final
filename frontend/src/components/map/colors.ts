/**
 * 地圖標記顏色。canvas 無法讀取 CSS 變數，故直接使用色碼；
 * 選用在亮色底圖上都清楚可辨的飽和色，語意與 index.css 的 ok / info / warn / error 一致。
 */
export const MAP_COLORS = {
  green: "#1baf7a",
  blue: "#2a78d6",
  orange: "#eb6834",
  yellow: "#e0a100",
  red: "#e34948",
  purple: "#6250d6",
  gray: "#8d96a0",
} as const;
