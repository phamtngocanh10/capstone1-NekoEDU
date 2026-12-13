import { useCallback, useEffect, useState } from 'react'
import { Hash, Pencil, Percent, Plus, Power, Save, Tag } from 'lucide-react'
import {
  Btn,
  Card,
  CardHead,
  CheckRow,
  Chip,
  DataTable,
  Dialog,
  Notice,
  SelectField,
  TextField,
} from '../../../../common/ui'
import { vnd } from '../../../../common/format'
import { useManager } from '../../layout/ManagerContext'
import { createDiscount, deactivateDiscount, getDiscounts, operationError, updateDiscount } from '../../../../api/finance'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export default function DiscountPoliciesCard() {
  const { t: uiT } = useUiLanguage()

  const { notify } = useManager()
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState(null)
  const [busyId, setBusyId] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await getDiscounts()
      setItems(Array.isArray(data) ? data : [])
    } catch (err) {
      notify(operationError(err))
    } finally {
      setLoading(false)
    }
  }, [notify])

  useEffect(() => { load() }, [load])

  async function toggleStatus(row) {
    setBusyId(row.id)
    try {
      if (row.is_active) {
        await deactivateDiscount(row.id)
        notify(`Đã ngưng áp dụng mã ${row.code}`)
      } else {
        await updateDiscount(row.id, {
          code: row.code,
          name: row.name,
          discount_type: row.discount_type,
          discount_value: row.discount_value,
          is_active: true,
        })
        notify(`Đã kích hoạt lại mã ${row.code}`)
      }
      load()
    } catch (err) {
      notify(operationError(err))
    } finally {
      setBusyId(null)
    }
  }

  const columns = [
    {
      key: 'code',
      label: 'Mã voucher',
      width: '16%',
      render: (r) => (
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
          <Tag size={14} style={{ color: 'var(--primary)' }} />
          <strong>{r.code}</strong>
        </span>
      ),
    },
    { key: 'name', label: 'Tên chương trình ưu đãi', width: '32%' },
    {
      key: 'discount_type',
      label: 'Hình thức',
      width: '15%',
      render: (r) => (r.discount_type === 'PERCENT' ? 'Giảm theo %' : 'Giảm trực tiếp'),
    },
    {
      key: 'discount_value',
      label: 'Mức ưu đãi',
      width: '15%',
      render: (r) => (
        <strong>
          {r.discount_type === 'PERCENT' ? `${r.discount_value}%` : vnd(r.discount_value)}
        </strong>
      ),
    },
    {
      key: 'is_active',
      label: 'Trạng thái',
      width: '10%',
      render: (r) => <Chip tone={r.is_active ? 'green' : 'gray'}>{r.is_active ? uiT("Đang áp dụng") : uiT("Ngưng áp dụng")}</Chip>,
    },
    {
      key: 'actions',
      label: 'Thao tác',
      width: '12%',
      render: (r) => (
        <div style={{ display: 'flex', gap: 6 }}>
          <Btn size="sm" variant="soft" icon={Pencil} disabled={busyId === r.id} onClick={() => setEditing(r)}>{uiT("Sửa")}</Btn>
          <Btn size="sm" variant="soft" icon={Power} disabled={busyId === r.id} onClick={() => toggleStatus(r)}>
            {r.is_active ? uiT("Ngưng") : uiT("Bật")}
          </Btn>
        </div>
      ),
    },
  ]

  return (
    <Card>
      <CardHead
        title={uiT("Voucher & Chương trình khuyến mãi học phí")}
        sub={uiT("Quản lý mã ưu đãi học phí (giảm phần trăm hoặc trừ trực tiếp số tiền) áp dụng khi phát hành hóa đơn")}
      >
        <Btn size="sm" icon={Plus} onClick={() => setEditing({ isNew: true })}>{uiT("Thêm voucher / ưu đãi")}</Btn>
      </CardHead>
      <DataTable
        columns={columns}
        rows={items}
        rowKey="id"
        chevron={false}
        empty={loading ? uiT("Đang tải danh sách ưu đãi...") : uiT("Chưa có chương trình voucher / khuyến mãi nào. Bấm \"Thêm voucher / ưu đãi\" để khởi tạo.")}
      />

      {editing && (
        <DiscountModal
          item={editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            notify(editing.isNew ? 'Đã tạo chương trình ưu đãi mới' : 'Đã cập nhật chương trình ưu đãi')
            load()
          }}
        />
      )}
    </Card>
  )
}

