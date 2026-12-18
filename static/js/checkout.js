// Keeps the displayed total and the "expected_total" safety field in sync with the selected shipping method.
// The server NEVER trusts this value for pricing: it recomputes everything and rejects the order if they differ.
document.addEventListener('DOMContentLoaded',()=>{
  const expected=document.getElementById('expected-total');
  const totalOut=document.getElementById('summary-total');
  const shippingOut=document.getElementById('summary-shipping');
  const unit=(totalOut&&totalOut.dataset.unit)||'تومان';
  document.querySelectorAll('input[name="shipping_method"]').forEach((radio)=>{
    radio.addEventListener('change',()=>{
      if(!radio.checked){return;}
      if(expected){expected.value=radio.dataset.total;}
      if(totalOut){totalOut.textContent=radio.dataset.totalLabel+' '+unit;}
      if(shippingOut){shippingOut.textContent=(radio.dataset.fee==='۰')?'رایگان':radio.dataset.fee+' '+unit;}
    });
  });
});
