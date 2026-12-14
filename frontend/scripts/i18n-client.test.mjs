import assert from 'node:assert/strict'
import { after, afterEach, before, test } from 'node:test'
import { JSDOM } from 'jsdom'
import React, { act } from 'react'
import { MemoryRouter, Link, Route, Routes } from 'react-router-dom'
import { createServer } from 'vite'

let server, dom, createRoot, language, Toggle, Sidebar, Header, ManagerProvider, Announcement, Fields, FormModal, api
let root, host, requests
const h=React.createElement
const account={id:1,username:'manager',full_name:'Nam',role:{code:'MANAGER'},email:'nam@example.com',created_at:'2026-01-01'}
const teacherAccount={...account,username:'gvvn01',full_name:'Nhã Uyên',role:{code:'LECTURER'}}
const rawTitle='Tổng quan · Thông báo riêng của Nam'
const rawContent='Nội dung do phụ huynh nhập: Đang học, Đã xác nhận, Quản lý.'
const announcement={
  item:{title:rawTitle,content:rawContent,status:'sent',audience:'Toàn trung tâm',meta:'Toàn trung tâm · Trong ứng dụng',sender:'Nam',important:true,total:2,readCount:1,read:50},
  recipients:[{id:'r1',name:'Nam',className:'Lớp tiếng Anh của Nam',at:'12/12/2026',read:true}],
  replies:[{id:'p1',name:'Nam',at:'12/12/2026',text:'Đã xác nhận là nội dung tôi tự viết'}],files:[],
}
const report={
  period:'2026-09',periodType:'month',periodLabel:'Tháng 09/2026',startDate:'2026-09-01',endDate:'2026-09-30',dataAsOf:'2026-12-12',availablePeriods:{months:['2026-09']},
  academic:{activeStudents:386,totalClasses:15,fillRatePct:85,attendanceRatePct:90,presentCount:1000,totalAttendanceRecords:1100,excusedCount:60,unexcusedCount:40,classDistribution:[{groupCode:'KID',groupName:'KID',classCount:8,studentCount:211,capacity:240,fillRatePct:88}]},
  tuition:{verifiedCollectedVnd:310000000,pendingVerificationVnd:23600000,totalUnpaidDebtVnd:75000000,unpaidStudents:74,overdueDebtVnd:74000000,overdueStudents:74,riskCount:0,riskList:[]},
  finance:{incomeVnd:310000000,expenseVnd:96410000,netVnd:213590000,expenseRatioPct:31.1,expenseBreakdown:['Lương & Thưởng GV VN','Thuê mặt bằng','Lương GV Nước ngoài','Lương Trợ giảng TA','Marketing & Sự kiện','Điện, Nước, Internet','Dọn vệ sinh','Đồ văn phòng & In ấn'].map(category=>({category,amountVnd:1000000,sharePct:12.5})),monthlySeries:[{month:'2026-09',incomeVnd:310000000,expenseVnd:96410000,netVnd:213590000,ratioPct:31.1}],cashflowAlert:{level:'GREEN',title:'Thu – Chi kỳ đang xem nằm trong ngưỡng an toàn',message:'Kỳ Tháng 09/2026 có tỷ lệ Chi/Thu thực tế đạt 31.1% (dưới ngưỡng 80%), chênh lệch dương 213.590.000đ.'}},
  admissions:{retentionRatePct:70,conversionRateText:'55%',dropoutRiskCount:1,dropoutRatePct:5,forecastNextMonthNew:30,forecast3MonthsNew:100,sources:[{label:'Giới thiệu từ phụ huynh/học viên',value:70,enrolled:7,leadCount:10}],dropoutRiskSample:[{name:'Nam',level:'Cao',probPct:80,why:'Quy tắc hỗ trợ: đi học 60% trong 10 buổi đã ghi nhận; học phí quá hạn 35 ngày. Đây là chỉ báo kiểm tra, không phải xác suất nghỉ học.'}]},
}
const family={
  hocVien:[{ma:'HS001',maSo:'HS001',ten:'Nam'}],ghiDanh:[],thongBao:[],
  khoaHoc:[{ma:'C1',ten:'Thông báo'}],
  hoaDon:[{ma:'HD001',maHocVien:'HS001',maKhoa:'C1',tieuDe:'HD001',kyHocPhi:'2026-09',soTien:1200000,soTienDaThanhToan:1200000,soTienGoc:1400000,soTienGiamTru:200000,conLai:0,soDotDaDong:2,hanThanhToan:'2026-09-10',ngayThanhToan:'2026-09-05',phuongThuc:'chuyenKhoan',trangThai:'daThanhToan',maGiaoDich:'PAY001'}],
}
const teachingClasses=[{id:'CLASS-1',name:'KID 1A',canEdit:true},{id:'CLASS-2',name:'KID 1B',canEdit:true}]

