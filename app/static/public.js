import {api,esc,icon,field,form,select,photo,choices,status,label,stamp} from './ui.js'

export function landing(content,home) {
  const choices = [['report','wrench','Report an Issue'],['track','search','Track Request'],['login','log-in','Secretary Sign In']]
  return `<div class="auth-grid ${home?'home':''}">
    <section class="hero"><p class="eyebrow">EASTERN VISAYAS STATE UNIVERSITY – ORMOC SATELLITE CAMPUS</p>
    <h1>Campus Maintenance<br>Request System</h1>
    <p>Report a maintenance concern or check how work is progressing on campus.</p></section>
    <section class="panel stack">${home ? `<h2>Campus maintenance</h2>
    <p class="muted">Report and track issues without an account. Keep your tracking code private.</p>
    ${choices.map(([path,i,text],n)=>`<a class="button ${n?'secondary':''}" href="#${path}">${icon(i)}${text}${icon('arrow-right')}</a>`).join('')}
    <a href="#register">Register as a Department Secretary</a>` :
    `<a href="#home">← Home</a>${content}`}</section></div>`
}

export async function issue(mine) {
  const opt=await api('/requests/options')
  return `<p class="notice">${mine?'This request will be linked to your account.':'Your report is anonymous.'}
    ${esc(opt.privacy_notice)}</p>` + form(mine?'mine':'public',
    select('Request type','request_type',[['','Select type'],...opt.request_types.map(t=>[t,t])])+
    select('Campus location','location_id',[['','Select location'],...choices(opt.locations),['other','Other / Unlisted']])+
    field('Specific location','location_details','text','required placeholder="Second floor, Computer Laboratory 2"')+
    '<label>Description<textarea name="description" required placeholder="What needs attention?"></textarea></label>'+
    photo,'Submit request')
}

export function receipt(code,mine) {
  return `<h2>Request submitted</h2><p>MESO received your request. Save this private code to track its progress.</p>
    <div class="form"><label>Tracking code<input readonly id="code" value="${esc(code)}"></label>
    <button class="primary" id="copy">Copy tracking code</button></div>
    <a href="#${mine?'requests':'track'}">${mine?'My requests':'Track Request'}</a>`
}

export function overview(r) {
  return `<div class="row"><h2>${esc(r.request_type)}</h2>${status(r.status)}</div>
    <p>${esc(r.location)} · Submitted ${stamp(r.created_at)}</p>
    <div class="two"><span>Budget · ${label(r.budget_status)}</span><span>Materials · ${label(r.materials_status)}</span>
    <span>Estimate · ${esc(r.estimated_completion_date)||'Not set'}</span><span>Completed · ${stamp(r.completed_at)}</span></div>`
}

export async function publicPage(page,address) {
  const email=field('Email address','email','email',`required autocomplete="email" value="${esc(address)}"`)
  const password=field('Password','password','password','required autocomplete="current-password"')
  const newPassword=name=>field('Password · at least 8 characters',name,'password','required minlength="8" autocomplete="new-password"')
  const code=field('Six-digit email code','code','text','required inputmode="numeric" pattern="[0-9]{6}" autocomplete="one-time-code"')
  switch(page) {
    case 'report': return '<h2>Report an Issue</h2>'+await issue(false)
    case 'track': return '<h2>Track Request</h2>'+form('track',field('Full tracking code','request_code','text',
      'required autocomplete="off" placeholder="WRF-…"'),'Check status')+'<div class="stack" id="result" aria-live="polite"></div>'
    case 'login': return '<h2>Secretary Sign In</h2>'+form('login',email+password,'Sign in')+
      '<a href="#forgot">Forgot password?</a><a href="#register">Department Secretary signup</a><a href="#verify">Verify email or resend code</a>'
    case 'register': {
      const deps=await api('/auth/departments')
      return '<h2>Department Secretary signup</h2><p>Verify your EVSU email, then wait for MESO approval before signing in.</p>'+
        (deps.length ? form('register',field('Full name','full_name')+email+'<small>Use firstname.lastname@evsu.edu.ph</small>'+
        select('Department','department_id',[['','Select department'],...choices(deps)])+newPassword('password'),'Register') :
        '<p>No departments are available. Contact MESO.</p>')+'<a href="#login">Back to sign in</a>'
    }
    case 'verify': return '<h2>Verify email</h2>'+form('verify',email+code+
      '<button type="button" class="secondary" id="resend">Resend code</button>','Verify email')+'<a href="#login">Sign in</a>'
    case 'forgot': return '<h2>Recover password</h2>'+form('forgot-password',email,'Send reset code')+'<a href="#reset">I have a code</a>'
    case 'reset': return '<h2>Reset password</h2>'+form('reset-password',email+code+newPassword('new_password'),'Reset password')+'<a href="#forgot">Request another code</a>'
    default: return ''
  }
}
