'use strict';

const samples = {
  vigente: {
    name: 'Certidão vigente', issued: '2026-11-17', expires: '2027-05-15',
    quote: 'Valida ate: 15/05/2027', file: 'cnd-vigente.pdf',
  },
  vencida: {
    name: 'Certidão vencida', issued: '2025-01-10', expires: '2025-07-10',
    quote: 'Valida ate: 10/07/2025', file: 'cnd-vencida.pdf',
  },
  ilegivel: {
    name: 'Certidão sem validade legível', issued: '2026-11-17', expires: null,
    quote: 'Data de validade: [campo ilegivel / rasurado na emissao]', file: 'cnd-sem-validade.pdf',
  },
};

const byId = (id) => document.getElementById(id);
const views = ['evidencias', 'validade', 'revisao'];
const reviews = new Map();
const reference = byId('reference');
let selected = document.querySelector('input[name="amostra"]:checked').value;

function formatDate(iso) {
  return iso.split('-').reverse().join('/');
}

function publicResult() {
  const expires = samples[selected].expires;
  if (!reference.validity.valid) {
    return ['invalid', 'Data da consulta inválida', 'Informe uma data dentro do período da simulação.'];
  }
  if (!expires) {
    return ['manual', 'Revisão manual necessária', 'A validade está ilegível. A evidência é insuficiente para concluir a conferência temporal.'];
  }
  if (reference.value > expires) {
    return ['fail', 'Certidão vencida', 'O prazo de validade terminou em ' + formatDate(expires) + '.'];
  }
  return ['ok', 'Dentro do prazo', 'A validade se estende até ' + formatDate(expires) + ', inclusive.'];
}

function currentReview() {
  const key = selected + '/' + reference.value;
  if (!reviews.has(key)) {
    reviews.set(key, { stage: 'aberta', history: [] });
  }
  return reviews.get(key);
}

function showReview() {
  const review = currentReview();
  const [tone, verdict] = publicResult();
  byId('review-document').textContent = samples[selected].name;
  byId('review-verdict').textContent = reference.validity.valid
    ? formatDate(reference.value) + ' · ' + verdict
    : 'Informe uma data válida na etapa Validade.';
  byId('proposer').hidden = tone === 'invalid' || review.stage !== 'aberta';
  byId('checker').hidden = tone === 'invalid' || review.stage !== 'pendente';
  byId('empty-history').hidden = review.history.length > 0;
  byId('history').replaceChildren(...review.history.map((entry) => {
    const item = document.createElement('li');
    item.textContent = entry;
    return item;
  }));
}

function showSample() {
  const sample = samples[selected];
  byId('quote').textContent = sample.quote;
  byId('source-name').textContent = sample.name;
  byId('issue-date').textContent = formatDate(sample.issued);
  byId('pdf-link').href = './amostras/' + sample.file;
  const [tone, verdict, reason] = publicResult();
  byId('outcome').dataset.tone = tone;
  byId('verdict').textContent = verdict;
  byId('reason').textContent = reason;
  showReview();
}

function showView(focusTitle = false) {
  const fragment = window.location.hash.slice(1);
  if (focusTitle && fragment === 'conteudo') return;
  const active = views.includes(fragment) ? fragment : 'evidencias';
  for (const view of views) {
    const link = document.querySelector('[data-view="' + view + '"]');
    byId('panel-' + view).hidden = view !== active;
    if (view === active) link.setAttribute('aria-current', 'step');
    else link.removeAttribute('aria-current');
  }
  if (focusTitle) {
    byId('panel-' + active).querySelector('h2').focus();
  }
}

for (const radio of document.querySelectorAll('input[name="amostra"]')) {
  radio.addEventListener('change', () => {
    selected = radio.value;
    showSample();
    byId('notice').textContent = samples[selected].name + ' selecionada.';
  });
}
reference.addEventListener('input', showSample);
window.addEventListener('hashchange', () => showView(true));

const proposal = byId('proposal');
byId('submit-proposal').addEventListener('click', () => {
  const review = currentReview();
  if (review.stage !== 'aberta' || !reference.validity.valid) return;
  const action = proposal.selectedOptions[0].textContent;
  review.history.push('Analista A propôs: ' + action + '.');
  review.stage = 'pendente';
  showReview();
  byId('confirm').focus();
  byId('notice').textContent = 'Proposta registrada. Agora o analista B pode decidir.';
});

function checkProposal(confirmed) {
  const review = currentReview();
  if (review.stage !== 'pendente' || !reference.validity.valid) return;
  const message = confirmed ? 'Analista B confirmou o encaminhamento.' : 'Analista B devolveu a proposta para ajuste.';
  review.history.push(message);
  review.stage = confirmed ? 'finalizada' : 'aberta';
  showReview();
  (confirmed ? byId('history') : proposal).focus();
  byId('notice').textContent = message;
}
byId('confirm').addEventListener('click', () => checkProposal(true));
byId('return').addEventListener('click', () => checkProposal(false));

byId('workspace').hidden = false;
showSample();
showView();
