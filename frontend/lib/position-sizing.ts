export function sizeLongPosition(capital: number, riskPercent: number, entry: number, stop: number) {
  if (![capital, riskPercent, entry, stop].every(Number.isFinite) || capital <= 0 || riskPercent <= 0 || riskPercent > 100 || stop < 0 || entry <= stop) return null;
  const unitRisk = entry - stop;
  const quantity = Math.floor(Math.min(capital * riskPercent / 100 / unitRisk, capital / entry));
  return { quantity, exposure: quantity * entry, riskAmount: quantity * unitRisk };
}
