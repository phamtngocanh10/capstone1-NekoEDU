import ChangePasswordDialog from '../../../../common/ChangePasswordDialog'
import { useManager } from '../../layout/ManagerContext'

export default function ChangePasswordModal({ onClose, onChangePassword }) {
  const { notify } = useManager()
  return <ChangePasswordDialog onClose={onClose} notify={notify} onChangePassword={onChangePassword} />
}