before(async()=>{
  dom=new JSDOM('<!doctype html><html><body></body></html>',{url:'http://127.0.0.1:5173/thongbao/2',pretendToBeVisual:true})
  for(const key of ['window','document','localStorage','HTMLElement','HTMLInputElement','HTMLSelectElement','Element','Node','Event','MouseEvent','MutationObserver','FormData'])Object.defineProperty(globalThis,key,{value:dom.window[key],configurable:true,writable:true})
  Object.defineProperty(globalThis,'navigator',{value:dom.window.navigator,configurable:true})
  globalThis.IS_REACT_ACT_ENVIRONMENT=true
  ;({createRoot}=await import('react-dom/client'))
  server=await createServer({server:{middlewareMode:true,ws:false},appType:'custom',logLevel:'error'})
  language=await server.ssrLoadModule('/src/i18n/LanguageContext.jsx')
  ;({default:Toggle}=await server.ssrLoadModule('/src/i18n/LanguageToggle.jsx'))
  ;({default:Sidebar}=await server.ssrLoadModule('/src/components/Manager/layout/Sidebar.jsx'))
  ;({default:Header}=await server.ssrLoadModule('/src/components/Manager/layout/Header.jsx'))
  ;({ManagerProvider}=await server.ssrLoadModule('/src/components/Manager/layout/ManagerContext.jsx'))
  ;({default:Announcement}=await server.ssrLoadModule('/src/components/Manager/components/ThongBao/ChiTietThongBao.jsx'))
  Fields=await server.ssrLoadModule('/src/common/ui/Fields.jsx')
  ;({default:FormModal}=await server.ssrLoadModule('/src/common/ui/FormModal.jsx'))
  ;({default:api}=await server.ssrLoadModule('/src/api/client.js'))
  api.defaults.adapter=async config=>{
    requests.push({method:config.method,url:config.url,data:config.data})
    let data
    const isTeacherSession=config.headers.Authorization==='Bearer test-teacher-token'
    if(config.url==='/auth/me')data=structuredClone(isTeacherSession?teacherAccount:account)
    else if(config.url==='/auth/login')data={access_token:'test-teacher-token',user:structuredClone(teacherAccount)}
    else if(config.url==='/notifications')data={items:[]}
    else if(config.url==='/manager/announcements/2')data=structuredClone(announcement)
    else if(config.url==='/manager/reports/summary')data=structuredClone(report)
    else if(config.url==='/manager/dashboard')data={students:386,classes:[],overdue:74100000,overdueStudents:74,requests:[],recent:[],alert:{title:'74 học viên có cảnh báo học phí quá hạn cần rà soát',detail:'Tổng công nợ liên quan 74,100,000 VND · Ví dụ: Nam (HS001). Nhấn Xem chi tiết để đối soát và nhắc học phí trong ứng dụng.'}}
    else if(config.url==='/student-portal/bootstrap')data=structuredClone(family)
    else if(config.url==='/lecturer/classes')data=isTeacherSession?[]:structuredClone(teachingClasses)
    else if(config.url==='/lecturer/sessions')data=[]
    else if(config.url==='/lecturer/documents'&&isTeacherSession)data=[]
    else if(config.url.startsWith('/lecturer/classes/')&&config.url.endsWith('/grades'))data={status:config.url.includes('CLASS-2')?'published':'draft',rows:[{studentId:'HS001',name:'Nam',scores:[7,8,8,9]}]}
    else if(config.url.startsWith('/lecturer/classes/')&&config.url.endsWith('/students'))data=[{id:'HS001',name:'Nam'}]
    else if(config.url==='/assistant/workspace')data={classes:[{id:'C1',name:'Thông báo'}],grants:[{id:'G1',classId:'C1',state:'open',pending:false,title:'Kiểm tra giữa kỳ',teacher:'Nam',opensAt:'2026-12-01T08:00:00+07:00',closesAt:'2026-12-31T18:00:00+07:00'}],periods:[],requests:[],submissions:[]}
    else throw Error('Unexpected network request: '+config.method+' '+config.url)
    return {status:200,statusText:'OK',headers:{},config,data}
  }
})
afterEach(async()=>{
  if(root)await act(async()=>root.unmount())
  root=null;host?.remove();localStorage.clear();document.body.innerHTML=''
})
after(async()=>{await server?.close();dom.window.close();delete globalThis.IS_REACT_ACT_ENVIRONMENT})
async function mount(child,initialLanguage){
  requests=[];host=document.createElement('div');document.body.append(host);root=createRoot(host)
  await act(async()=>root.render(h(language.LanguageProvider,{initialLanguage},child)))
}
async function click(button){assert.ok(button,'Button must exist');await act(async()=>button.dispatchEvent(new window.MouseEvent('click',{bubbles:true,cancelable:true,button:0})))}
const choose=code=>click([...document.querySelectorAll('.language-toggle button')].find(b=>b.textContent===code))

