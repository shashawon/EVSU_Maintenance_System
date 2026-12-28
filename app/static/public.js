import {api,esc,icon,field,form,select,photo,choices} from './ui.js'

export function landing(content,home) {
  if(home) return `<section class="campus-banner">
    <p class="campus-name">Eastern Visayas State University – Ormoc Satellite Campus</p>
    <h1>Campus<br>maintenance</h1>
    <p>A better campus starts with your report.</p>
    <a class="report-link" href="#report">Report an Issue ${icon("arrow-right")}</a>
  </section>
  <section class="lookup" aria-labelledby="lookup-title">
    <form method="post" data-action="track">
      <h2 id="lookup-title"><label for="tracking-code">Already reported an issue?</label></h2>
      <input id="tracking-code" name="request_code" aria-label="Tracking code" required
             placeholder="Enter tracking code" spellcheck="false" autocomplete="off" autocapitalize="characters">
      <button class="primary">${icon("search")}<span>Track Request</span></button>
      <div role="alert"></div>
    </form>
  </section>
  <footer class="campus-footer"><span>EVSU Ormoc Campus</span>
    <nav aria-label="Policies"><a href="#privacy">Privacy Notice</a><a href="#terms">Terms</a></nav>
  </footer>`;
  return `<div class="auth-grid">
    <section class="hero"><p class="eyebrow">EASTERN VISAYAS STATE UNIVERSITY – ORMOC SATELLITE CAMPUS</p>
    <h1>Campus Maintenance<br>Request System</h1>
    <p>Report a maintenance concern or check how work is progressing on campus.</p></section>
    <section class="panel stack"><a href="#home">← Home</a>${content}</section></div>`
}

export async function issue(mine) {
  const opt=await api('/requests/options')
  const options =
    select('Request type','request_type',[['','Select type'],...opt.request_types.map(t=>[t,t])])+
    select('Campus location','location_id',[['','Select location'],...choices(opt.locations),['other','Other / Unlisted']])
  const details = field('Specific location','location_details','text','required placeholder="e.g. Second floor, Computer Laboratory 2"')+
    '<label>Description<textarea name="description" required placeholder="What needs fixing?"></textarea></label>'
  if(mine) return `<p class="notice">This request will be linked to your account. ${esc(opt.privacy_notice)}</p>`+
    form('mine',options+details+photo,'Submit request')
  return `<form class="form" data-action="public" method="post">
    <p class="anonymous-note">${icon('shield-check')}Keep your report anonymous. Leave names and contact details out of the description and photo.</p>
    <div class="two">${options}</div>${details}
    <label>Supporting photo
      <span class="photo-drop">${icon('upload')}
        <span aria-live="polite">Choose a photo or drag it here</span>
        <small>JPG, PNG or WEBP · Up to 5 MiB</small>
        <input type="file" name="photo" required accept="image/jpeg,image/png,image/webp">
      </span>
    </label>
    <div role="alert"></div>
    <div class="modal-actions">
      <button type="button" class="secondary" data-close>Cancel</button>
      <button class="primary"><span>Submit report</span>${icon('arrow-right')}</button>
    </div>
  </form>`
}

export function receipt(code,mine) {
  return `<h2>Request submitted</h2><p>MESO received your request. Save this private code to track its progress.</p>
    <div class="form"><label>Tracking code<input readonly id="code" value="${esc(code)}"></label>
    <button class="primary" id="copy">Copy tracking code</button></div>
    <a href="#${mine?'requests':'track'}">${mine?'My requests':'Track Request'}</a>`
}

export async function publicPage(page,address) {
  const email=field('Email address','email','email',`required autocomplete="email" value="${esc(address)}"`)
  const password=field('Password','password','password','required autocomplete="current-password"')
  const newPassword=name=>field('Password · at least 8 characters',name,'password','required minlength="8" autocomplete="new-password"')
  const code=field('Six-digit email code','code','text','required inputmode="numeric" pattern="[0-9]{6}" autocomplete="one-time-code"')
  switch(page) {
    case 'privacy': return `<h2>Privacy Notice</h2>
      <p>Public reports do not require an account. MESO receives the issue type, location, description and photo. Avoid names, faces, student numbers and contact details. Photo metadata may also identify you.</p>
      <p>Anyone with your code can check the request status, type, general location, dates and resource availability. Tracking does not show your description, exact location notes, photos or internal remarks.</p>
      <p>Secretary submissions are linked to the signed-in account. Contact MESO at EVSU Ormoc Campus about privacy concerns.</p>
      <a href="#terms">Terms</a>`
    case 'terms': return `<h2>Terms</h2>
      <p>Use this service for campus maintenance concerns. Describe the issue accurately and submit a relevant photo you have permission to share. Avoid duplicate or misleading reports.</p>
      <p>MESO reviews each submission. Estimated dates may change with available materials and funding. For immediate danger, contact campus security or emergency services directly.</p>
      <p>Keep your tracking code private. Anonymous reports cannot be retrieved by name or email.</p>
      <a href="#privacy">Privacy Notice</a>`
    case 'login': return form('login',email+password+'<a href="#forgot">Forgot password?</a>','Sign in')+
      '<nav><a href="#register">Department Secretary signup</a><a href="#verify">Verify email or resend code</a></nav>'
    case 'register': {
      const deps=await api('/auth/departments')
      return '<p>Verify your EVSU email, then wait for MESO approval before signing in.</p>'+
        (deps.length ? form('register',field('Full name','full_name')+email+'<small>Use firstname.lastname@evsu.edu.ph</small>'+
        select('Department','department_id',[['','Select department'],...choices(deps)])+newPassword('password'),'Register') :
        '<p>No departments are available. Contact MESO.</p>')+'<a href="#login">Back to sign in</a>'
    }
    case 'verify': return '<p>Enter the signup code sent to your EVSU email.</p>'+form('verify',email+code+
      '<button type="button" class="secondary" id="resend">Resend code</button><p class="notice" role="status"></p>',
      'Verify email')+'<a href="#login">Back to sign in</a>'
    case 'forgot': return '<p>Enter your registered email to request a password reset code.</p>'+
      form('forgot-password',email,'Send reset code')+
      '<nav><a href="#reset">I have a code</a><a href="#login">Back to sign in</a></nav>'
    case 'reset': return form('reset-password',email+code+newPassword('new_password'),'Reset password')+
      '<nav><a href="#forgot">Request another code</a><a href="#login">Back to sign in</a></nav>'
    default: return ''
  }
}
