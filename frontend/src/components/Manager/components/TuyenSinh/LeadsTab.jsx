import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  Award,
  Calendar,
  GraduationCap,
  Hash,
  Mail,
  MapPin,
  Megaphone,
  Pencil,
  Phone,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
  User,
  UserPlus,
} from 'lucide-react'
import {
  Btn,
  Card,
  CardHead,
  Chip,
  DataTable,
  Dialog,
  MiniStat,
  Notice,
  Pills,
  SearchBox,
  SelectField,
  TextAreaField,
  TextField,
} from '../../../../common/ui'
import { ActionInsightBox } from '../../../../common/aiCopy'
import { useManager } from '../../layout/ManagerContext'
import {
  convertAdmissionLead,
  createAdmissionLead,
  getAdmissionLeads,
  getLevels,
  updateAdmissionLead,
} from '../../../../api/admissions'
import { getCatalog, getClasses } from '../../../../api/courses'
import { operationError } from '../../../../api/finance'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


const SOURCES = [
  { value: 'REFERRAL', label: 'Phụ huynh / HV giới thiệu' },
  { value: 'SCHOOL_EVENT', label: 'Sự kiện tại trường học' },
  { value: 'WALK_IN', label: 'Đến trực tiếp trung tâm' },
  { value: 'WEBSITE', label: 'Đăng ký qua Website' },
  { value: 'ZALO', label: 'Tư vấn qua Zalo' },
  { value: 'FACEBOOK', label: 'Quảng cáo Facebook' },
]

const DEFAULT_CHANNEL_RATES = {
  REFERRAL: 79.3,
  SCHOOL_EVENT: 55.1,
  WALK_IN: 52.6,
  WEBSITE: 51.3,
  ZALO: 47.9,
  FACEBOOK: 42.8,
}

const STATUS_META = {
  NEW: { label: 'Mới tiếp nhận', tone: 'blue' },
  CONTACTED: { label: 'Đã liên hệ tư vấn', tone: 'amber' },
  TESTED: { label: 'Đã kiểm tra đầu vào', tone: 'purple' },
  ENROLLED: { label: 'Đã ghi danh', tone: 'green' },
  LOST: { label: 'Ngừng theo dõi', tone: 'gray' },
}

const FILTER_OPTIONS = [
  { value: '', label: 'Tất cả' },
  { value: 'NEW', label: 'Mới tiếp nhận' },
  { value: 'CONTACTED', label: 'Đã tư vấn' },
  { value: 'TESTED', label: 'Đã kiểm tra đầu vào' },
  { value: 'ENROLLED', label: 'Đã ghi danh' },
  { value: 'LOST', label: 'Ngừng theo dõi' },
]

const ALLOWED_NEXT_STATUS = {
  NEW: ['NEW', 'CONTACTED', 'LOST'],
  CONTACTED: ['CONTACTED', 'TESTED', 'LOST'],
  TESTED: ['TESTED', 'CONTACTED', 'LOST'],
  LOST: ['LOST', 'CONTACTED'],
}

const RELATIONSHIPS = [
  { value: 'MOTHER', label: 'Mẹ' },
  { value: 'FATHER', label: 'Bố' },
  { value: 'GUARDIAN', label: 'Người giám hộ' },
]

function suggestCode(prefix, len = 6) {
  return `${prefix}${String(Date.now()).slice(-len)}`
}

function sourceLabel(code) {
  return SOURCES.find((s) => s.value === code)?.label || code || '—'
}

function fmtViPercent(num) {
  const n = Number(num)
  if (!Number.isFinite(n)) return '—'
  return `${n.toLocaleString('vi-VN', { minimumFractionDigits: 0, maximumFractionDigits: 1 })}%`
}

function computeAge(dobStr) {
  if (!dobStr) return null
  const dt = new Date(dobStr)
  if (Number.isNaN(dt.getTime())) return null
  const today = new Date()
  let age = today.getFullYear() - dt.getFullYear()
  const monthDiff = today.getMonth() - dt.getMonth()
  if (monthDiff < 0 || (monthDiff === 0 && today.getDate() < dt.getDate())) age -= 1
  return age >= 0 && age <= 25 ? age : null
}

function levelGroupKey(level) {
  const code = String(level?.code || level?.name || '').toUpperCase()
  if (code.includes('KINDY')) return 'kindy'
  if (code.includes('TEEN')) return 'teen'
  if (code.includes('KID')) return 'kid'
  return ''
}

function suggestLevelByAge(age, levels) {
  if (age == null || !levels.length) return null
  return (
    levels.find((lv) => {
      const minA = lv.min_age != null ? Number(lv.min_age) : null
      const maxA = lv.max_age != null ? Number(lv.max_age) : null
      return minA != null && maxA != null && age >= minA && age <= maxA
    }) || null
  )
}

