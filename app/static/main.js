import {api,esc,signed,panel} from './ui.js'
import {landing,publicPage,overview,receipt} from './public.js'
import {portal,shell,base} from './portal.js'

const view=document.querySelector('#view')
const publicRoutes=['home','login','report','track','register','verify','forgot','reset']
let version=0,user,address='',notice=''
const urls=[]
function go(path,message='') {
  notice=message
  if(location.hash==='#'+path) render()
  else location.hash=path
}

async function loadPhoto(link) {
  try {
    const file=await api('/requests/attachments/'+link.dataset.photo,'GET',null,true)
    if(!link.isConnected) return
    link.href=URL.createObjectURL(file)
    urls.push(link.href)
    const img=new Image()
    img.alt='View supporting photo'
    img.src=link.href
    link.replaceChildren(img)
  } catch { link.textContent='Photo unavailable' }
}

async function render() {
  const turn=++version
  urls.splice(0).forEach(url=>URL.revokeObjectURL(url))
  const [page,arg]=(location.hash.slice(1)||'home').split('/')
  const outside=publicRoutes.includes(page)
  document.querySelector('#portal').hidden=!signed()||!outside
  view.innerHTML='<p role="status">Loading…</p>'
  const message=notice?`<p class="notice" role="status">${esc(notice)}</p>`:''
  notice=''
  try {
    let html
    if(outside) html=landing(message+await publicPage(page,address),page==='home')
    else {
      if(!signed()) return go('login','Sign in to continue.')
      const account=await api('/accounts/me')
      if(version!==turn) return
      user=account
      html=shell(user,page,message+await portal(user,page,arg))
    }
    if(turn!==version) return
    view.innerHTML=html
    window.lucide?.createIcons()
    view.querySelectorAll('[data-photo]').forEach(loadPhoto)
    window.scrollTo(0,0)
  } catch(error) {
    if(turn===version) view.innerHTML=panel(`<div role="alert">${esc(error.message)}</div>
      <button class="primary" id="retry">Retry</button><a href="#home">Home</a>`)
  }
}

view.addEventListener('change',e=>{
  if(e.target.name==='status') {
    const reason=document.querySelector('#reason')
    reason.hidden=e.target.value!=='rejected'
    reason.querySelector('textarea').disabled=reason.hidden
  }
})

view.addEventListener('click',async e=>{
  const button=e.target.closest('button')
  if(!button) return
  switch(button.id) {
    case 'retry': return render()
    case 'logout':
      sessionStorage.removeItem('access')
      address=''
      user=null
      return go('home')
    case 'copy': {
      const code=document.querySelector('#code')
      code.select()
      try { await navigator.clipboard.writeText(code.value); button.textContent='Copied' }
      catch { button.textContent='Code selected — copy it manually' }
      break
    }
    case 'resend': {
      const email=button.form.elements.email
      if(!email.reportValidity()) return
      const feedback=button.form.querySelector('[role=alert]')
      button.disabled=true
      try { feedback.textContent=(await api('/auth/resend','POST',{email:email.value})).message }
      catch(error) { feedback.textContent=error.message }
      finally { button.disabled=false }
    }
  }
})

view.addEventListener('submit',async e=>{
  e.preventDefault()
  const f=e.target
  const button=f.querySelector('.primary')
  if(button.disabled) return
  const old=button.textContent
  const errorBox=f.querySelector('[role=alert]')
  errorBox.textContent=''
  const data=new FormData(f)
  const fields=Object.fromEntries(data)
  const [action,path,id,active]=f.dataset.action.split('/')
  const detail=baseForDetail()
  button.disabled=true
  button.textContent='Working…'
  try {
    if(fields.photo?.size>5242880) throw Error('Choose a photo no larger than 5 MiB.')
    switch(action) {
      case 'mine':
      case 'public': {
        if(fields.location_id==='other') data.delete('location_id')
        const result=await api('/requests/'+action,'POST',data)
        if(f.isConnected) f.parentElement.innerHTML=receipt(result.request_code,action==='mine')
        return
      }
      case 'track': {
        const output=document.querySelector('#result')
        output.replaceChildren()
        const result=await api('/requests/track','POST',{request_code:fields.request_code.trim().toUpperCase()})
        output.innerHTML=overview(result)
        return
      }
      case 'login': {
        const result=await api('/auth/login','POST',fields)
        if(!f.isConnected) return
        sessionStorage.setItem('access',result.access_token)
        address=''
        return go('dashboard')
      }
      case 'register':
      case 'verify':
      case 'forgot-password':
      case 'reset-password': {
        if(fields.department_id) fields.department_id=Number(fields.department_id)
        const result=await api('/auth/'+action,'POST',fields)
        if(!f.isConnected) return
        address=fields.email
        if(action==='reset-password') sessionStorage.removeItem('access')
        return go(action==='register'?'verify':action==='forgot-password'?'reset':'login',result.message)
      }
      case 'review':
        if(!fields.status) delete fields.status
        if(!fields.remarks.trim()) delete fields.remarks
        fields.estimated_completion_date ||= null
        await api(detail,'PATCH',fields)
        break
      case 'assign': await api(detail+'/assignments/'+fields.personnel_id,'POST'); break
      case 'remove': await api(detail+'/assignments/'+path,'DELETE'); break
      case 'progress': await api(detail+'/progress','POST',data); break
      case 'edit': await api('/'+path+'/'+id,'PATCH',fields); break
      case 'create': await api('/'+path,'POST',fields); break
      case 'toggle':
        await api('/'+path+'/'+id+(path==='accounts'?'/activation':''),'PATCH',{is_active:active==='true'})
        break
      case 'month': return go('reports/'+fields.month)
      case 'pdf': {
        const [year,month]=path.split('-')
        const file=await api(`/reports/monthly.pdf?year=${year}&month=${month}`,'GET',null,true)
        const link=document.createElement('a')
        link.href=URL.createObjectURL(file)
        link.download='EVSU-MAR-'+path+'.pdf'
        link.click()
        setTimeout(()=>URL.revokeObjectURL(link.href),30000)
        return
      }
    }
    if(f.isConnected) go(location.hash.slice(1),'Changes saved.')
  } catch(error) { errorBox.textContent=error.message }
  finally { button.disabled=false; button.textContent=old }
})

function baseForDetail() {
  return user ? base(user)+'/'+location.hash.split('/')[1] : ''
}
window.addEventListener('hashchange',render)
render()
