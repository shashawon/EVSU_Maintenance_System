import {api,esc,signed,panel} from './ui.js'
import {landing,accountForm,receipt} from './public.js'
import {openReport,showStatus,openAccount,openPolicy} from './modals.js'
import {portal,shell,base} from './portal.js'
import {openWRF} from './wrf.js'

const view=document.querySelector('#view')
const loading=document.querySelector('#loading-screen')
const accountTitles={
  login:'Secretary Sign In', register:'Department Secretary signup',
  verify:'Verify email', forgot:'Forgot password?', reset:'Reset password'
}
const publicRoutes=['home','report','track','privacy','terms',...Object.keys(accountTitles)]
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
    const url=URL.createObjectURL(file)
    urls.push(url)
    const img=new Image()
    const caption=link.nextElementSibling.innerText.replace('\n',' · ')
    img.alt='Enlarge photo · '+caption
    img.src=url
    await img.decode()
    if(!link.isConnected) return
    link.replaceChildren(img)
    link.disabled=false
    link.onclick=()=>{
      const dialog=document.createElement('dialog')
      dialog.className='photo-viewer'
      dialog.setAttribute('aria-label','Photo preview')
      dialog.innerHTML=`<div class="row">${esc(caption)}<button class="secondary">Close</button></div>`
      dialog.append(img.cloneNode())
      view.append(dialog)
      dialog.querySelector('button').onclick=()=>dialog.close()
      dialog.onclose=()=>dialog.remove()
      dialog.showModal()
    }
  } catch { link.textContent='Photo unavailable' }
}

async function render() {
  const turn=++version
  loading.hidden=false
  view.setAttribute('aria-busy','true')
  try {
    await renderPage(turn)
  } finally {
    if(turn===version) {
      loading.hidden=true
      loading.classList.add('transition')
      view.removeAttribute('aria-busy')
      view.inert=false
    }
  }
}

async function renderPage(turn) {
  urls.splice(0).forEach(url=>URL.revokeObjectURL(url))
  const [page,arg]=(location.hash.slice(1)||'home').split('/')
  const outside=publicRoutes.includes(page)
  const accountPage=Object.hasOwn(accountTitles,page)
  if(!outside) {
    view.querySelector('dialog')?.remove()
    view.querySelector('.content .notice[role=status]')?.remove()
  }
  view.inert=!outside
  if(!accountPage) address=''
  document.body.classList.toggle('homepage',outside)
  document.querySelector('#sign-in').hidden=!outside||Boolean(signed())
  document.querySelector('#portal').hidden=!signed()||!outside
  if(page==='privacy'||page==='terms') {
    if(!view.querySelector('.campus-banner')) view.innerHTML=landing()
    view.querySelector('dialog')?.remove()
    return openPolicy(view,page)
  }
  const message=notice?`<p class="notice" role="status">${esc(notice)}</p>`:''
  notice=''
  try {
    let html
    if(outside) {
      html=landing()
      if(turn===1 && page==='home') {
        const hero=new Image()
        hero.src='/static/assets/EVSU_background.png'
        await Promise.race([hero.decode().catch(()=>{}),new Promise(resolve=>setTimeout(resolve,2000))])
      }
    }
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
    if(accountPage) {
      openAccount(view,accountTitles[page],accountForm(page,address),message,()=>{ address='' })
    }
    if(page==='report') openReport(view)
    if(page==='track') {
      const input=view.querySelector('#tracking-code')
      input.focus({preventScroll:true})
      input.scrollIntoView({block:'nearest'})
    }
  } catch(error) {
    if(turn===version) view.innerHTML=panel(`<div role="alert">${esc(error.message)}</div>
      <button class="primary" id="retry">Retry</button><a href="#home">Home</a>`)
  }
}

view.addEventListener('input',e=>{
  if(e.target.name==='request_code') {
    e.target.form.querySelector('[role=alert]').textContent=''
  }
})

view.addEventListener('change',e=>{
  if(e.target.name==='status') {
    const reason=document.querySelector('#reason')
    reason.hidden=e.target.value!=='rejected'
    reason.querySelector('textarea').disabled=reason.hidden
  }
})

view.addEventListener('click',async e=>{
  if(e.target.closest('.account-modal a')) {
    address=view.querySelector('.account-modal [name=email]')?.value.trim() || ''
  }
  const button=e.target.closest('button')
  if(!button) return
  if(button.dataset.wrf) return openWRF(view,button)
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
      const confirmation=button.form.querySelector('[role=status]')
      feedback.textContent=confirmation.textContent=''
      try { confirmation.textContent=(await api('/auth/resend','POST',{email:email.value})).message }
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
  const caption=button.querySelector('span') || button
  const old=caption.textContent
  const errorBox=f.querySelector('[role=alert]')
  errorBox.textContent=''
  const data=new FormData(f)
  const fields=Object.fromEntries(data)
  const [action,path,id,active]=f.dataset.action.split('/')
  const detail=baseForDetail()
  button.disabled=true
  caption.textContent='Working…'
  try {
    if(fields.photo?.size>5242880) throw Error('Choose a photo no larger than 5 MiB.')
    switch(action) {
      case 'mine':
      case 'public': {
        if(fields.location_id==='other') data.delete('location_id')
        const result=await api('/requests/'+action,'POST',data)
        if(!f.isConnected) return
        const container=f.parentElement
        container.innerHTML=receipt(result.request_code,action==='mine')
        if(action==='public') {
          container.querySelector('h2').id='modal-title'
          container.querySelector('#code').focus()
          container.closest('dialog').scrollTop=0
        }
        return
      }
      case 'track': {
        const code=fields.request_code.trim().toUpperCase()
        if(!/^WRF-[0-9A-F]{32}$/.test(code)) throw Error('Enter the full tracking code, including WRF- and all 32 characters.')
        const input=f.elements.request_code
        input.readOnly=true
        try {
          const result=await api('/requests/track','POST',{request_code:code})
          if(!f.isConnected) return
          input.value=''
          showStatus(view,result,code)
        } finally { input.readOnly=false }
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
  } catch(error) {
    errorBox.textContent=error.message
    errorBox.scrollIntoView({block:'nearest'})
  }
  finally { button.disabled=false; caption.textContent=old }
})

function baseForDetail() {
  return user ? base(user)+'/'+location.hash.split('/')[1] : ''
}
window.addEventListener('hashchange',render)
render()