test('a student with no recorded attendance shows the waiting state instead of risk percentages in VI and EN', async()=>{
  const {default:StudentAiEvaluationCard}=await server.ssrLoadModule('/src/components/Manager/components/HocVien/StudentAiEvaluationCard.jsx')
  const evaluation={found:true,available:false,insufficientAttendance:true}
  await mount(h(MemoryRouter,null,h(React.Fragment,null,h(Toggle),h(StudentAiEvaluationCard,{evaluation}))), 'vi')
  assert.match(host.textContent,/Chưa đủ dữ liệu đánh giá/)
  assert.doesNotMatch(host.textContent,/d+(?:[.,]d+)?%/)
  await choose('EN')
  assert.match(host.textContent,/Not enough data to assess/)
  assert.doesNotMatch(host.textContent,/d+(?:[.,]d+)?%/)
})

test('the teacher overview shows Teacher under Nhã Uyên in VI and EN and preserves the LECTURER session', async()=>{
  const {default:Login}=await server.ssrLoadModule('/src/pages/LoginPage.jsx')
  const {default:TeacherLayout}=await server.ssrLoadModule('/src/components/Lecturer/layout/bocuc.jsx')
  const {default:TeacherOverview}=await server.ssrLoadModule('/src/components/Lecturer/components/tongquan/index.jsx')
  await mount(h(MemoryRouter,{initialEntries:['/login']},h(Routes,null,
    h(Route,{path:'/login',element:h(Login)}),
    h(Route,{path:'/lecturer',element:h(TeacherLayout)},h(Route,{path:'tongquan',element:h(TeacherOverview)})))), 'vi')
  assert([...host.querySelectorAll('.roles .role strong')].some(label=>label.textContent==='Teacher'))
  await choose('EN')
  assert([...host.querySelectorAll('.roles .role strong')].some(label=>label.textContent==='Teacher'))
  const values={ username:'gvvn01',password:'fixture-password',captcha:host.querySelector('.captcha__code').textContent }
  const set=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set
  await act(async()=>{
    for(const [name,value] of Object.entries(values)){
      const input=host.querySelector(`input[name="${name}"]`)
      set.call(input,value)
      input.dispatchEvent(new window.Event('input',{bubbles:true}))
    }
  })
  await click(host.querySelector('button[type="submit"]'))
  assert.deepEqual(requests.filter(r=>r.method==='post').map(r=>[r.method,r.url,JSON.parse(r.data)]),[
    ['post','/auth/login',{username:'gvvn01',password:'fixture-password'}]
  ])
  assert.ok(requests.some(r=>r.method==='get'&&r.url==='/lecturer/classes'))
  assert.equal(JSON.parse(localStorage.getItem('neko-auth-user')).role,'Lecturer')
  for(const code of ['EN','VI','EN']){
    await choose(code)
    assert.equal(host.querySelector('.lc-header .user strong').textContent,'Nhã Uyên')
    assert.equal(host.querySelector('.lc-header .user small').textContent,'Teacher')
    assert.equal(host.querySelector('.lc-sidebar .sidebar__role strong').textContent,code==='EN'?'Teacher':'Giảng viên')
    assert.doesNotMatch(host.textContent,/\bLecturers?\b/i)
  }
})

