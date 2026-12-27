import {api,esc,icon,field,form,select,photo,status,label,stamp,panel,table,stats} from './ui.js'
import {overview,issue} from './public.js'

const adminPages={dashboard:'Dashboard',requests:'Requests',history:'History',personnel:'Personnel',accounts:'Accounts',campus:'Campus management',reports:'Reports'}
const ownPages={dashboard:'Dashboard',submit:'Submit request',requests:'My requests',profile:'My account'}
const icons={dashboard:'layout-dashboard',requests:'clipboard-list',history:'history',personnel:'hard-hat',accounts:'users',campus:'building',reports:'file-text',profile:'user',submit:'plus'}
const isAdmin=user=>user.role==='maintenance_secretary'
export const base=user=>isAdmin(user)?'/requests/admin':'/requests/mine'

export function shell(user,page,body) {
  const pages=isAdmin(user)?adminPages:ownPages
  const links=Object.entries(pages).map(([key,title])=>
    `<a href="#${key}" class="nav-btn ${key===page?'active':''}">${icon(icons[key])}${title}</a>`).join('')
  return `<div class="app-layout"><aside class="sidebar">
    <strong>${esc(user.full_name)}</strong><small>${esc(user.department)||'MESO'}</small>
    <nav>${links}</nav><button class="secondary" id="logout">Sign out</button></aside>
    <div class="content"><div class="welcome"><h1>${pages[page]||'Request details'}</h1>
    <span class="role-pill">${label(user.role)}</span></div><div class="stack">${body}</div></div></div>`
}

const next={pending:['approved','rejected'],approved:['in_progress','on_hold'],on_hold:['approved','in_progress'],in_progress:['on_hold','completed']}
const closed=r=>!next[r.status]

async function listing(user,page) {
  const rows=[]
  for (let offset=0;;offset+=100) {
    const batch=await api(base(user)+'?limit=100&offset='+offset)
    rows.push(...batch)
    if(batch.length<100) break
  }
  const active=rows.filter(r=>!closed(r))
  const history=rows.filter(closed)
  const dash=page==='dashboard'
  const list=dash?rows.slice(0,6):page==='history'?history:isAdmin(user)?active:rows
  const groups=[['All requests',rows.length],['Pending',rows.filter(r=>r.status==='pending').length],
    ['In progress',rows.filter(r=>r.status==='in_progress').length],['Completed',rows.filter(r=>r.status==='completed').length]]
  return (dash?stats(groups)+`<div class="row"><h2>Recent requests</h2>
    <a class="button" href="#${isAdmin(user)?'requests':'submit'}">${isAdmin(user)?'Review requests':'Submit request'}</a></div>`:
    `<p>${page==='history'?'Completed and rejected requests':isAdmin(user)?'Open requests from all locations':'All your submissions'}</p>`)+
    table(['Request','Location','Submitted','Status'],list.map(r=>[
      `<a href="#detail/${r.id}">#${r.id} · ${esc(r.request_type)}</a><br><small>${esc(r.description.slice(0,90))}</small>`,
      esc(r.location)+'<br>'+esc(r.location_details),stamp(r.created_at),status(r.status)]),'No matching requests.')
}

function review(r) {
  const options=items=>items.map(value=>[value,label(value)])
  const resources=['not_assessed','available','unavailable']
  const controls=select('Change status','status',[['','Keep current status'],...options(next[r.status])],'','')+
    '<label hidden id="reason">Rejection reason<textarea disabled name="rejection_reason" required></textarea></label>'+
    '<div class="two">'+select('Budget','budget_status',options(resources),r.budget_status)+
    select('Materials','materials_status',options([...resources,'partially_available']),r.materials_status)+'</div>'+
    field('Estimated completion','estimated_completion_date','date',`value="${r.estimated_completion_date||''}"`)+
    '<label>Internal progress remarks<textarea name="remarks"></textarea></label>'
  return panel('<h2>Review and update</h2>'+form('review',controls,'Save update'))
}

async function assignments(r) {
  const people=await api('/personnel')
  const available=people.filter(p=>p.is_active && !r.personnel_ids.includes(p.id))
  const assigned=people.filter(p=>r.personnel_ids.includes(p.id)).map(p=>
    `<div class="row">${esc(p.full_name)}${p.is_active?'':' (inactive)'}
    ${closed(r)?'':form('remove/'+p.id,'','Remove')}</div>`).join('')
  let body='<h2>Assigned personnel</h2>'+(assigned||'<p>No personnel assigned.</p>')
  if(!closed(r) && r.status!=='pending') {
    body+=available.length?form('assign',select('Available personnel','personnel_id',available.map(p=>[p.id,p.full_name])),'Assign'):
      '<p>No other active personnel available.</p>'
    body+=form('progress',field('Progress remarks','remarks')+photo,'Add progress photo')
  }
  return panel(body)
}

