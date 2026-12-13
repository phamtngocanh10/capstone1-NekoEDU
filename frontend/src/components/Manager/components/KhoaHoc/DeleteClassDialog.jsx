import { useRef, useState } from 'react'
import { Trash2 } from 'lucide-react'
import { deleteClass } from '../../../../api/courses'
import { ConfirmDialog } from '../../../../common/ui'
import { useLanguage } from '../../../../i18n/LanguageContext'
import { useManager } from '../../layout/ManagerContext'
import { academicStore, apiError, loadAcademic } from './data'

export default function DeleteClassDialog({ classItem, onClose, onDeleted }) {
  const { t } = useLanguage()
  const { notify } = useManager()
  const inFlight = useRef(false)
  const [deleting, setDeleting] = useState(false)

  async function confirmDelete() {
    if (inFlight.current) return
    inFlight.current = true
    setDeleting(true)
    try {
      await deleteClass(classItem.backendId ?? classItem.id)
    } catch (error) {
      inFlight.current = false
      setDeleting(false)
      notify(t(apiError(error)))
      return
    }

    academicStore.set(state => ({ ...state, classes: state.classes.filter(item => item.id !== classItem.id) }))
    notify(t('Đã xóa lớp {0}', undefined, { 0: classItem.name }))
    onDeleted()
    loadAcademic().catch(error => notify(t(apiError(error))))
  }

  return (
    <ConfirmDialog
      title={t('Xóa lớp {0}?', undefined, { 0: classItem.name })}
      confirmLabel={deleting ? t('Đang xử lý…') : t('Xóa lớp')}
      confirmIcon={Trash2}
      onConfirm={confirmDelete}
      onClose={() => !inFlight.current && onClose()}
    >
      {t('Lớp và lịch dự kiến sẽ bị xóa vĩnh viễn nếu chưa có lịch sử học tập hoặc phân công đã chốt.')}
    </ConfirmDialog>
  )
}