test('clicking EN updates the real notification detail, sidebar, header and table immediately; VI restores them',async()=>{
  const original=JSON.stringify(announcement)
  await mount(h(MemoryRouter,{initialEntries:['/thongbao/2']},h(ManagerProvider,{initialUser:{id:'1',name:'Nam',role:'Manager'}},h(Routes,null,h(Route,{path:'/thongbao/:id',element:h(React.Fragment,null,h(Sidebar),h(Header),h(Announcement))})))))
  assert.equal(document.documentElement.lang,'vi')
  assert.match(host.textContent,/Chi tiết thông báo/)
  assert.match(host.textContent,/Phản hồi từ phụ huynh/)
  const requestCount=requests.length
  await choose('EN')
  assert.equal(document.documentElement.lang,'en')
  assert.equal(localStorage.getItem('neko_edu_lang'),'en')
  assert.equal(document.querySelector('.language-toggle button[lang="en"]').getAttribute('aria-pressed'),'true')
  assert.match(document.querySelector('.sidebar').textContent,/Students/)
  assert.doesNotMatch(document.querySelector('.sidebar').textContent,/[À-ỹ]/)
  assert.match(document.querySelector('.header h1').textContent,/Notification details/i)
  assert.match(document.querySelector('.u-mini').textContent,/Sent/)
  assert.match(document.querySelector('.u-table thead').textContent,/Student/)
  assert.match(host.textContent,/Duplicate/)
  assert.match(host.textContent,/(Notice|Notification) content/i)
  assert.ok(host.textContent.includes(rawTitle))
  assert.ok(host.textContent.includes(rawContent))
  assert.ok(host.textContent.includes('Đã xác nhận là nội dung tôi tự viết'))
  assert.ok(host.textContent.includes('Lớp tiếng Anh của Nam'))
  assert.equal(requests.length,requestCount,'Language changes must not refetch or submit the page')
  assert.equal(JSON.stringify(announcement),original)
  await choose('VI')
  assert.equal(document.querySelector('.header h1').textContent,'Chi tiết thông báo')
  assert.match(document.querySelector('.u-mini').textContent,/Đã gửi/)
  assert.equal(localStorage.getItem('neko_edu_lang'),'vi')
})

test('language survives route changes and a fresh provider mount (F5 equivalent)',async()=>{
  const {useLanguage}=language
  function Page(){const {t}=useLanguage();return h(React.Fragment,null,h('h1',null,t('Tổng quan')),h(Link,{to:'/second'},'next'))}
  function App(){return h(MemoryRouter,{initialEntries:['/first']},h(React.Fragment,null,h(Toggle),h(Routes,null,h(Route,{path:'/first',element:h(Page)}),h(Route,{path:'/second',element:h(Page)}))))}
  await mount(h(App))
  await choose('EN');await click(document.querySelector('a'))
  assert.equal(document.querySelector('h1').textContent,'Overview')
  await act(async()=>root.unmount());root=null;host.remove()
  await mount(h(App))
  assert.equal(document.querySelector('h1').textContent,'Overview')
  assert.equal(document.documentElement.lang,'en')
})

