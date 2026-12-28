import {esc,icon,label,status} from './ui.js'
import {issue} from './public.js'

function openDialog(view,title,content,onDismiss) {
  const dialog=document.createElement('dialog')
  dialog.className='public-modal'
  dialog.setAttribute('aria-labelledby','modal-title')
  dialog.innerHTML=`<button class="modal-x" aria-label="Dismiss" data-close>${icon('x')}</button>
    <div class="modal-body"><h2 id="modal-title">${title}</h2>${content}</div>`
  view.append(dialog)
  const busy=()=>dialog.querySelector('form .primary:disabled')
  dialog.oncancel=e=>{ if(busy()) e.preventDefault() }
  dialog.onclick=e=>{
    if(e.target.closest('[data-close]') && !busy()) dialog.close()
  }
  dialog.onclose=()=>{
    if(!dialog.isConnected) return
    dialog.remove()
    if(onDismiss) return onDismiss()
    if(location.hash==='#report') {
      history.replaceState(null,'','#home')
      view.querySelector('.report-link')?.focus()
    }
  }
  window.lucide?.createIcons()
  dialog.showModal()
  return dialog
}

export function openPolicy(view,page) {
  const privacy=page==='privacy'
  const content=privacy?`
    <p>Public reports do not require an account. MESO receives the issue type, location, description and photo. Avoid names, faces, student numbers and contact details. Photo metadata may also identify you.</p>
    <p>Anyone with your code can check the request status, type, general location, dates and resource availability. Tracking does not show your description, exact location notes, photos or internal remarks.</p>
    <p>Secretary submissions are linked to the signed-in account. Contact MESO at EVSU Ormoc Campus about privacy concerns.</p>`:`
    <p>Use this service for campus maintenance concerns. Describe the issue accurately and submit a relevant photo you have permission to share. Avoid duplicate or misleading reports.</p>
    <p>MESO reviews each submission. Estimated dates may change with available materials and funding. For immediate danger, contact campus security or emergency services directly.</p>
    <p>Keep your tracking code private. Anonymous reports cannot be retrieved by name or email.</p>`
  const actions=`<div class="modal-actions policy-actions">
    ${privacy?'<a href="#terms">Terms</a>':'<a href="#privacy">Privacy Notice</a>'}
    <button class="primary" data-close>Close</button></div>`
  openDialog(view,privacy?'Privacy Notice':'Terms',content+actions,()=>{
    history.replaceState(null,'','#home')
    view.querySelector(`.campus-footer a[href="#${page}"]`)?.focus()
  })
}

export async function openAccount(view,title,content,message,clearAddress) {
  const dialog=openDialog(view,title,'<p role="status">Loading…</p>',()=>{
    clearAddress()
    history.replaceState(null,'','#home')
    document.querySelector('#sign-in')?.focus()
  })
  dialog.classList.add('account-modal')
  const loading=dialog.querySelector('[role=status]')
  try {
    const body=await content
    if(!dialog.open || !dialog.isConnected) return
    loading.outerHTML=message+body
    const inputs=dialog.querySelectorAll('input')
    Array.from(inputs).find(input=>!input.value)?.focus({preventScroll:true})
  } catch(error) {
    loading.outerHTML=`<p role="alert">${esc(error.message)}</p><button class="primary" id="retry">Retry</button>`
  }
}

export async function openReport(view) {
  const dialog=openDialog(view,'Report an Issue','<p role="status">Loading options…</p>')
  const loading=dialog.querySelector('[role=status]')
  try {
    const form=await issue(false)
    if(!dialog.open || !dialog.isConnected) return
    loading.outerHTML=form
    window.lucide?.createIcons()
    const file=dialog.querySelector('[name=photo]')
    const prompt=dialog.querySelector('.photo-drop span')
    const initial=prompt.textContent
    file.onchange=()=>{ prompt.textContent=file.files[0]?.name || initial }
  } catch(error) {
    loading.outerHTML=`<p role="alert">${esc(error.message)}</p><button class="primary" id="retry">Retry</button>`
  }
}

const manila=new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Manila',dateStyle:'medium'})
function date(value) {
  return value ? manila.format(new Date(value)) : ''
}

function timeline(r) {
  const steps=[{status:'pending',created_at:r.created_at},...r.milestones]
  const current=steps.length-1
  if(r.status==='pending') steps.push({status:'approved'})
  if(['pending','approved','on_hold'].includes(r.status)) steps.push({status:'in_progress'})
  if(!['completed','rejected'].includes(r.status)) steps.push({status:'completed'})
  return steps.map(({status:s,created_at},i)=>{
    const state=i>current?'future':i<current||s==='completed'?'done':'current'
    const mark=state==='done'?icon('check'):s==='rejected'?icon('x'):''
    return `<li class="${state}" ${i===current?'aria-current="step"':''}>
      <span class="marker">${mark}</span>
      ${s==='pending'?'Report received':label(s)}
      <time>${date(s==='completed'?r.completed_at:created_at)}</time></li>`
  }).join('')
}

export function showStatus(view,r,code) {
  const finished=r.status==='completed'
  const estimate=finished?r.completed_at:r.estimated_completion_date
  openDialog(view,'Request status',`<div id="result">
    <div class="tracking-summary">WRF-••••••••${esc(code.slice(-4))} ${status(r.status)}</div>
    <div class="issue-summary">
      <span>${icon('wrench')}${esc(r.request_type)}</span>
      <span>${icon('map-pin')}${esc(r.location)}</span>
    </div>
    <ol class="tracking-steps">${timeline(r)}</ol>
    ${r.status==='rejected'?'':`<div class="estimate">${icon('calendar')}
      ${finished?'Completed on':'Estimated completion'}<time>${date(estimate)||'Not set'}</time></div>`}
    <div class="modal-actions"><button class="primary" data-close>Close</button></div>
  </div>`)
}
