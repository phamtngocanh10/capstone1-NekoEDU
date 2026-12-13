import ChangePasswordDialog from '../../../../common/ChangePasswordDialog'
import { useManager } from '../../../Manager/layout/ManagerContext'

export default function PasswordModal({ onClose }) {
  const { notify } = useManager()
  return <ChangePasswordDialog onClose={onClose} notify={notify} />
}