function evaluateLeadPotential(lead, { channelRates, levelDemandRates, levels, courses, classes }) {
  const age = computeAge(lead.child_dob)
  const ageMatchedLevel = suggestLevelByAge(age, levels)
  const targetLevel = lead.interested_level || ageMatchedLevel
  const groupKey = levelGroupKey(targetLevel)

  const channelRate = channelRates[lead.source] ?? DEFAULT_CHANNEL_RATES[lead.source] ?? 50
  const levelRate = groupKey && levelDemandRates[groupKey] ? levelDemandRates[groupKey] : null

  let score = levelRate != null ? channelRate * 0.72 + levelRate * 0.28 : channelRate
  if (lead.status === 'TESTED') {
    score += lead.placement_score != null && Number(lead.placement_score) >= 6.5 ? 16 : 9
  } else if (lead.status === 'CONTACTED') {
    score += 5
  } else if (lead.status === 'NEW' && lead.child_dob && lead.interested_level) {
    score += 3
  }
  const pct = Math.max(18, Math.min(96, Math.round(score)))

  let tierLabel = `Cần tư vấn thêm · ${pct}%`
  let tierTone = 'gray'
  let tierCode = 'low'
  if (lead.status === 'ENROLLED') {
    tierLabel = 'Đã chốt ghi danh'
    tierTone = 'green'
    tierCode = 'enrolled'
  } else if (lead.status === 'LOST') {
    tierLabel = 'Cần kết nối lại'
    tierTone = 'gray'
    tierCode = 'lost'
  } else if (pct >= 65) {
    tierLabel = `Tiềm năng cao · ${pct}%`
    tierTone = 'green'
    tierCode = 'high'
  } else if (pct >= 48) {
    tierLabel = `Trung bình · ${pct}%`
    tierTone = 'amber'
    tierCode = 'medium'
  }

  // Tìm lớp phù hợp theo cấp độ (ưu tiên khớp chính xác levelId -> cùng nhóm lớp sắp khai giảng / còn chỗ)
  const matchingCourseIds = new Set(
    targetLevel
      ? courses.filter((c) => Number(c.levelId) === Number(targetLevel.id)).map((c) => Number(c.id))
      : [],
  )
  let candidateClasses = classes.filter(
    (cls) =>
      (cls.status === 'soon' || cls.status === 'open') &&
      Number(cls.cap) > Number(cls.size) &&
      (matchingCourseIds.size ? matchingCourseIds.has(Number(cls.sqlCourseId)) : groupKey && cls.courseId === groupKey),
  )
  if (!candidateClasses.length && groupKey) {
    candidateClasses = classes.filter(
      (cls) => (cls.status === 'soon' || cls.status === 'open') && Number(cls.cap) > Number(cls.size) && cls.courseId === groupKey,
    )
  }
  candidateClasses.sort((a, b) => {
    if (a.status === 'soon' && b.status !== 'soon') return -1
    if (b.status === 'soon' && a.status !== 'soon') return 1
    return (Number(b.cap) - Number(b.size)) - (Number(a.cap) - Number(a.size))
  })
  const bestClass = candidateClasses[0] || null
  const seatsLeft = bestClass ? Math.max(0, Number(bestClass.cap) - Number(bestClass.size)) : 0

  let classHint = ''
  if (bestClass) {
    classHint = bestClass.status === 'soon'
      ? `Phù hợp lớp ${bestClass.name} sắp khai giảng (còn ${seatsLeft} chỗ)`
      : `Phù hợp lớp ${bestClass.name} đang mở (còn ${seatsLeft} chỗ)`
  } else if (targetLevel) {
    classHint = `Các lớp cấp ${targetLevel.name} đang đủ chỗ — cân nhắc gom danh sách mở lớp mới`
  } else if (age != null) {
    classHint = `Trẻ ${age} tuổi — nên hẹn kiểm tra đầu vào để xếp đúng cấp độ`
  } else {
    classHint = 'Cần bổ sung ngày sinh & cấp độ để gợi ý lớp chính xác'
  }

  let nextAction = ''
  if (lead.status === 'ENROLLED') {
    nextAction = 'Đã hoàn tất chuyển sang hồ sơ học viên chính thức'
  } else if (lead.status === 'TESTED') {
    nextAction = 'Ưu tiên chốt ghi danh & xếp lớp trong 24h'
  } else if (lead.status === 'NEW') {
    nextAction = tierCode === 'high' ? 'Ưu tiên gọi trong 24h & hẹn kiểm tra đầu vào' : 'Liên hệ tư vấn lộ trình & mời học thử'
  } else if (lead.status === 'CONTACTED') {
    nextAction = 'Mời làm kiểm tra đầu vào để xác định lớp phù hợp'
  } else {
    nextAction = 'Gửi thông tin lịch khai giảng & ưu đãi kỳ mới'
  }

  return {
    age,
    ageMatchedLevel,
    targetLevel,
    channelRate,
    pct,
    tierCode,
    tierLabel,
    tierTone,
    bestClass,
    seatsLeft,
    classHint,
    nextAction,
  }
}

