// BrowserUI security · add data-verify="purpose" to the form.
export const formDialog = String.raw`
(() => {
  if (window.__formDialog) return;
  window.__formDialog = true;
  let busy = false;
  const approved = new WeakSet();
  window.addEventListener("submit", async event => {
    const form = event.target;
    const purpose = form.dataset.verify;
    const email = form.elements.namedItem("email")?.value.trim();
    if (!purpose || !email || approved.has(form)) return;
    if (form.hasAttribute("data-needs-choice") && !form.querySelector('input[type="radio"]:checked:not([value="off"])')) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    if (busy || form.elements.namedItem("company_site")?.value) return;
    busy = true;
    const dialog = document.createElement("dialog");
    dialog.setAttribute("aria-labelledby","verify-title");
    dialog.className = "ph-no-capture";
    dialog.style.cssText = "color-scheme:light dark;background:Canvas;color:CanvasText;margin:auto;padding:24px;border:1px solid GrayText;border-radius:18px;width:min(390px,90vw);box-sizing:border-box;font:16px/1.5 system-ui";
    dialog.innerHTML = '<h2 id="verify-title" style="font-weight:650;font-size:21px">Verify your email</h2>' +
      '<p role="status" style="margin:12px 0;overflow-wrap:anywhere">Sending a code…</p>' +
      '<form hidden><label>Six-digit code<input required inputmode="numeric" autocomplete="one-time-code" maxlength="6" pattern="[0-9]{6}" style="display:block;width:100%;box-sizing:border-box;font-size:22px;letter-spacing:.25em;padding:10px;border:1px solid GrayText;border-radius:8px;margin:6px 0 16px"></label>' +
      '<button style="background:CanvasText;color:Canvas;border-radius:24px;padding:10px 20px">Verify and submit</button></form>' +
      '<button type="button" hidden style="margin:16px 16px 0 0;text-decoration:underline">Resend code</button>' +
      '<button type="button" style="margin-top:16px;text-decoration:underline">Cancel</button>';
    document.body.append(dialog);
    const [verify,resend,cancel] = dialog.querySelectorAll("button");
    const entry = dialog.querySelector("form");
    const status = dialog.querySelector("p");
    const input = dialog.querySelector("input");
    let id, timer;
    dialog.onclose = () => { clearTimeout(timer); busy = false; dialog.remove(); };
    cancel.onclick = () => dialog.close();
    dialog.showModal();
    async function request(payload) {
      const response = await fetch("/api/form-code",{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({email,purpose,website:form.elements.namedItem("website")?.value,...payload})});
      const result = await response.json();
      if (!response.ok) throw Error(result.error || "Please try again.");
      return result;
    }
    async function send() {
      resend.hidden = true;
      verify.disabled = true;
      try {
        const result = await request({});
        if (!dialog.open) return;
        id = result.id;
        status.textContent = "Enter the code sent to " + email + ". It expires in 10 minutes.";
        entry.hidden = false;
        input.value = "";
        input.focus();
        timer = setTimeout(() => resend.hidden = false,61000);
      } catch (error) { status.textContent = error.message; resend.hidden = false; }
      finally { verify.disabled = false; }
    }
    resend.onclick = send;
    entry.onsubmit = async e => {
      e.preventDefault();
      if (verify.disabled) return;
      verify.disabled = resend.disabled = true;
      try {
        const {receipt} = await request({id,code:input.value});
        if (!dialog.open) return;
        const proof = document.createElement("input");
        proof.type = "hidden";
        proof.name = "formProof";
        proof.value = receipt;
        form.append(proof);
        approved.add(form);
        dialog.close();
        try { form.requestSubmit(event.submitter || undefined); }
        finally { approved.delete(form); proof.remove(); }
      } catch (error) { status.textContent = error.message; input.select(); }
      finally { verify.disabled = resend.disabled = false; }
    };
    await send();
  },true);
})();
`;
