import { t, getLanguage } from './i18n';

const form = document.querySelector<HTMLFormElement>('#join-form')!;
const questions = [...form.querySelectorAll<HTMLElement>('.question')];
const next = document.querySelector<HTMLButtonElement>('#next')!;
const previous = document.querySelector<HTMLButtonElement>('#previous')!;
const resend = document.querySelector<HTMLButtonElement>('#resend-code')!;
const status = document.querySelector<HTMLElement>('#form-status')!;
const field = (name: string) => form.elements.namedItem(name) as HTMLInputElement;
let step = 0, challenge = '', verifiedEmail = '', busy = false, resendAt = 0;
let receipt = '';

const setStatus = (message = '', error = false) => { status.textContent = t(message); status.dataset.message = message; status.classList.toggle('error', error); };
const renderSummary = () => {
  const summary = document.querySelector('#join-summary')!; summary.replaceChildren();
  const chosen = [...form.querySelectorAll<HTMLInputElement>('[name="interests"]:checked')].map(input => input.parentElement!.querySelector('span > span')!.textContent ?? '');
  const rows = [[t('Nombre completo'), `${field('first_name').value} ${field('last_name').value}`], [t('Correo confirmado'), field('email').value], [t('Estudios o vinculación'), field('studies').value], [t('Tus intereses'), chosen.join(', ') || t('No has seleccionado intereses.')]];
  for (const [label, value] of rows) { const term = document.createElement('dt'); const description = document.createElement('dd'); term.textContent = label; description.textContent = value; summary.append(term, description); }
};
const renderControls = () => {
  document.querySelector('#step-label')!.textContent = `${t('Paso')} ${step + 1} ${t('de')} ${questions.length}`;
  document.querySelector<HTMLElement>('#progress-fill')!.style.width = `${(step + 1) / questions.length * 100}%`;
  document.querySelector('.question-progress')!.setAttribute('aria-valuenow', String(step + 1));
  document.querySelector('#next-label')!.textContent = t(busy ? (step === 1 ? 'Enviando código…' : step === 2 ? 'Confirmando…' : 'Guardando tu solicitud…') : step === 1 ? 'Enviar código' : step === 2 ? 'Confirmar correo' : step === 6 ? 'Enviar mi inscripción' : 'Continuar');
  next.disabled = busy; previous.disabled = busy || step === 0;
};
const show = (index: number) => {
  step = index; questions.forEach((question, i) => { question.hidden = i !== index; });
  setStatus(); renderControls(); if (index === 6) renderSummary();
  (questions[index].querySelector<HTMLElement>('input:not([type="checkbox"]), textarea') ?? questions[index].querySelector<HTMLElement>('h2'))?.focus({ preventScroll: true });
  if (innerWidth <= 760) document.querySelector('.question-shell')?.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth' });
};
const request = async (path: string, body: Record<string, unknown>) => {
  const controller = new AbortController(); const timer = window.setTimeout(() => controller.abort(), 20000);
  try {
    const response = await fetch(`${import.meta.env.PUBLIC_API_URL || ''}${path}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...body, language: getLanguage() }), signal: controller.signal });
    const result = await response.json();
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Revisa los datos e inténtalo de nuevo.');
    return result;
  } catch (error) { if (error instanceof Error && error.name !== 'AbortError' && error.name !== 'TypeError') throw error; throw new Error('No hemos podido conectar. Inténtalo de nuevo; tus respuestas siguen aquí.'); }
  finally { window.clearTimeout(timer); }
};
const sendCode = async () => {
  if (Date.now() < resendAt) throw new Error('Espera un minuto antes de pedir otro código.');
  const result = await request('/api/inscriptions/request-code', { email: field('email').value, website: field('website').value });
  challenge = result.token; verifiedEmail = ''; resendAt = Date.now() + 60000;
  document.querySelector('#otp-email')!.textContent = field('email').value;
  document.querySelector<HTMLInputElement>('#otp-code')!.value = '';
};
form.addEventListener('submit', async event => {
  event.preventDefault(); if (busy) return;
  for (const input of questions[step].querySelectorAll<HTMLInputElement | HTMLTextAreaElement>('input, textarea')) if (!input.reportValidity()) return;
  busy = true; setStatus(); renderControls();
  try {
    if (step === 1) {
      if (verifiedEmail === field('email').value.trim().toLowerCase()) show(3);
      else { if (challenge && Date.now() < resendAt) { document.querySelector('#otp-email')!.textContent = field('email').value; show(2); } else { await sendCode(); show(2); } }
    } else if (step === 2) {
      await request('/api/inscriptions/verify-code', { email: field('email').value, token: challenge, code: document.querySelector<HTMLInputElement>('#otp-code')!.value });
      verifiedEmail = field('email').value.trim().toLowerCase(); show(3);
    } else if (step === 6) {
      const data = new FormData(form);
      const result = await request('/api/inscriptions', { first_name: data.get('first_name'), last_name: data.get('last_name'), email: data.get('email'), studies: data.get('studies'), interests: data.getAll('interests'), message: data.get('message'), consent: data.get('consent') === 'on', website: data.get('website'), verification_token: challenge });
      receipt = result.reference; form.hidden = true;
      const success = document.querySelector<HTMLElement>('#success')!; success.hidden = false;
      document.querySelector('#receipt')!.textContent = `${t('Referencia')}: ${receipt}`; success.focus();
    } else show(step + 1);
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Revisa los datos e inténtalo de nuevo.';
    if (step === 6 && message === 'Confirma tu correo antes de enviar la inscripción.') { verifiedEmail = ''; challenge = ''; resendAt = 0; show(1); }
    setStatus(message, true);
  }
  finally { busy = false; renderControls(); }
});
previous.addEventListener('click', () => { if (!busy) show(step === 3 && verifiedEmail ? 1 : Math.max(0, step - 1)); });
document.querySelector('#change-email')!.addEventListener('click', () => { if (!busy) show(1); });
field('email').addEventListener('input', () => { challenge = ''; verifiedEmail = ''; resendAt = 0; });
resend.addEventListener('click', async () => { if (busy) return; busy = true; resend.disabled = true; renderControls(); try { await sendCode(); setStatus('Código reenviado. Revisa tu correo.'); } catch (error) { setStatus(error instanceof Error ? error.message : 'No hemos podido conectar. Inténtalo de nuevo; tus respuestas siguen aquí.', true); } finally { busy = false; resend.disabled = false; renderControls(); } });
form.addEventListener('keydown', event => { if (event.key === 'Enter' && event.target instanceof HTMLElement && (event.target.tagName === 'H2' || (event.target instanceof HTMLTextAreaElement && (event.ctrlKey || event.metaKey)))) { event.preventDefault(); form.requestSubmit(); } });
document.addEventListener('languagechange', () => { renderControls(); if (step === 6) renderSummary(); setStatus(status.dataset.message || '', status.classList.contains('error')); if (receipt) document.querySelector('#receipt')!.textContent = `${t('Referencia')}: ${receipt}`; });
renderControls();
