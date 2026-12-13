import Chip from './Chip'
import { useLanguage as useUiLanguage } from "../../i18n/LanguageContext";


// Thẻ số liệu có icon + vạch màu trên cùng (Tổng quan, Học viên, Học phí, Thu chi).
// accent: brand | blue | green | red | amber | sky ; tone: màu ô icon.
export function StatCard({ icon: Icon, label, value, accent = 'brand', tone, badge, delta, deltaTone = 'green', deltaIcon, onClick }) {
  const { t: uiT } = useUiLanguage()

  return (
    <div className={`u-stat u-stat--${accent}`} onClick={onClick} style={onClick ? { cursor: 'pointer' } : undefined}>
      <div className="u-stat__top">
        {Icon && <span className={`u-stat__icon ${tone ? `u-stat__icon--${tone}` : ''}`}><Icon size={17} /></span>}
        {badge}
      </div>
      <span className="u-stat__label">{uiT(label)}</span>
      <div className="u-stat__bottom">
        <strong className="u-stat__value">{uiT(value)}</strong>
        {delta && <Chip tone={deltaTone} icon={deltaIcon}>{uiT(delta)}</Chip>}
      </div>
    </div>
  )
}

// Thẻ số liệu gọn: nhãn nhỏ + giá trị. accent: hiện vạch màu trên cùng.
export function MiniStat({ label, value, tone, accent, delta, deltaTone = 'green', lg, children }) {
  const { t: uiT } = useUiLanguage()

  const style = accent ? { '--accent': accent } : undefined
  const color = tone ? { color: `var(--${tone})` } : undefined
  return (
    <div className={`u-mini ${accent ? 'u-mini--accent' : ''}`} style={style}>
      <span className="u-mini__label">{uiT(label)}</span>
      <div className="u-mini__row" style={{ flexWrap: 'wrap', rowGap: 6 }}>
        <strong className={`u-mini__value ${lg ? 'u-mini__value--lg' : ''}`} style={color}>{uiT(value)}</strong>
        {delta && <Chip tone={deltaTone}>{uiT(delta)}</Chip>}
        {children}
      </div>
    </div>
  )
}
