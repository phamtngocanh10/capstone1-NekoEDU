import { createContext, createElement, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { translate } from './translate'

export const LANGUAGE_STORAGE_KEY = 'neko_edu_lang'
const LanguageContext = createContext({ language: 'vi', setLanguage: () => {}, t: (key, fallback, variables) => translate('vi', key, fallback, variables) })

export function LanguageProvider({ children, initialLanguage }) {
  const [language, changeLanguage] = useState(() => {
    if (initialLanguage) return initialLanguage === 'en' ? 'en' : 'vi'
    try { return localStorage.getItem(LANGUAGE_STORAGE_KEY) === 'en' ? 'en' : 'vi' } catch { return 'vi' }
  })
  const setLanguage = useCallback(value => changeLanguage(value === 'en' ? 'en' : 'vi'), [])
  useEffect(() => {
    document.documentElement.lang = language
    try { localStorage.setItem(LANGUAGE_STORAGE_KEY, language) } catch { /* Private mode can disable storage. */ }
  }, [language])
  const t = useCallback((key, fallback, variables) => translate(language, key, fallback, variables), [language])
  const value = useMemo(() => ({ language, setLanguage, t }), [language, setLanguage, t])
  return createElement(LanguageContext.Provider, { value }, children)
}

export const useLanguage = () => useContext(LanguageContext)

// Module-level table renderers cannot call hooks. Give their JSX an explicit
// translator through a normal React component, using the same root provider.
export function Translation({ children }) {
  const { t } = useLanguage()
  return children(t)
}
