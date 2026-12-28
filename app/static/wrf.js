import {api,esc,icon} from './ui.js'

export async function openWRF(view,trigger) {
  const id=trigger.dataset.wrf
  const endpoint='/requests/admin/'+id+'/wrf'
  const dialog=document.createElement('dialog')
  dialog.className='wrf-modal'
  dialog.setAttribute('aria-labelledby','wrf-title')
  dialog.innerHTML=`<header>
    <div class="row"><h2 id="wrf-title">Work Request Form</h2><span>Request #${esc(id)}</span>
      <button aria-label="Close" data-dismiss autofocus>${icon('x')}</button></div>
    <p>Changes made here apply only to this form and will not update the original request.</p>
    <small>Fill in the shaded fields. Check the text for personal details before sharing.</small>
    <p role="status">Loading document…</p>
  </header>
  <iframe title="Editable A4 work request" sandbox="allow-same-origin allow-modals"></iframe>
  <footer>
    <div role="alert"></div>
    <div class="row">
      <label><input type="checkbox" disabled> List checked personnel only</label>
      <button class="secondary" data-dismiss>Cancel</button>
      <button class="secondary" disabled data-print>${icon('printer')}Print</button>
      <button class="primary" disabled data-pdf>${icon('download')}Download PDF</button>
    </div>
  </footer>`
  view.append(dialog)
  window.lucide?.createIcons()
  const frame=dialog.querySelector('iframe')
  const message=dialog.querySelector('[role=status]')
  const error=dialog.querySelector('[role=alert]')
  const compact=dialog.querySelector('input')
  const print=dialog.querySelector('[data-print]')
  const download=dialog.querySelector('[data-pdf]')
  let dirty=false,busy=false
  function dismiss() {
    if(!busy && (!dirty || confirm('Discard your changes to this form?'))) dialog.close()
  }
  dialog.oncancel=e=>{ e.preventDefault(); dismiss() }
  dialog.querySelectorAll('[data-dismiss]').forEach(b=>b.onclick=dismiss)
  dialog.onclose=()=>{ dialog.remove(); trigger.focus() }
  dialog.showModal()
  try {
    const {html}=await api(endpoint)
    if(!dialog.open || !dialog.isConnected) return
    frame.onload=()=>{
      const doc=frame.contentDocument
      const sheet=doc.querySelector('main')
      if(!sheet) return
      if(!doc.images[0]?.naturalWidth) {
        message.textContent='Letterhead unavailable. Close and reopen the form.'
        return
      }
      message.textContent=sheet.dataset.partial==='yes'?
        'Materials are partially available. Review both options before printing.':''
      compact.disabled=false
      const workers=[...doc.querySelectorAll('.person')]
      const columns=doc.querySelector('.workers').children
      function checkFit() {
        // Leave a small rounding allowance below 297 mm at 96 CSS pixels per inch.
        const overflow=sheet.offsetHeight>1121 || sheet.scrollWidth>sheet.clientWidth
        error.textContent=overflow?'This form exceeds one A4 page. Shorten entries or list checked personnel only.':''
        print.disabled=download.disabled=busy||overflow
      }
      function update(event) {
        dirty=true
        const field=event.target
        if(field.name==='materials' && field.checked) {
          doc.querySelectorAll('[name=materials]').forEach(box=>box.checked=box===field)
        }
        if(field.closest('.edit')) {
          field.nextElementSibling.textContent=field.value
          const estimate=doc.querySelector('.estimated')
          if(estimate && field.name==='date_finish') estimate.hidden=!field.value
        }
        if(field===compact || (compact.checked && field.name==='personnel')) {
          workers.forEach(row=>row.hidden=compact.checked && !row.querySelector('input').checked)
          const visible=workers.filter(row=>!row.hidden)
          visible.forEach((row,i)=>columns[Number(i>=Math.ceil(visible.length/2))].append(row))
          if(field.name==='personnel') compact.focus()
        }
        checkFit()
      }
      compact.onchange=update
      doc.addEventListener('input',update)
      doc.addEventListener('keydown',e=>{
        if(e.key==='Escape') { e.preventDefault(); dismiss() }
      })
      checkFit()
      function values() {
        const data={personnel:[],materials:null,checked_only:compact.checked}
        for(const field of sheet.querySelectorAll('[name]')) {
          if(!field.reportValidity()) return
          if(field.name==='personnel') {
            if(field.checked) data.personnel.push(Number(field.value))
          } else if(field.name==='materials') {
            if(field.checked) data.materials=field.value
          } else if(field.type==='number') data[field.name]=field.value===''?null:field.valueAsNumber
          else if(field.type==='date'||field.type==='time') data[field.name]=field.value||null
          else data[field.name]=field.value
        }
        return data
      }
      print.onclick=()=>{
        if(values()) frame.contentWindow.print()
      }
      download.onclick=async()=>{
        const edits=values()
        if(!edits) return
        busy=frame.inert=compact.disabled=print.disabled=download.disabled=true
        error.textContent=''
        const previous=message.textContent
        message.textContent='Preparing PDF…'
        try {
          const {file,filename}=await api(endpoint+'.pdf','POST',edits,'download')
          if(!dialog.isConnected) return
          const link=document.createElement('a')
          link.href=URL.createObjectURL(file)
          link.download=filename
          link.click()
          setTimeout(()=>URL.revokeObjectURL(link.href),30000)
          dirty=false
        } catch(e) { error.textContent=e.message }
        finally {
          busy=frame.inert=compact.disabled=print.disabled=download.disabled=false
          message.textContent=previous
        }
      }
    }
    frame.srcdoc=html
  } catch(e) { message.textContent=''; error.textContent=e.message }
}
