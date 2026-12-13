import vi from '../locales/vi.json'
import en from '../locales/en.json'
import { translateDynamic } from '../utils/translateDynamic'

const interpolate = (value, variables = {}) => value.replace(/\{(\w+)\}/g, (match, key) => variables[key] == null ? match : String(variables[key]))
export function translate(language, key, fallback, variables) {
  if (typeof key !== 'string') return fallback ?? key
  const value = (language === 'en' ? en[key] : undefined) ?? vi[key] ?? fallback ?? translateDynamic(key, language)
  return interpolate(value, variables)
}

// Compatibility for financial/AI presentation helpers. All translation now
// uses complete dictionary sentences and anchored parameterized patterns.
export const translateDisplay = (language, value) => translateDynamic(value, language)