export default function LeadsTab({ admissions = {} }) {
  const { t: uiT } = useUiLanguage()

  const { notify } = useManager()
  const [items, setItems] = useState([])
  const [totalCount, setTotalCount] = useState(0)
  const [levels, setLevels] = useState([])
  const [classes, setClasses] = useState([])
  const [courses, setCourses] = useState([])
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [converting, setConverting] = useState(null)

  const loadReferenceData = useCallback(async () => {
    try {
      const [levelRes, classRes, catalogRes] = await Promise.all([
        getLevels().catch(() => []),
        getClasses().catch(() => []),
        getCatalog().catch(() => ({ courses: [] })),
      ])
      if (Array.isArray(levelRes)) setLevels(levelRes)
      if (Array.isArray(classRes)) setClasses(classRes)
      if (Array.isArray(catalogRes?.courses)) setCourses(catalogRes.courses)
    } catch {
      /* Giữ nguyên danh mục rỗng nếu chưa tải được */
    }
  }, [])

  const loadLeads = useCallback(async (searchValue = query, statusValue = statusFilter) => {
    setLoading(true)
    try {
      const params = { page: 1, page_size: 100 }
      if (searchValue.trim()) params.q = searchValue.trim()
      if (statusValue) params.status = statusValue
      const res = await getAdmissionLeads(params)
      const list = Array.isArray(res?.items) ? res.items : []
      setItems(list)
      setTotalCount(Number(res?.pagination?.total ?? list.length))
    } catch (err) {
      notify(operationError(err))
    } finally {
      setLoading(false)
    }
  }, [notify])

  useEffect(() => { loadReferenceData() }, [loadReferenceData])

  useEffect(() => {
    const timer = setTimeout(() => { loadLeads(query, statusFilter) }, 180)
    return () => clearTimeout(timer)
  }, [query, statusFilter, loadLeads])

  const channelRates = useMemo(() => {
    const map = { ...DEFAULT_CHANNEL_RATES }
    for (const item of admissions?.SOURCES_CONVERSION || []) {
      if (item?.code && item?.value != null) map[item.code] = Number(item.value)
    }
    return map
  }, [admissions?.SOURCES_CONVERSION])

  const levelDemandRates = useMemo(() => {
    const map = {}
    for (const item of admissions?.LEVELS_DEMAND || []) {
      const key = String(item?.levelName || '').trim().toLowerCase()
      if (key && item?.conversionRatePct != null) map[key] = Number(item.conversionRatePct)
    }
    return map
  }, [admissions?.LEVELS_DEMAND])

  const aiContext = useMemo(
    () => ({ channelRates, levelDemandRates, levels, courses, classes }),
    [channelRates, levelDemandRates, levels, courses, classes],
  )

  const enrichedItems = useMemo(
    () => items.map((lead) => ({ ...lead, ai: evaluateLeadPotential(lead, aiContext) })),
    [items, aiContext],
  )

  const prioritySummary = useMemo(() => {
    const openLeads = enrichedItems.filter((item) => !['ENROLLED', 'LOST'].includes(item.status))
    const highPotential = openLeads.filter((item) => item.ai.tierCode === 'high')
    const readyToConvert = enrichedItems.filter((item) => item.status === 'TESTED' && !item.student_id)
    const openClasses = classes.filter((c) => (c.status === 'open' || c.status === 'soon') && Number(c.cap) > Number(c.size))
    const totalSeats = openClasses.reduce((sum, c) => sum + Math.max(0, Number(c.cap) - Number(c.size)), 0)
    const topSources = [...(admissions?.SOURCES_CONVERSION || [])]
      .sort((a, b) => Number(b.value || 0) - Number(a.value || 0))
      .slice(0, 2)
    const topLevels = [...(admissions?.LEVELS_DEMAND || [])]
      .sort((a, b) => Number(b.conversionRatePct || 0) - Number(a.conversionRatePct || 0))
      .slice(0, 2)

    const insights = []
    if (readyToConvert.length > 0) {
      const names = readyToConvert.slice(0, 3).map((l) => l.child_full_name).join(', ')
      insights.push(
        `Có ${readyToConvert.length} học viên đã hoàn thành kiểm tra đầu vào (${names}${readyToConvert.length > 3 ? '…' : ''}) — nên chốt ghi danh và xếp lớp trong 24h để giữ chỗ.`,
      )
    }
    if (highPotential.length > 0) {
      insights.push(
        `Phát hiện ${highPotential.length} hồ sơ tiềm năng chuyển đổi cao (từ 65% trở lên) nên ưu tiên gọi tư vấn trước trong ngày hôm nay.`,
      )
    }
    if (topSources.length > 0) {
      insights.push(
        `Dữ liệu chuyển đổi lịch sử cho thấy kênh hiệu quả nhất là ${topSources.map((s) => `${s.label} (${fmtViPercent(s.value)})`).join(' và ')} — ưu tiên phản hồi nhanh các phụ huynh từ nhóm kênh này.`,
      )
    }
    if (openClasses.length > 0) {
      const sampleClasses = openClasses.slice(0, 3).map((c) => `${c.name} (còn ${Number(c.cap) - Number(c.size)} chỗ)`).join(', ')
      insights.push(
        `Trung tâm hiện còn ${totalSeats} chỗ trống tại ${openClasses.length} lớp đang nhận học viên: ${sampleClasses}${openClasses.length > 3 ? '…' : '.'}`,
      )
    }
    if (!enrichedItems.length && topLevels.length > 0) {
      insights.push(
        `Các nhóm cấp độ có nhu cầu và tỉ lệ chốt cao nhất là ${topLevels.map((lv) => `${lv.levelName} (${fmtViPercent(lv.conversionRatePct)})`).join(' và ')} — bấm "Thêm khách tư vấn" để hệ thống tự chấm điểm tiềm năng & gợi ý lớp phù hợp.`,
      )
    }

    return {
      openCount: openLeads.length,
      highCount: highPotential.length,
      readyCount: readyToConvert.length,
      openClassCount: openClasses.length,
      totalSeats,
      bestChannel: topSources[0] || null,
      insights,
    }
  }, [enrichedItems, classes, admissions?.SOURCES_CONVERSION, admissions?.LEVELS_DEMAND])

  const columns = [
    {
      key: 'child_full_name',
      label: 'Học viên & Mã hồ sơ',
      width: '17%',
      render: (r) => (
        <div>
          <strong>{r.child_full_name}</strong>
          <small className="u-faint" style={{ display: 'block' }}>
            {r.lead_code} · {r.child_dob ? <>{r.child_dob.split('-').reverse().join('/')}{r.ai.age != null && uiT(' ({0} tuổi)', undefined, { 0: r.ai.age })}</> : uiT("Chưa có ngày sinh")}
          </small>
        </div>
      ),
    },
    {
      key: 'guardian',
      label: 'Phụ huynh & Kênh',
      width: '16%',
      render: (r) => (
        <div>
          <div>{r.guardian_name}</div>
          <small className="u-faint" style={{ display: 'block' }}>{r.guardian_phone} · {uiT(sourceLabel(r.source))}</small>
        </div>
      ),
    },
    {
      key: 'level',
      label: 'Cấp độ & Đầu vào',
      width: '13%',
      render: (r) => (
        <div>
          <div>{r.interested_level?.name || (r.ai.ageMatchedLevel ? uiT('Gợi ý: {0}', undefined, { 0: r.ai.ageMatchedLevel.name }) : uiT('Chưa chọn'))}</div>
          {r.placement_score != null ? (
            <small className="u-faint">{uiT("Điểm đầu vào:")}{' '}<strong>{r.placement_score}/10</strong></small>
          ) : (
            <small className="u-faint">{uiT("Chưa kiểm tra đầu vào")}</small>
          )}
        </div>
      ),
    },
    {
      key: 'potential',
      label: 'Tiềm năng chuyển đổi',
      width: '14%',
      render: (r) => (
        <div>
          <Chip tone={r.ai.tierTone}>{r.ai.tierLabel}</Chip>
          <small className="u-faint" style={{ display: 'block', marginTop: 3 }}>{uiT("Kênh TB")}{' '}{fmtViPercent(r.ai.channelRate)}
          </small>
        </div>
      ),
    },
    {
      key: 'suggestion',
      label: 'Gợi ý lớp & Hành động',
      width: '19%',
      render: (r) => (
        <div style={{ whiteSpace: 'normal', lineHeight: 1.45 }}>
          <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--text)' }}>{r.ai.classHint}</div>
          <small className="u-faint" style={{ display: 'block', marginTop: 2 }}>{r.ai.nextAction}</small>
        </div>
      ),
    },
    {
      key: 'status',
      label: 'Trạng thái',
      width: '10%',
      render: (r) => {
        const meta = STATUS_META[r.status] || { label: r.status, tone: 'gray' }
        return <Chip tone={meta.tone}>{uiT(meta.label)}</Chip>
      },
    },
    {
      key: 'actions',
      label: 'Thao tác',
      width: '11%',
      render: (r) => (
        <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {r.status !== 'ENROLLED' && (
            <Btn size="sm" variant="soft" icon={Pencil} onClick={() => setEditing(r)}>{uiT("Cập nhật")}</Btn>
          )}
          {r.status === 'TESTED' && !r.student_id && (
            <Btn size="sm" icon={UserPlus} onClick={() => setConverting(r)}>{uiT("Chuyển HV")}</Btn>
          )}
          {r.status === 'ENROLLED' && (
            <span className="u-faint" style={{ fontSize: 11.5 }}>
              {r.converted_at ? uiT("Đã ghi danh {0}", undefined, { "0": r.converted_at.split('-').reverse().join('/') }) : uiT("Đã chuyển hồ sơ")}
            </span>
          )}
        </div>
      ),
    },
  ]

  return (
    <div className="u-page">
      <Card>
        <CardHead
          title={uiT("Ưu tiên tư vấn tuyển sinh hôm nay")}
          sub={uiT("Kết hợp dữ liệu chuyển đổi kênh tuyển sinh, độ tuổi học viên và chỗ trống thực tế tại các lớp để ưu tiên chốt ghi danh")}
        >
          <Chip tone="blue">
            <Sparkles size={12} style={{ marginRight: 4, verticalAlign: '-2px' }} />{uiT("Hỗ trợ gợi ý xếp lớp tự động")}</Chip>
        </CardHead>

        <div className="u-grid u-grid--4">
          <MiniStat
            label={uiT("Tổng hồ sơ khách tư vấn")}
            value={totalCount}
            delta={uiT("{0} hồ sơ đang theo dõi", undefined, { "0": prioritySummary.openCount })}
            accent="var(--primary)"
            lg
          />
          <MiniStat
            label={uiT("Nhóm tiềm năng cao")}
            value={prioritySummary.highCount}
            delta={prioritySummary.bestChannel ? uiT("Kênh mạnh nhất: {0} ({1})", undefined, { "0": prioritySummary.bestChannel.label, "1": fmtViPercent(prioritySummary.bestChannel.value) }) : uiT("Từ 65% chuyển đổi trở lên")}
            accent="var(--success-fill)"
            lg
          />
          <MiniStat
            label={uiT("Sẵn sàng chốt ghi danh")}
            value={prioritySummary.readyCount}
            delta={uiT("Đã có điểm kiểm tra đầu vào")}
            accent="var(--warning-fill)"
            lg
          />
          <MiniStat
            label={uiT("Chỗ trống sẵn sàng xếp lớp")}
            value={uiT("{0} chỗ", undefined, { "0": prioritySummary.totalSeats })}
            delta={uiT("Trên {0} lớp đang mở / sắp khai giảng", undefined, { "0": prioritySummary.openClassCount })}
            accent="#1a6fc9"
            lg
          />
        </div>

        <ActionInsightBox
          title={uiT("Gợi ý ưu tiên tư vấn hôm nay")}
          items={prioritySummary.insights}
          tone={prioritySummary.readyCount > 0 || prioritySummary.highCount > 0 ? 'amber' : 'teal'}
        />
      </Card>

      <Card>
        <CardHead
          title={uiT("Danh sách hồ sơ khách tư vấn")}
          sub={uiT("Tiếp nhận phụ huynh quan tâm, chấm điểm tiềm năng chuyển đổi, ghi nhận kiểm tra đầu vào và chuyển thành học viên chính thức")}
        >
          <Btn variant="soft" size="sm" icon={RefreshCw} onClick={() => loadLeads(query, statusFilter)} disabled={loading}>{uiT("Làm mới")}</Btn>
          <Btn size="sm" icon={Plus} onClick={() => setCreateOpen(true)}>{uiT("Thêm khách tư vấn")}</Btn>
        </CardHead>

        <div className="u-toolbar" style={{ marginBottom: 14 }}>
          <SearchBox value={query} onChange={setQuery} placeholder={uiT("Tìm mã hồ sơ, tên trẻ, phụ huynh, SĐT...")} />
          <Pills items={FILTER_OPTIONS} value={statusFilter} onChange={setStatusFilter} />
        </div>

        <DataTable
          columns={columns}
          rows={enrichedItems}
          rowKey="id"
          chevron={false}
          empty={loading ? uiT("Đang tải danh sách hồ sơ khách tư vấn...") : uiT("Chưa có hồ sơ khách tư vấn nào. Bấm \"Thêm khách tư vấn\" để tạo hồ sơ mới và xem gợi ý xếp lớp tự động.")}
        />
      </Card>

      {createOpen && (
        <CreateLeadModal
          levels={levels}
          aiContext={aiContext}
          onClose={() => setCreateOpen(false)}
          onSaved={() => {
            setCreateOpen(false)
            notify('Đã thêm hồ sơ khách tư vấn mới')
            loadLeads(query, statusFilter)
          }}
        />
      )}

      {editing && (
        <UpdateLeadModal
          lead={editing}
          levels={levels}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null)
            notify('Đã cập nhật trạng thái tư vấn')
            loadLeads(query, statusFilter)
          }}
        />
      )}

      {converting && (
        <ConvertLeadModal
          lead={converting}
          onClose={() => setConverting(null)}
          onConverted={(res) => {
            setConverting(null)
            notify(`Đã chuyển thành học viên chính thức (${res?.student?.student_code || 'thành công'})`)
            loadLeads(query, statusFilter)
          }}
        />
      )}
    </div>
  )
}

