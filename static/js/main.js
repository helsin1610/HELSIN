document.addEventListener('DOMContentLoaded',()=>{
  // --- original behaviour: mobile menu toggle and auto-hiding messages ---
  const toggle=document.querySelector('.menu-toggle');const nav=document.querySelector('.main-nav');
  if(toggle&&nav){toggle.addEventListener('click',()=>{const open=nav.classList.toggle('is-open');toggle.setAttribute('aria-expanded',String(open));});}
  document.querySelectorAll('.message').forEach((item)=>{setTimeout(()=>item.classList.add('message-hide'),6500);});

  // --- confirmation prompts (CSP forbids inline onsubmit handlers) ---
  document.querySelectorAll('form[data-confirm]').forEach((form)=>{
    form.addEventListener('submit',(event)=>{if(!window.confirm(form.dataset.confirm)){event.preventDefault();}});
  });

  // --- product gallery thumbnails ---
  const mainImage=document.getElementById('main-product-image');
  document.querySelectorAll('.thumb-button').forEach((button)=>{
    button.addEventListener('click',()=>{if(mainImage&&button.dataset.full){mainImage.src=button.dataset.full;}});
  });
});
