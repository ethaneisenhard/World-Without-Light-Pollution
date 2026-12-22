const key='world-without-light-pollution:list-consent:v1'
export function optionalStorage(){
  try{return localStorage.getItem(key)==='yes'}catch{return false}
}
const status=document.getElementById('choice')
function showChoice(){
  status.textContent=optionalStorage()?'Optional storage is on.':'Only essentials are on.'
}
if(status){
  showChoice()
  window.addEventListener('pageshow',showChoice)
  window.addEventListener('storage',showChoice)
  for(const button of document.querySelectorAll('[data-choice]')){
    button.onclick=()=>{
      try{
        localStorage.setItem(key,button.dataset.choice)
        showChoice()
      }catch{status.textContent='Could not save your choice. Check your browser storage settings.'}
    }
  }
}
