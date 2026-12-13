import { useEffect, useState } from 'react'
import { Check, Minus } from 'lucide-react'
import { Btn, Card, Notice, Pills } from '../../../../common/ui'
import { useManager } from '../../layout/ManagerContext'
import { getRolePermissions, saveRolePermissions } from '../../../../api/accounts'
import { apiError } from '../KhoaHoc/data'
import { FUNCTIONS, ROLES, accountStore, loadAccounts } from './data'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const COLS = ['Xem', 'Thêm', 'Sửa', 'Xóa']
const NEXT = { 0: 2, 2: 1, 1: 0 } // chu kỳ: không → được phép → có điều kiện → không
const PERMISSION_STATES = [
  { className: 'pq-box', label: 'không được phép' },
  { className: 'pq-box is-cond', label: 'có điều kiện' },
  { className: 'pq-box is-on', label: 'được phép' },
]

function cloneMatrix(matrix) {
  const copy = {}
  for (const [role, rows] of Object.entries(matrix)) {
    copy[role] = rows.map((row) => ({ ...row, perms: [...row.perms] }))
  }
  return copy
}

// Figma 18.6 (Lecturer) + 18.7 (Teaching Assistant) — ma trận quyền theo vai trò
export default function MaTranQuyen() {
  const { t: uiT } = useUiLanguage()

  const { notify } = useManager()
  const accounts = accountStore.use()
  const [role, setRole] = useState('Lecturer')
  const [matrix, setMatrix] = useState(null)
  const [loadError, setLoadError] = useState('')
  const rows = matrix?.[role] ?? []

  function fetchMatrix() {
    setLoadError('')
    return Promise.all(ROLES.map(async (name) => [name, (await getRolePermissions(name)).rows]))
      .then((entries) => { setMatrix(Object.fromEntries(entries)) })
      .catch((error) => { const msg = apiError(error); setLoadError(msg); notify(msg) })
  }

  useEffect(() => {
    let active = true
    Promise.all(ROLES.map(async (name) => [name, (await getRolePermissions(name)).rows]))
      .then((entries) => { if (active) setMatrix(Object.fromEntries(entries)) })
      .catch((error) => { if (active) { const msg = apiError(error); setLoadError(msg); notify(msg) } })
    loadAccounts().catch((error) => notify(apiError(error)))
    return () => { active = false }
  }, [])

  if (loadError && !matrix) {
    return (
      <Notice tone="red" title={uiT("Chưa tải được ma trận phân quyền")}>
        <p role="alert">{uiT(loadError)}</p>
        <Btn size="sm" onClick={fetchMatrix}>{uiT("Thử lại")}</Btn>
      </Notice>
    )
  }
  if (!matrix) return <p className="u-faint" role="status">{uiT("Đang tải ma trận phân quyền…")}</p>

  function togglePermission(rowIndex, columnIndex) {
    setMatrix((currentMatrix) => {
      const nextRows = currentMatrix[role].map((row, index) => {
        if (index !== rowIndex) return row
        const permissions = [...row.perms]
        permissions[columnIndex] = NEXT[permissions[columnIndex]]
        return { ...row, perms: permissions }
      })
      return { ...currentMatrix, [role]: nextRows }
    })
  }

  async function restoreDefaults() {
    try {
      const defaults = await getRolePermissions(role, { defaults: true })
      await saveRolePermissions(role, { rows: defaults.rows.map(({ perms, note }) => ({ perms, note })) })
      const saved = await getRolePermissions(role)
      setMatrix((current) => ({ ...current, [role]: saved.rows }))
      notify(uiT("Đã khôi phục quyền mặc định của {0}", undefined, { 0: uiT(role) }))
    } catch (error) { notify(apiError(error)) }
  }

  async function savePermissions() {
    try {
      await saveRolePermissions(role, { rows: rows.map(({ perms, note }) => ({ perms, note })) })
      const saved = await getRolePermissions(role)
      setMatrix((current) => ({ ...current, [role]: saved.rows }))
      notify(uiT("Đã lưu phân quyền cho vai trò {0}", undefined, { 0: uiT(role) }))
    } catch (error) { notify(apiError(error)) }
  }

  return (
    <>
      <div className="u-toolbar">
        <div className="pq-roles">
          <Pills items={ROLES.map((r) => ({ value: r, label: r }))} value={role} onChange={setRole} />
          <span className="u-faint" style={{ fontSize: 11.5 }}>{uiT("Áp dụng cho")}{' '}{accounts.filter((a) => a.role === role).length}{' '}{uiT("tài khoản")}</span>
        </div>
        <span className="u-grow" />
        <Btn variant="ghost" size="md" onClick={restoreDefaults}>{uiT("Khôi phục mặc định")}</Btn>
        <Btn size="md" onClick={savePermissions}>{uiT("Lưu thay đổi")}</Btn>
      </div>

      <Card>
        <div className="u-table-wrap">
          <table className="u-table pq-matrix">
            <colgroup><col style={{ width: '24%' }} />{COLS.map((c) => <col key={c} style={{ width: '9%' }} />)}<col /></colgroup>
            <thead><tr><th>{uiT("Chức năng")}</th>{COLS.map((c) => <th key={c}>{uiT(c)}</th>)}<th>{uiT("Ghi chú")}</th></tr></thead>
            <tbody>
              {FUNCTIONS.map((fn, ri) => (
                <tr key={fn}>
                  <td>{uiT(fn)}</td>
                  {rows[ri].perms.map((permission, columnIndex) => {
                    const state = PERMISSION_STATES[permission]
                    return (
                      <td key={COLS[columnIndex]}>
                        <button
                          type="button"
                          className={state.className}
                          aria-label={`${uiT(fn)} – ${uiT(COLS[columnIndex])}: ${uiT(state.label)}`}
                          onClick={() => togglePermission(ri, columnIndex)}
                        >
                          {permission === 2 && <Check size={13} strokeWidth={3} />}
                          {permission === 1 && <Minus size={13} strokeWidth={3} />}
                        </button>
                      </td>
                    )
                  })}
                  <td>{uiT(rows[ri].note)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <div className="pq-legend">
        <span><i className="pq-box is-on"><Check size={11} strokeWidth={3} /></i>{uiT("Được phép")}</span>
        <span><i className="pq-box is-cond"><Minus size={11} strokeWidth={3} /></i>{uiT("Có điều kiện (xem ghi chú)")}</span>
        <span><i className="pq-box" />{uiT("Không được phép")}</span>
      </div>
    </>
  )
}
