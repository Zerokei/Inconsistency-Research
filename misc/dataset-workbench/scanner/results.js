'use strict';

const byId = id => document.getElementById(id);
function expand(row, open) {
  const button = row.querySelector('button');
  button.setAttribute('aria-expanded', String(open));
  byId(button.getAttribute('aria-controls')).hidden = !open;
}

for (const row of document.querySelectorAll('.score')) {
  const button = row.querySelector('button');
  button.addEventListener('click', () => expand(row, button.getAttribute('aria-expanded') !== 'true'));
}

function navigate() {
  const params = new URLSearchParams(location.search);
  const view = params.get('view');
  const group = JSON.parse(document.body.dataset.groups)[params.get('group')];
  const detector = params.get('detector') || group;
  const tool = params.get('comparison') || (byId('tool-' + view) ? view : null);
  const root = params.get('gt');
  const caseId = params.get('case');
  let target = byId(location.hash.slice(1));
  if (!target && (root || caseId)) {
    const matches = [...byId('detail-tool-scanner').querySelectorAll('li')].filter(li =>
      root ? li.dataset.root === root : [...li.querySelectorAll('[data-case]')].some(a => a.dataset.case === caseId));
    if (matches.length) {
      expand(byId('tool-scanner'), true);
      for (const li of matches) {
        li.closest('details').open = true;
        li.dataset.selected = '';
      }
      target = matches[0];
    } else {
      target = byId('route-note');
      target.textContent = '该书签对应的记录在本次评测范围之外。';
      target.hidden = false;
    }
  }
  if (!target && detector) target = byId('detector-' + detector) || byId('detectors');
  if (!target && tool) target = byId('tool-' + tool);
  if (!target && ['uncovered', 'missed', 'unassigned', 'covered', 'scanner-only'].includes(view)) {
    target = byId('tool-scanner');
    for (const group of byId('detail-tool-scanner').querySelectorAll('details')) {
      group.open = group.dataset.field === (['covered', 'scanner-only'].includes(view) ? 'tp' : 'fn');
    }
  }
  if (!target && ['actaint-only','both','neither'].includes(view)) target = byId('tool-actaint');
  if (!target && params.size) target = byId(params.get('table') === 'system' ? 'detectors' : 'tools');
  if (target?.matches('.score')) expand(target, true);
  if (target) target.scrollIntoView({block: 'nearest', inline: 'nearest'});
}

navigate();
window.addEventListener('hashchange', navigate);
