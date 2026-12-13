import { Globe2 } from 'lucide-react'
import { useLanguage } from './LanguageContext'
import './language.css'

export default function LanguageToggle() {
  const { language, setLanguage, t } = useLanguage()
  return <div className="language-toggle" role="group" aria-label={t('language.label')} translate="no">
    <Globe2 size={16} aria-hidden="true" />
    <button type="button" lang="vi" aria-label="Tiếng Việt" aria-pressed={language === 'vi'} className={language === 'vi' ? 'is-active' : ''} onClick={() => setLanguage('vi')}>VI</button>
    <span aria-hidden="true">|</span>
    <button type="button" lang="en" aria-label="English" aria-pressed={language === 'en'} className={language === 'en' ? 'is-active' : ''} onClick={() => setLanguage('en')}>EN</button>
  </div>
}