function CreateLeadModal({ levels, aiContext, onClose, onSaved }) {
  const { t: uiT } = useUiLanguage()

  const [form, setForm] = useState({
    lead_code: suggestCode('TV', 6),
    child_full_name: '',
    child_dob: '',
    guardian_name: '',
    guardian_phone: '',
    source: 'REFERRAL',
    interested_level_id: levels[0]?.id ? String(levels[0].id) : '',
    note: '',
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const livePreview = useMemo(() => {
    const selectedLv = levels.find((lv) => String(lv.id) === String(form.interested_level_id)) || null
    return evaluateLeadPotential(
      {
        child_dob: form.child_dob || null,
        source: form.source,
        interested_level: selectedLv,
        status: 'NEW',
        placement_score: null,
      },
      aiContext,
    )
  }, [form.child_dob, form.source, form.interested_level_id, levels, aiContext])

  async function submit(e) {
    e.preventDefault()
    setError('')
    if (!form.child_full_name.trim() || !form.guardian_name.trim()) {
      setError('Vui lòng nhập đầy đủ họ tên trẻ và họ tên phụ huynh.')
      return
    }
    if (!/^0\d{9}$/.test(form.guardian_phone.trim())) {
      setError('Số điện thoại phụ huynh phải gồm 10 chữ số bắt đầu bằng 0.')
      return
    }
    setSaving(true)
    try {
      await createAdmissionLead({
        lead_code: form.lead_code.trim().toUpperCase(),
        child_full_name: form.child_full_name.trim(),
        guardian_name: form.guardian_name.trim(),
        guardian_phone: form.guardian_phone.trim(),
        source: form.source,
        child_dob: form.child_dob || null,
        interested_level_id: form.interested_level_id ? Number(form.interested_level_id) : null,
        note: form.note.trim() || null,
      })
      onSaved()
    } catch (err) {
      setError(operationError(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog
      title={uiT("Thêm hồ sơ khách tư vấn")}
      subtitle={uiT("Lưu thông tin phụ huynh và học viên tiềm năng ở trạng thái Mới tiếp nhận")}
      onClose={onClose}
      size="md"
    >
      <form onSubmit={submit} noValidate>
        <div className="u-form">
          <TextField
            label={uiT("Mã hồ sơ")}
            icon={Hash}
            required
            maxLength={20}
            value={form.lead_code}
            onChange={(e) => setForm({ ...form, lead_code: e.target.value })}
            placeholder="VD: TV123456"
          />
          <SelectField
            label={uiT("Kênh tiếp nhận")}
            icon={Megaphone}
            required
            value={form.source}
            onChange={(e) => setForm({ ...form, source: e.target.value })}
            options={SOURCES}
          />
          <TextField
            label={uiT("Họ và tên trẻ")}
            icon={User}
            required
            maxLength={100}
            value={form.child_full_name}
            onChange={(e) => setForm({ ...form, child_full_name: e.target.value })}
            placeholder={uiT("VD: Nguyễn Minh Khôi")}
          />
          <TextField
            label={uiT("Ngày sinh của trẻ")}
            icon={Calendar}
            type="date"
            value={form.child_dob}
            onChange={(e) => {
              const dob = e.target.value
              const age = computeAge(dob)
              const matched = suggestLevelByAge(age, levels)
              setForm((prev) => ({
                ...prev,
                child_dob: dob,
                interested_level_id: matched ? String(matched.id) : prev.interested_level_id,
              }))
            }}
            hint={livePreview.age != null ? uiT("Độ tuổi hiện tại: {0} tuổi", undefined, { "0": livePreview.age }) : uiT("Hệ thống tự gợi ý cấp độ theo tuổi")}
          />
          <TextField
            label={uiT("Họ tên phụ huynh")}
            icon={User}
            required
            maxLength={100}
            value={form.guardian_name}
            onChange={(e) => setForm({ ...form, guardian_name: e.target.value })}
            placeholder={uiT("VD: Nguyễn Văn Hùng")}
          />
          <TextField
            label={uiT("SĐT phụ huynh")}
            icon={Phone}
            required
            maxLength={10}
            inputMode="numeric"
            value={form.guardian_phone}
            onChange={(e) => setForm({ ...form, guardian_phone: e.target.value })}
            placeholder="09xxxxxxxx"
          />
          <SelectField
            label={uiT("Cấp độ quan tâm")}
            icon={GraduationCap}
            full
            value={form.interested_level_id}
            onChange={(e) => setForm({ ...form, interested_level_id: e.target.value })}
            placeholder={uiT("-- Chưa xác định --")}
            options={levels.map((lv) => ({
              value: String(lv.id),
              label: `${lv.name} (${lv.code}${lv.min_age != null && lv.max_age != null ? ` · ${lv.min_age}–${lv.max_age} tuổi` : ''})`,
            }))}
          />
          <TextAreaField
            label={uiT("Ghi chú tư vấn")}
            full
            rows={2}
            maxLength={500}
            value={form.note}
            onChange={(e) => setForm({ ...form, note: e.target.value })}
            placeholder={uiT("Nhu cầu lịch học, khung giờ mong muốn hoặc lưu ý của phụ huynh...")}
          />
        </div>

        <div style={{ marginTop: 14 }}>
          <Notice tone="blue" title={uiT("Đánh giá nhanh: {0}", undefined, { "0": livePreview.tierLabel })}>
            <p style={{ margin: '2px 0 0', fontSize: 12.5 }}>
              {livePreview.classHint} · {livePreview.nextAction}.
            </p>
          </Notice>
        </div>

        {error && (
          <div style={{ marginTop: 12 }}>
            <Notice tone="red" title={uiT("Chưa thể lưu hồ sơ")}>
              <p role="alert" style={{ margin: 0 }}>{uiT(error)}</p>
            </Notice>
          </div>
        )}

        <div className="u-modal__foot">
          <Btn variant="muted" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
          <Btn type="submit" size="sq" icon={Save} disabled={saving}>
            {saving ? uiT("Đang lưu...") : uiT("Lưu hồ sơ tư vấn")}
          </Btn>
        </div>
      </form>
    </Dialog>
  )
}

function UpdateLeadModal({ lead, levels, onClose, onSaved }) {
  const { t: uiT } = useUiLanguage()

  const allowedStatuses = ALLOWED_NEXT_STATUS[lead.status] || [lead.status]
  const [form, setForm] = useState({
    status: lead.status,
    placement_score: lead.placement_score != null ? String(lead.placement_score) : '',
    child_dob: lead.child_dob || '',
    interested_level_id: lead.interested_level?.id ? String(lead.interested_level.id) : '',
    note: lead.note || '',
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  async function submit(e) {
    e.preventDefault()
    setError('')
    const payload = {
      status: form.status,
      child_dob: form.child_dob || null,
      interested_level_id: form.interested_level_id ? Number(form.interested_level_id) : null,
      note: form.note.trim() || null,
    }
    if (form.status === 'TESTED') {
      const score = Number(form.placement_score)
      if (form.placement_score === '' || Number.isNaN(score) || score < 0 || score > 10) {
        setError('Trạng thái Đã kiểm tra đầu vào bắt buộc nhập điểm đầu vào từ 0 đến 10.')
        return
      }
      payload.placement_score = Math.round(score * 10) / 10
    } else if (form.status === 'CONTACTED' && lead.placement_score != null) {
      payload.placement_score = null
    }
    setSaving(true)
    try {
      await updateAdmissionLead(lead.id, payload)
      onSaved()
    } catch (err) {
      setError(operationError(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog
      title={uiT("Cập nhật hồ sơ {0}", undefined, { "0": lead.lead_code })}
      subtitle={uiT("{0} · Phụ huynh: {1}", undefined, { "0": lead.child_full_name, "1": lead.guardian_name })}
      onClose={onClose}
      size="md"
    >
      <form onSubmit={submit} noValidate>
        <div className="u-form">
          <SelectField
            label={uiT("Trạng thái tư vấn")}
            icon={Sparkles}
            required
            value={form.status}
            onChange={(e) => setForm({ ...form, status: e.target.value })}
            options={allowedStatuses.map((st) => ({ value: st, label: STATUS_META[st]?.label || st }))}
          />
          <TextField
            label={uiT("Điểm kiểm tra đầu vào (0–10)")}
            icon={Award}
            type="number"
            min={0}
            max={10}
            step={0.5}
            disabled={form.status !== 'TESTED'}
            value={form.placement_score}
            onChange={(e) => setForm({ ...form, placement_score: e.target.value })}
            placeholder={form.status === 'TESTED' ? 'VD: 7.5' : uiT("Chọn \"Đã kiểm tra đầu vào\"")}
          />
          <TextField
            label={uiT("Ngày sinh của trẻ")}
            icon={Calendar}
            type="date"
            value={form.child_dob}
            onChange={(e) => setForm({ ...form, child_dob: e.target.value })}
          />
          <SelectField
            label={uiT("Cấp độ quan tâm")}
            icon={GraduationCap}
            value={form.interested_level_id}
            onChange={(e) => setForm({ ...form, interested_level_id: e.target.value })}
            placeholder={uiT("-- Chưa chọn --")}
            options={levels.map((lv) => ({ value: String(lv.id), label: `${lv.name} (${lv.code})` }))}
          />
          <TextAreaField
            label={uiT("Ghi chú tư vấn")}
            full
            rows={3}
            maxLength={500}
            value={form.note}
            onChange={(e) => setForm({ ...form, note: e.target.value })}
          />
        </div>

        {error && (
          <div style={{ marginTop: 10 }}>
            <Notice tone="red" title={uiT("Chưa thể cập nhật")}>
              <p role="alert" style={{ margin: 0 }}>{uiT(error)}</p>
            </Notice>
          </div>
        )}

        <div className="u-modal__foot">
          <Btn variant="muted" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
          <Btn type="submit" size="sq" icon={Save} disabled={saving}>
            {saving ? uiT("Đang lưu...") : uiT("Lưu cập nhật")}
          </Btn>
        </div>
      </form>
    </Dialog>
  )
}

function ConvertLeadModal({ lead, onClose, onConverted }) {
  const { t: uiT } = useUiLanguage()

  const todayIso = new Date().toISOString().slice(0, 10)
  const [form, setForm] = useState({
    student_code: suggestCode('HV', 6),
    english_name: '',
    enrolled_at: todayIso,
    guardian_relationship: 'MOTHER',
    guardian_email: '',
    guardian_address: '',
    note: lead.note || '',
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  const missingInfo = !lead.child_dob || !lead.interested_level?.id || lead.placement_score == null

  async function submit(e) {
    e.preventDefault()
    setError('')
    setSaving(true)
    try {
      const payload = {
        student_code: form.student_code.trim().toUpperCase(),
        enrolled_at: form.enrolled_at,
        guardian_relationship: form.guardian_relationship,
      }
      if (form.english_name.trim()) payload.english_name = form.english_name.trim()
      if (form.guardian_email.trim()) payload.guardian_email = form.guardian_email.trim()
      if (form.guardian_address.trim()) payload.guardian_address = form.guardian_address.trim()
      if (form.note.trim()) payload.note = form.note.trim()
      const res = await convertAdmissionLead(lead.id, payload)
      onConverted(res)
    } catch (err) {
      setError(operationError(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <Dialog
      title={uiT("Chuyển thành học sinh chính thức")}
      subtitle={uiT("{0} · Điểm đầu vào {1}/10", undefined, { "0": lead.child_full_name, "1": lead.placement_score ?? '—' })}
      onClose={onClose}
      size="md"
    >
      <form onSubmit={submit} noValidate>
        {missingInfo && (
          <div style={{ marginBottom: 14 }}>
            <Notice tone="amber" title={uiT("Thiếu thông tin bắt buộc trước khi ghi danh")}>
              <p style={{ margin: 0 }}>{uiT("Hồ sơ cần có đầy đủ ngày sinh, cấp độ quan tâm và điểm kiểm tra đầu vào. Hãy bấm \"Cập nhật\" trước khi chuyển học viên.")}</p>
            </Notice>
          </div>
        )}

        <div className="u-form">
          <TextField
            label={uiT("Mã học viên mới")}
            icon={Hash}
            required
            maxLength={10}
            value={form.student_code}
            onChange={(e) => setForm({ ...form, student_code: e.target.value })}
            hint={uiT("Từ 2–10 ký tự (chữ & số)")}
          />
          <TextField
            label={uiT("Ngày nhập học")}
            icon={Calendar}
            type="date"
            required
            max={todayIso}
            value={form.enrolled_at}
            onChange={(e) => setForm({ ...form, enrolled_at: e.target.value })}
          />
          <TextField
            label={uiT("Tên tiếng Anh (tùy chọn)")}
            icon={User}
            maxLength={50}
            value={form.english_name}
            onChange={(e) => setForm({ ...form, english_name: e.target.value })}
            placeholder="VD: Kevin"
          />
          <SelectField
            label={uiT("Quan hệ phụ huynh ({0})", undefined, { "0": lead.guardian_name })}
            icon={User}
            required
            value={form.guardian_relationship}
            onChange={(e) => setForm({ ...form, guardian_relationship: e.target.value })}
            options={RELATIONSHIPS}
          />
          <TextField
            label={uiT("Email phụ huynh (tùy chọn)")}
            icon={Mail}
            type="email"
            maxLength={150}
            value={form.guardian_email}
            onChange={(e) => setForm({ ...form, guardian_email: e.target.value })}
            placeholder="phuhuynh@email.com"
          />
          <TextField
            label={uiT("Địa chỉ (tùy chọn)")}
            icon={MapPin}
            maxLength={255}
            value={form.guardian_address}
            onChange={(e) => setForm({ ...form, guardian_address: e.target.value })}
            placeholder={uiT("Số nhà, phường/xã, quận/huyện...")}
          />
          <TextAreaField
            label={uiT("Ghi chú hồ sơ học viên")}
            full
            rows={2}
            maxLength={500}
            value={form.note}
            onChange={(e) => setForm({ ...form, note: e.target.value })}
          />
        </div>

        {error && (
          <div style={{ marginTop: 12 }}>
            <Notice tone="red" title={uiT("Chưa thể chuyển học viên")}>
              <p role="alert" style={{ margin: 0 }}>{uiT(error)}</p>
            </Notice>
          </div>
        )}

        <div className="u-modal__foot">
          <Btn variant="muted" size="sq" onClick={onClose}>{uiT("Hủy")}</Btn>
          <Btn type="submit" size="sq" icon={UserPlus} disabled={saving || missingInfo}>
            {saving ? uiT("Đang chuyển hồ sơ...") : uiT("Xác nhận chuyển học viên")}
          </Btn>
        </div>
      </form>
    </Dialog>
  )
}
