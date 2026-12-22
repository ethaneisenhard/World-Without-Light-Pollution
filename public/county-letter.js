const root = document.querySelector('[data-nl-county-letter]')
const letter = root.querySelector('textarea')
const mail = root.querySelector('a')
const initial = mail.href.split('&body=')[0]
letter.oninput = () => {
  mail.href = initial + '&body=' + encodeURIComponent(letter.value)
}
const button = root.querySelector('button')
let timer
button.onclick = async () => {
  clearTimeout(timer)
  try {
    await navigator.clipboard.writeText(letter.value)
    button.textContent = 'Copied'
  } catch {
    letter.focus()
    letter.select()
    button.textContent = document.execCommand('copy') ? 'Copied' : 'Select Copy to finish'
  }
  timer = setTimeout(() => (button.textContent = 'Copy letter'), 2500)
}