test('translated form labels and options keep original values, names and submission JSON',async()=>{
  const initial={gender:'Nam',status:'Đang học',className:'Nam',note:'Đã xác nhận'}
  let submitted
  const fields=[
    {name:'gender',type:'radio',label:'Giới tính',options:['Nam','Nữ']},
    {name:'status',type:'select',label:'Trạng thái',options:['Đang học','Quá hạn']},
    {name:'className',type:'select',label:'Lớp học',translateOptions:false,options:['Nam','Thông báo']},
    {name:'note',type:'textarea',label:'Ghi chú',placeholder:'Thêm ghi chú…'},
  ]
  await mount(h(React.Fragment,null,h(Toggle),h(FormModal,{title:'Test form',fields,initial,onClose:()=>{},onSubmit:value=>{submitted=value}})))
  await choose('EN')
  assert.match(document.querySelector('[role="dialog"]').textContent,/Male/)
  assert.equal(document.querySelectorAll('select')[0].value,'Đang học')
  assert.equal(document.querySelectorAll('select')[0].selectedOptions[0].textContent,'Studying')
  assert.equal(document.querySelectorAll('select')[1].value,'Nam')
  assert.equal(document.querySelectorAll('select')[1].selectedOptions[0].textContent,'Nam')
  assert.equal(document.querySelector('textarea').value,'Đã xác nhận')
  await act(async()=>document.querySelector('form').dispatchEvent(new window.Event('submit',{bubbles:true,cancelable:true})))
  assert.deepEqual(submitted,initial)
  await choose('VI')
  assert.equal(document.querySelectorAll('select')[0].selectedOptions[0].textContent,'Đang học')
  assert.equal(document.querySelector('textarea').value,'Đã xác nhận')
})

test('dev compilation uses the standard React runtime instead of a cached context copy',async()=>{
  const result=await server.transformRequest('/src/components/Manager/layout/Sidebar.jsx')
  assert.doesNotMatch(result.code,/@neko[/_]|localizedType/)
  assert.match(result.code,/react.*jsx|jsx.*runtime/)
})

test('Reports translates live-style alerts, periods, expense categories, units and nested recommendations',async()=>{
  const {default:Reports}=await server.ssrLoadModule('/src/components/Manager/components/BaoCao/index.jsx')
  const original=JSON.stringify(report)
  await mount(h(MemoryRouter,{initialEntries:['/baocao']},h(ManagerProvider,{initialUser:{id:'1',name:'Nam',role:'Manager'}},h(React.Fragment,null,h(Toggle),h(Reports)))))
  await choose('EN')
  const text=host.textContent
  const leftovers=text.match(/[^.!?·]*[À-ỹ][^.!?·]*/gu)??[]
  assert.deepEqual(leftovers,[])
  assert.match(text,/Cashflow for the selected period is within the safe threshold/)
  assert.match(text,/Expense\/Income 31\.1%/)
  assert.match(text,/Month 09\/2026/)
  assert.match(text,/23\.6M/)
  assert.match(text,/Rent/)
  assert.match(text,/Teaching assistant salaries/)
  assert.match(text,/Office supplies & printing/)
  assert.equal(JSON.stringify(report),original)
  const count=requests.length
  await choose('VI')
  assert.match(host.textContent,/Lương & Thưởng GV VN/)
  assert.equal(requests.length,count,'Language changes must not send API requests')
})

