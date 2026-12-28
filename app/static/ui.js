export const esc = value => String(value ?? '').replaceAll('&','&amp;').replaceAll('<','&lt;')
  .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;")
export const label = s => esc(s).replaceAll('_',' ').replace(/^./, c => c.toUpperCase())
export const stamp = value => value ? new Date(value).toLocaleString('en-PH',
  {timeZone:'Asia/Manila', dateStyle:'medium', timeStyle:'short'}) : '—'
export const icon = name => `<i data-lucide="${name}" aria-hidden="true"></i>`
export const status = s => `<span class="status ${esc(s)}">${label(s)}</span>`
export const panel = body => `<section class="panel stack">${body}</section>`
export const field = (title,name,type='text',attrs='required') =>
  `<label>${title}<input type="${type}" name="${name}" ${attrs}></label>`
export const select = (title,name,rows,selected='',attrs='required') =>
  `<label>${title}<select name="${name}" ${attrs}>${rows.map(([id,text])=>
    `<option value="${esc(id)}" ${String(id)===String(selected)?'selected':''}>${esc(text)}</option>`).join('')}</select></label>`
export const form = (action,body,submit) =>
  `<form class="form" data-action="${action}" method="post">${body}
    <div role="alert"></div><button class="primary">${submit}</button></form>`
export const photo = field('Supporting photo · JPG, PNG or WEBP, up to 5 MiB','photo','file',
  'required accept="image/jpeg,image/png,image/webp"')
export const table = (columns,rows,empty='No records yet.') => rows.length ?
  `<div class="table-wrap" tabindex="0"><table><thead><tr>${columns.map(c=>`<th>${c}</th>`).join('')}</tr></thead>
   <tbody>${rows.map(row=>`<tr>${row.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` :
  panel(esc(empty))
export const stats = pairs => `<div class="stats">${pairs.map(([text,n])=>
  `<div class="card"><small>${text}</small><b>${n}</b></div>`).join('')}</div>`
export const choices = list => list.map(x=>[x.id,x.name])
export const signed = () => sessionStorage.getItem('access')

export async function api(path,method='GET',data,blob=false) {
  const headers = {}
  if (signed() && !path.startsWith('/auth/') && !['/requests/public','/requests/track'].includes(path))
    headers.Authorization = 'Bearer '+signed()
  let body = data
  if (data && !(data instanceof FormData)) {
    headers['Content-Type']='application/json'
    body=JSON.stringify(data)
  }
  let response
  try { response=await fetch(path,{method,headers,body,cache:'no-store'}) }
  catch { throw Error('Connection failed. Check your network and try again.') }
  if (response.ok && blob==='download') {
    const disposition=response.headers.get('Content-Disposition') || ''
    const filename=disposition.match(/filename="([^"]+)"/)?.[1]
    return {file:await response.blob(),filename}
  }
  if (response.ok && blob) return response.blob()
  const result=await response.json().catch(()=>({}))
  if (!response.ok) {
    if (response.status===401 && headers.Authorization) {
      sessionStorage.removeItem('access')
      location.hash='login'
    }
    const detail=result.detail
    throw Error(Array.isArray(detail) ? detail.map(e=>label(e.loc.at(-1))+' — '+e.msg).join('; ')
      : detail || 'Unable to complete the request. Try again.')
  }
  return result
}