async function detail(user,id) {
  const r=await api(base(user)+'/'+id)
  const photos=r.attachments.map(a=>`<a data-photo="${a.id}" target="_blank" rel="noopener">Loading ${a.attachment_type} photo…</a>`).join('')
  let body=`<a href="#${isAdmin(user)&&closed(r)?'history':'requests'}">← Back to requests</a>`+
    panel(`<small>Request #${id}${isAdmin(user)?(r.submitted_by?' · Department submission':' · Anonymous'):''}</small>
      ${overview(r)}<strong>${esc(r.location_details)}</strong><p>${esc(r.description)}</p>
      <div class="photos">${photos||'No photos attached.'}</div>`)
  if(isAdmin(user)) {
    if(!closed(r)) body+=review(r)
    if(r.status!=='pending') body+=await assignments(r)
  }
  return body+panel('<h2>Progress timeline</h2>'+
    [{status:'pending',created_at:r.created_at},...r.history].map(h=>
      `<div class="timeline">${status(h.status)} <small>${stamp(h.created_at)}</small><p>${esc(h.remarks)}</p></div>`).join(''))
}

const toggle=(path,item)=>form(`toggle/${path}/${item.id}/${!item.is_active}`,'',item.is_active?'Deactivate':'Activate')

async function directory(path) {
  const person=path==='personnel'
  const key=person?'full_name':'name'
  const name=person?'Full name':'Department name'
  const rows=await api('/'+path)
  return panel(form('create/'+path,field(name,key),'Add '+(person?'person':'department')))+
    table([name,'Status','Access'],rows.map(item=>[
      form('edit/'+path+'/'+item.id,field(name,key,'text',`required value="${esc(item[key])}"`),'Save name'),
      item.is_active?'Active':'Inactive',toggle(path,item)]))
}

function accounts(rows) {
  return table(['Account','Role','Department','Status','Action'],rows.map(a=>[
    esc(a.full_name)+'<br>'+esc(a.email),label(a.role),esc(a.department)||'—',
    !a.is_verified?'Unverified':a.is_active?'Active':'Inactive / awaiting approval',
    a.is_verified?toggle('accounts',a):'Awaiting verification']))
}

async function reports(month) {
  const [y,m]=month.split('-')
  const query='?year='+Number(y)+'&month='+Number(m)
  const data=await api('/reports/summary'+query)
  return panel(form('month',field('Reporting month · Manila time','month','month',`required value="${esc(month)}"`),'View month'))+
    `<h2>Submitted this month · ${data.total_requests}</h2>`+
    stats(Object.entries(data.by_status).map(([s,n])=>[label(s),n]))+
    `<div class="row"><h2>Completed this month · ${data.completed_count}</h2>${form('pdf/'+month,'','Download MAR PDF')}</div>`+
    table(['Completed','Work','Location','Requestor','Personnel'],data.accomplishments.map(a=>[
      stamp(a.completed_at),esc(a.request_type)+'<br>'+esc(a.description),esc(a.location),
      a.requestor?esc(a.requestor)+' · '+esc(a.department):'Anonymous',esc(a.personnel.join(', '))||'—'
    ]),'No completed work for this month.')
}

export async function portal(user,page,arg) {
  const pages=isAdmin(user)?adminPages:ownPages
  if(page==='detail' && /^[0-9]+$/.test(arg)) return detail(user,arg)
  if(!Object.hasOwn(pages,page)) throw Error('Page unavailable for this account.')
  switch(page) {
    case 'submit': return panel(await issue(true))
    case 'profile': return panel(`<h2>${esc(user.full_name)}</h2><p>${esc(user.email)}</p><p>${esc(user.department)}</p><p>Verified · Active</p>`)
    case 'accounts': return accounts(await api('/accounts'))
    case 'personnel': return directory(page)
    case 'campus': return '<h2>Departments</h2>'+await directory('departments')+
      '<h2>Predefined locations</h2>'+table(['Active locations · read only'],(await api('/locations')).map(l=>[esc(l.name)]))
    case 'reports': {
      const current=new Date(Date.now()+8*3600000).toISOString().slice(0,7)
      return reports(/^\d{4}-\d{2}$/.test(arg)?arg:current)
    }
    default: return listing(user,page)
  }
}
