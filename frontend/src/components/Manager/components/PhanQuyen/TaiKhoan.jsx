import { useEffect, useState } from 'react'
import { Plus } from 'lucide-react'
import { Avatar, Btn, Card, Chip, DataTable, MiniStat, Pager, Pills } from '../../../../common/ui'
import { useManager } from '../../layout/ManagerContext'
import { ROLES, ROLE_TONE, accountStore, loadAccounts } from './data'
import { createAccount, updateAccount, unlockAccount as persistUnlock, lockAccount as persistLock, deleteAccount as persistDelete } from '../../../../api/accounts'
import { apiError } from '../KhoaHoc/data'
import { AccountFormModal, DeleteModal, LockModal } from './AccountModals'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


// Figma 18.0 — danh sách tài khoản (+ 18.3 tạm khóa, 18.4 xóa)
export default function TaiKhoan() {
  const { t: uiT } = useUiLanguage()

  const { notify } = useManager()
  const accounts = accountStore.use()
  useEffect(() => { loadAccounts().catch((error) => notify(apiError(error))) }, [])
  const [role, setRole] = useState('all')
  const [page, setPage] = useState(1)
  const PAGE_SIZE = 30
  const [modal, setModal] = useState(null) // { type: 'add' | 'edit' | 'lock' | 'delete', account? }
  const rows = accounts.filter((account) => role === 'all' || account.role === role)
  useEffect(() => { setPage(1) }, [role])
  const totalPages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pagedRows = rows.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)
  const filters = [
    { value: 'all', label: `Tất cả (${accounts.length})` },
    ...ROLES.map((roleName) => ({
      value: roleName,
      label: `${roleName} (${accounts.filter((account) => account.role === roleName).length})`,
    })),
  ]
  const close = () => setModal(null)

  async function saveAccount(form) {
    try {
      if (modal.type === 'edit') await updateAccount(modal.account.id, form)
      else await createAccount(form)
      await loadAccounts()
      close()
      notify('Đã lưu tài khoản')
    } catch (error) { notify(apiError(error)) }
  }

  async function unlockAccount(account) {
    try {
      await persistUnlock(account.id)
      await loadAccounts()
      notify(`Đã mở khóa ${account.name}`)
    } catch (error) { notify(apiError(error)) }
  }

  async function lockAccount(values) {
    try {
      const result = await persistLock(modal.account.id, values)
      await loadAccounts()
      close()
      notify(result.message)
    } catch (error) { notify(apiError(error)) }
  }

  async function deleteAccount() {
    try {
      await persistDelete(modal.account.id)
      await loadAccounts()
      close()
      notify('Đã xóa quyền đăng nhập; lịch sử được giữ nguyên')
    } catch (error) { notify(apiError(error)) }
  }

  const columns = [
    { key: 'name', label: 'Tài khoản', width: '30%', render: (a) => <div className="u-person"><Avatar name={a.name} initial="last" size={32} tone="soft" /><div><strong>{a.name}</strong><small>{a.email}</small></div></div> },
    { key: 'role', label: 'Vai trò', width: '17%', render: (a) => <Chip tone={ROLE_TONE[a.role]}>{uiT(a.role)}</Chip> },
    { key: 'status', label: 'Trạng thái', width: '13%', render: (a) => <span className={`pq-state is-${a.status}`}><i />{a.status === 'active' ? uiT("Hoạt động") : uiT("Tạm khóa")}</span> },
    { key: 'last', label: 'Đăng nhập gần nhất', width: '16%', className: 'u-tight', translate: true },
    {
      key: 'actions', label: 'Thao tác', width: '24%',
      render: (a) => (
        <div className="pq-acts">
          {a.self && <Chip>{uiT("Tài khoản của bạn")}</Chip>}
          <Btn variant="soft" size="sm" onClick={() => setModal({ type: 'edit', account: a })}>{uiT("Sửa")}</Btn>
          {!a.self && (a.status === 'active'
            ? <Btn variant="ghost" size="sm" onClick={() => setModal({ type: 'lock', account: a })}>{uiT("Tạm khóa")}</Btn>
            : <Btn variant="soft" size="sm" onClick={() => unlockAccount(a)}>{uiT("Mở khóa")}</Btn>)}
          {!a.self && <Btn variant="outline-danger" size="sm" onClick={() => setModal({ type: 'delete', account: a })}>{uiT("Xóa")}</Btn>}
        </div>
      ),
    },
  ]

  return (
    <>
      <div className="u-grid u-grid--4">
        <MiniStat label={uiT("Tổng tài khoản")} value={accounts.length} accent="var(--primary)" lg />
        <MiniStat label={uiT("Đang hoạt động")} value={accounts.filter((a) => a.status === 'active').length} accent="var(--success-fill)" lg />
        <MiniStat label={uiT("Tạm khóa")} value={accounts.filter((a) => a.status === 'locked').length} accent="var(--warning-fill)" lg />
        <MiniStat label={uiT("Đăng nhập hôm nay")} value={accounts.filter((item) => item.loginToday).length} accent="#1a6fc9" lg />
      </div>
      <div className="u-toolbar">
        <Pills items={filters} value={role} onChange={setRole} />
        <span className="u-grow" />
        <Btn icon={Plus} onClick={() => setModal({ type: 'add' })}>{uiT("Thêm tài khoản")}</Btn>
      </div>
      <Card>
        <DataTable columns={columns} rows={pagedRows} chevron={false} />
        <Pager
          text={rows.length
            ? uiT("Hiển thị {0}–{1} / {2} tài khoản", undefined, { "0": (safePage - 1) * PAGE_SIZE + 1, "1": Math.min(safePage * PAGE_SIZE, rows.length), "2": rows.length })
            : uiT("Không có tài khoản phù hợp")}
          pages={totalPages}
          page={safePage}
          onPage={setPage}
        />
      </Card>

      {(modal?.type === 'add' || modal?.type === 'edit') && <AccountFormModal account={modal.account} onSubmit={saveAccount} onClose={close} />}
      {modal?.type === 'lock' && <LockModal account={modal.account} onClose={close} onConfirm={lockAccount} />}
      {modal?.type === 'delete' && <DeleteModal account={modal.account} onClose={close} onConfirm={deleteAccount} />}
    </>
  )
}
