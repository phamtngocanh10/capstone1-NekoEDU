import ChangePasswordDialog from '../../../../common/ChangePasswordDialog'
import { useStudentParent } from '../../layout/NguCanhHocVien'

export default function PasswordModal({ onClose }) {
  const { notify } = useStudentParent()
  return <ChangePasswordDialog onClose={onClose} notify={notify} />
}