const header = document.querySelector('header')
const nav = header?.querySelector('nav')
const links = header?.querySelector('.nav-links')
const open = document.getElementById('open')
const menu = document.getElementById('menu')
if (open && menu) open.onclick = () => menu.showModal()
menu?.querySelector('nav')?.addEventListener('click', () => menu.close())

const narrow = matchMedia('(max-width: 1120px)')
let collapsedAt = 0
function syncNav() {
  if (!header || !nav || !links) return
  if (narrow.matches) {
    collapsedAt = 0
    delete header.dataset.navCollapsed
    return
  }
  if (header.clientWidth <= collapsedAt) return
  collapsedAt = 0
  delete header.dataset.navCollapsed
  const brand = header.querySelector('b')
  const wrapped = !!brand && nav.getBoundingClientRect().top - brand.getBoundingClientRect().top > 16
  const overflow = header.scrollWidth > header.clientWidth + 1 || nav.scrollWidth > nav.clientWidth + 1
  if (wrapped || overflow) {
    collapsedAt = header.clientWidth
    header.dataset.navCollapsed = 'true'
  }
}

if (header && nav && links) {
  syncNav()
  new ResizeObserver(syncNav).observe(header)
  window.addEventListener('resize', syncNav)
  document.fonts?.ready?.then(syncNav)
}

const contact = document.getElementById('contact')
if (contact) {
  contact.querySelector('button').disabled = false
  contact.onsubmit = (event) => {
    event.preventDefault()
    const { name, email, message } = Object.fromEntries(new FormData(contact))
    location.href =
      'mailto:?subject=World%20Without%20Light%20Pollution&body=' +
      encodeURIComponent([message, name, email].join('\n\n'))
  }
}
