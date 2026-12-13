import { useEffect } from 'react'
import { CircleCheck } from 'lucide-react'
import { useLanguage } from '../i18n/LanguageContext'

export default function Toast({ message, onDone }) {
  const { t } = useLanguage()
  useEffect(() => {
    const timer = setTimeout(onDone, 3000)
    return () => clearTimeout(timer)
  }, [message, onDone])

  return (
    <div className="toast" role="status">
      <CircleCheck size={16} /> {t(message)}
    </div>
  )
}