test('dashboard overdue alerts and compact money translate as complete messages',async()=>{
  const {default:Dashboard}=await server.ssrLoadModule('/src/components/Manager/components/TongQuan/index.jsx')
  await mount(h(MemoryRouter,null,h(ManagerProvider,{initialUser:{id:'1',name:'Nam',role:'Manager'}},h(React.Fragment,null,h(Toggle),h(Dashboard)))))
  await choose('EN')
  assert.match(host.textContent,/74\.1M/)
  assert.match(host.textContent,/74 students have overdue tuition alerts requiring review/)
  assert.match(host.textContent,/Example: Nam \(HS001\)/)
  assert.doesNotMatch(host.textContent,/[À-ỹ]/u)
})

test('lecturer schedule translates weekdays and week labels without sending requests on language changes',async()=>{
  const {default:Schedule}=await server.ssrLoadModule('/src/components/Lecturer/components/lichgiangday/index.jsx')
  await mount(h(MemoryRouter,null,h(React.Fragment,null,h(Toggle),h(Schedule))))
  const count=requests.length
  await choose('EN')
  assert.deepEqual([...document.querySelectorAll('.lc-day-heading strong')].map(node=>node.textContent),['Mon','Tue','Wed','Thu','Fri','Sat','Sun'])
  assert.match(host.textContent,/Week \d/)
  assert.doesNotMatch(host.textContent,/[À-ỹ]/u)
  assert.equal(requests.length,count)
})

test('lecturer grade status actions show Continue entry and Review',async()=>{
  const {default:Grades}=await server.ssrLoadModule('/src/components/Lecturer/components/bangdiem/index.jsx')
  const {CungCapLopHoc}=await server.ssrLoadModule('/src/components/Lecturer/layout/dulieulophoc.jsx')
  await mount(h(MemoryRouter,null,h(React.Fragment,null,h(Toggle),h(CungCapLopHoc,null,h(Grades)))))
  await choose('EN')
  assert.match(host.textContent,/Continue entry/)
  assert.match(host.textContent,/Review/)
  assert.doesNotMatch(host.textContent,/[À-ỹ]/u)
})

test('TA grade permissions and family invoices translate while preserving class/student names and API enums',async()=>{
  const {AssistantProvider}=await server.ssrLoadModule('/src/components/TeachingAssistant/layout/NguCanhTroGiang.jsx')
  const {default:Grading}=await server.ssrLoadModule('/src/components/TeachingAssistant/components/ChamDiem/index.jsx')
  await mount(h(MemoryRouter,null,h(ManagerProvider,{initialUser:{id:'1',name:'Nam',role:'Manager'}},h(React.Fragment,null,h(Toggle),h(AssistantProvider,null,h(Grading))))))
  await choose('EN')
  assert.ok(host.textContent.includes('Thông báo'))
  assert.ok(host.textContent.includes('Nam'))
  assert.doesNotMatch(host.textContent.replaceAll('Thông báo',''),/[À-ỹ]/u)
  await act(async()=>root.unmount());root=null;host.remove()
  const {StudentParentProvider}=await server.ssrLoadModule('/src/components/StudentParent/layout/NguCanhHocVien.jsx')
  const {default:Invoice}=await server.ssrLoadModule('/src/components/StudentParent/components/HocPhiHoaDon/ChiTietHoaDon.jsx')
  const original=JSON.stringify(family)
  await mount(h(MemoryRouter,{initialEntries:['/student/hocphi/HD001']},h(React.Fragment,null,h(Toggle),h(StudentParentProvider,null,h(Routes,null,h(Route,{path:'/student/hocphi/:maHoaDon',element:h(Invoice)}))))))
  assert.match(host.textContent,/Tuition 09\/2026/)
  assert.match(host.textContent,/Bank transfer/i)
  assert.ok(host.textContent.includes('Nam'))
  assert.ok(host.textContent.includes('Thông báo'))
  assert.doesNotMatch(host.textContent.replaceAll('Thông báo',''),/[À-ỹ]/u)
  assert.equal(JSON.stringify(family),original)
  assert.ok(requests.every(request=>request.method==='get'))
})