function DiscountModal({ item, onClose, onSaved }) {
  const { t: uiT } = useUiLanguage()

  const isNew = Boolean(item?.isNew)
  const [form, setForm] = useState({
    code: isNew ? '' : (item.code || ''),
    name: isNew ? '' : (item.name || ''),
    discount_type: isNew ? 'PERCENT' : (item.discount_type || 'PERCENT'),
    discount_value: isNew ? '10' : String(item.discount_value ?? ''),
    is_active: isNew ? true : Boolean(item.is_active),
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (!form.code.trim() || !form.name.trim()) {
      setError('Vui lòng nhập mã ưu đãi và tên chương trình.')
      return
    }
    const val = Number(form.discount_value)
    if (Number.isNaN(val) || val <= 0) {
      setError('Giá trị ưu đãi phải lớn hơn 0.')
      return
    }
    if (form.discount_type === 'PERCENT' && val > 100) {
      setError('Mức giảm theo phần trăm không được vượt quá 100%.')
      return
    }
    setSaving(true)
    try {
      const payload = {
        code: form.code.trim().toUpperCase(),
        name: form.name.trim(),
        discount_type: form.discount_type,
        discount_value: val,
        is_active: form.is_active,
      }
      if (isNew) {
        await createDiscount(payload)
      } else {
        await updateDiscount(item.id, payload)
      }
      onSaved()
    } catch (err) {
      setError(operationError(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog
      title={isNew ? uiT("Thêm voucher / ưu đãi học phí") : uiT("Sửa ưu đãi {0}", undefined, { "0": item.code })}
      subtitle={uiT("Mã ưu đãi dùng để giảm học phí theo phần trăm hoặc số tiền cố định")}
      onClose={onClose}
      size="md"
    >
      <form onSubmit={submit} noValidate>
        <div className="u-form">
          <TextField
            label={uiT("Mã ưu đãi")}
            icon={Hash}
            required
            maxLength={30}
            placeholder="VD: SUMMER2026"
            hint={uiT("Chữ cái & số, viết liền không dấu")}
            value={form.code}
            onChange={(e) => setForm({ ...form, code: e.target.value })}
          />
          <TextField
            label={uiT("Tên chương trình ưu đãi")}
            icon={Tag}
            required
            maxLength={150}
            placeholder={uiT("VD: Ưu đãi đăng ký sớm 10%")}
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
          />
          <SelectField
            label={uiT("Hình thức giảm")}
            icon={Percent}
            required
            value={form.discount_type}
            onChange={(e) => setForm({ ...form, discount_type: e.target.value })}
            options={[
              { value: 'PERCENT', label: 'Phần trăm (%)' },
              { value: 'AMOUNT', label: 'Số tiền cố định (VNĐ)' },
            ]}
          />
          <TextField
            label={uiT("Mức giảm ({0})", undefined, { "0": form.discount_type === 'PERCENT' ? '%' : 'VNĐ' })}
            icon={Percent}
            type="number"
            min={1}
            max={form.discount_type === 'PERCENT' ? 100 : 1000000000}
            step={form.discount_type === 'PERCENT' ? 1 : 10000}
            required
            value={form.discount_value}
            onChange={(e) => setForm({ ...form, discount_value: e.target.value })}
          />
          <div className="u-field u-field--full">
            <CheckRow checked={form.is_active} onChange={(checked) => setForm({ ...form, is_active: checked })}>{uiT("Đang áp dụng ngay cho các hóa đơn mới")}</CheckRow>
          </div>
        </div>

        {error && (
          <div style={{ marginTop: 12 }}>
            <Notice tone="red" title={uiT("Chưa thể lưu ưu đãi")}>
              <p role="alert" style={{ margin: 0 }}>{uiT(error)}</p>
            </Notice>
          </div>
        )}

        <div className="u-modal__foot">
          <Btn variant="muted" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
          <Btn type="submit" size="sq" icon={Save} disabled={saving}>
            {saving ? uiT("Đang lưu...") : uiT("Lưu chương trình")}
          </Btn>
        </div>
      </form>
    </Dialog>
  )
}
