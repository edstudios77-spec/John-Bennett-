// Position-size arithmetic for the Risk Management calculator.
// Phase 9 moves the authoritative version server-side, using live symbol
// specifications from MT5. This one is a planning aid only.

/**
 * @param {object} p
 * @param {number} p.equity            account equity in account currency
 * @param {number} p.riskPercent       % of equity risked on the trade
 * @param {number} p.stopDistance      stop-loss distance in price units
 * @param {number} p.tickSize          minimum price increment
 * @param {number} p.tickValue         value of one tick per 1.0 lot, in account currency
 * @param {number} p.volumeMin
 * @param {number} p.volumeMax
 * @param {number} p.volumeStep
 */
export function positionSize({ equity, riskPercent, stopDistance, tickSize, tickValue, volumeMin = 0.01, volumeMax = 100, volumeStep = 0.01 }) {
  const errors = [];
  if (!(equity > 0)) errors.push("Equity must be greater than zero.");
  if (!(riskPercent > 0 && riskPercent <= 100)) errors.push("Risk must be between 0 and 100%.");
  if (!(stopDistance > 0)) errors.push("Stop-loss distance must be greater than zero.");
  if (!(tickSize > 0) || !(tickValue > 0)) errors.push("Tick size and tick value must be greater than zero.");
  if (errors.length) return { ok: false, errors };

  const riskAmount = equity * (riskPercent / 100);
  const lossPerLot = (stopDistance / tickSize) * tickValue;
  const rawLots = riskAmount / lossPerLot;
  // Round DOWN to the volume step so actual risk never exceeds the target.
  const steps = Math.floor(rawLots / volumeStep + 1e-9);
  const lots = Number((steps * volumeStep).toFixed(8));
  const warnings = [];
  let finalLots = lots;
  if (lots < volumeMin) {
    finalLots = 0;
    warnings.push(`Calculated size ${rawLots.toFixed(4)} is below the minimum lot ${volumeMin}. Trade should be skipped.`);
  } else if (lots > volumeMax) {
    finalLots = volumeMax;
    warnings.push(`Size capped at the maximum lot ${volumeMax}.`);
  }
  const actualRisk = finalLots * lossPerLot;
  return {
    ok: true,
    lots: finalLots,
    rawLots,
    riskAmount,
    actualRisk,
    actualRiskPercent: (actualRisk / equity) * 100,
    lossPerLot,
    warnings,
  };
}
