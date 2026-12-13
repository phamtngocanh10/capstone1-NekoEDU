import { Search } from 'lucide-react'
import { useLanguage as useUiLanguage } from "../../i18n/LanguageContext";


export default function SearchBox({ value, onChange, placeholder = 'Tìm kiếm...', small, className = '' }) {
  const { t: uiT } = useUiLanguage()

  return (
    <label className={['u-search', small && 'u-search--sm', className].filter(Boolean).join(' ')}>
      <Search size={small ? 14 : 15} />
      <input value={value} onChange={(e) => onChange(e.target.value)} placeholder={uiT(placeholder)} aria-label={uiT(placeholder)} />
    </label>
  )
}
