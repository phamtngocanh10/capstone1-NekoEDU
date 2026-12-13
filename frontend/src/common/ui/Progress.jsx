
import { useLanguage as useUiLanguage } from "../../i18n/LanguageContext";
// color: biến CSS hoặc mã màu, vd. 'var(--success-fill)'
export default function Progress({ value, max = 100, color, large, label, style }) {
  const { t: uiT } = useUiLanguage()

  const percentage = Math.max(0, Math.min(100, (value / max) * 100))
  return (
    <div
      className={large ? 'u-progress u-progress--lg' : 'u-progress'}
      style={{ ...(color ? { '--bar': color } : {}), ...style }}
      role="progressbar"
      aria-valuenow={Math.round(percentage)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={uiT(label)}
    >
      <span style={{ width: `${percentage}%` }} />
    </div>
  )
}
