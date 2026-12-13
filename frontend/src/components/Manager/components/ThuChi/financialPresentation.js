import { cleanBusinessText } from '../../../../common/aiCopy'
import { translateDisplay } from '../../../../i18n/translate'

// Display formatting only: no source values, forecast math or request payloads
// are modified when the selected language changes.
export function createFinancialCopy(language, t) {
  const locale = language === 'en' ? 'en-US' : 'vi-VN'
  const text = (key, variables) => t(`financial.${key}`, undefined, variables)
  const formatters = new Map()
  const numeric = value => value == null || value === '' || !Number.isFinite(Number(value)) ? null : Number(value)
  const number = (value, digits = 0, minimumDigits = digits) => {
    const parsed = numeric(value)
    if (parsed == null) return '—'
    const key = `${digits}:${minimumDigits}`
    if (!formatters.has(key)) formatters.set(key, new Intl.NumberFormat(locale, { minimumFractionDigits: minimumDigits, maximumFractionDigits: digits }))
    return formatters.get(key).format(parsed)
  }
  const money = value => numeric(value) == null ? '—' : text('money', { amount: number(value) })
  const millions = (value, digits = 1) => numeric(value) == null ? '—' : text('millions', { amount: number(Number(value) / 1e6, digits) })
  const percent = (value, digits = 2) => numeric(value) == null ? '—' : `${number(value, digits, 0)}%`
  const allowance = value => numeric(value) == null ? '—' : `${number(Math.abs(Number(value)), 2)}%`
  const business = value => translateDisplay(language, cleanBusinessText(value))
    .replace(/(?<![\p{L}\d])(-?\d+(?:[.,]\d+)?)%/gu, (_, raw) => percent(Number(raw.replace(',', '.')), Math.min(20, raw.split(/[.,]/)[1]?.length ?? 0)))
    .replace(/(?<![\d.,])(-?\d+(?:,\d{3})*)[ \u00a0]*(?:VNĐ|VND)(?![\p{L}\p{N}_])/gu, (_, raw) => money(Number(raw.replaceAll(',', ''))))
  const month = value => {
    const raw = String(value || '')
    if (/^\d{4}-\d{2}$/.test(raw)) return `${raw.slice(5, 7)}/${raw.slice(0, 4)}`
    if (/SQL|Dự phòng/i.test(raw)) return text('fallbackPeriod')
    return business(raw) || text('nextPeriod')
  }
  return { text, number, money, millions, percent, allowance, business, month }
}

export function financialTechItems(forecast, drivers, lower, upper, copy) {
  const { text, money, allowance } = copy
  const internal = /sql\s*fallback/i.test(String(forecast.model_name || ''))
  const riskAllowance = allowance(drivers.total_risk_haircut_pct)
  return [
    {
      label: text('tech.revenueLabel'),
      value: text(internal ? 'tech.internalModel' : 'tech.revenueModel'),
      hint: text(internal ? 'tech.internalHint' : 'tech.revenueHint'),
    },
    {
      label: text('tech.expenseLabel'),
      value: text(internal ? 'tech.internalExpenses' : 'tech.expenseModel'),
      hint: text(internal ? 'tech.internalHint' : 'tech.expenseHint'),
    },
    {
      label: text('tech.rangeLabel'),
      value: lower != null && upper != null ? `${money(Math.round(lower))} – ${money(Math.round(upper))}` : text('calculating'),
      hint: lower != null && upper != null ? text('tech.rangeHint') : undefined,
    },
    { label: text('tech.integrationLabel'), value: text('tech.integrationDescription') },
    // An allowance is a magnitude. Its effect is already reflected in the
    // supplied revenue; never prepend a minus sign to the percentage label.
    {
      label: text('tech.allowanceLabel'),
      value: riskAllowance,
      hint: text(riskAllowance === '—' ? 'tech.allowanceMissingHint' : 'tech.allowanceHint', { allowance: riskAllowance }),
    },
  ]
}
