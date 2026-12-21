const builder = document.querySelector('#bouquet-builder');

if (builder) {
  const fields = Array.from(builder.querySelectorAll('input[data-stem]'));
  const stemById = new Map(fields.map(field => [field.dataset.stem, field]));
  const minStems = Number(builder.dataset.min);
  const maxStems = Number(builder.dataset.max);
  const money = value => `${String(value).replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0')} ₸`;
  const amount = field => field.disabled ? 0 : Number(field.value) || 0;
  const selection = builder.querySelector('#builder-selection');
  const emptySelection = builder.querySelector('#builder-empty');
  const countOutput = builder.querySelector('#builder-count');
  const wrapOutput = builder.querySelector('#builder-wrap-price');
  const totalOutput = builder.querySelector('#builder-total');
  const note = builder.querySelector('#builder-quantity-note');
  const submit = builder.querySelector('#builder-submit');
  const presetGroup = builder.querySelector('[data-preset-stem]');
  const presetStem = presetGroup && stemById.get(presetGroup.dataset.presetStem);
  const presetButtons = presetGroup ? Array.from(presetGroup.querySelectorAll('button')) : [];
  const filter = builder.querySelector('#stem-season');
  const emptySeason = builder.querySelector('#season-empty');
  const cards = Array.from(builder.querySelectorAll('[data-stem-card]'));

  function refresh() {
    let count = 0;
    let flowers = 0;
    const rows = [];
    for (const field of fields) {
      const quantity = amount(field);
      if (quantity <= 0) continue;
      count += quantity;
      flowers += quantity * Number(field.dataset.price);
      const row = document.createElement('li');
      const name = document.createElement('span');
      name.textContent = field.dataset.stemName;
      const units = document.createElement('strong');
      units.textContent = `${quantity} сабақ`;
      row.append(name, units);
      rows.push(row);
    }
    const wrap = Number(builder.querySelector('[name="wrap"]:checked')?.dataset.wrapPrice || 0);
    selection.replaceChildren(...rows);
    selection.hidden = rows.length === 0;
    emptySelection.hidden = rows.length > 0;
    countOutput.textContent = count;
    wrapOutput.textContent = wrap ? money(wrap) : 'Тегін';
    totalOutput.textContent = money(count ? flowers + wrap : 0);

    for (const field of fields) {
      const quantity = amount(field);
      const controls = field.closest('.stem-control');
      controls.querySelector('[data-step="-1"]').disabled = field.disabled || quantity <= 0;
      controls.querySelector('[data-step="1"]').disabled = field.disabled || quantity >= Number(field.max) || count >= maxStems;
    }
    for (const button of presetButtons) {
      button.disabled = count - amount(presetStem) + Number(button.dataset.preset) > maxStems;
    }

    if (submit) {
      const invalid = fields.some(field => !field.validity.valid);
      submit.disabled = invalid || count < minStems || count > maxStems;
      let message = '';
      if (invalid) message = 'Әр гүлдің санын қолда бар қорға сай енгізіңіз.';
      else if (count > maxStems) message = `Бір гүл шоғына ең көбі ${maxStems} сабақ қосуға болады.`;
      else if (count < minStems) message = `Кемінде ${minStems} сабақ таңдаңыз.`;
      note.textContent = message;
      note.hidden = !message;
    }
  }

  if (filter && cards.length) {
    filter.closest('label').hidden = false;
    filter.addEventListener('change', () => {
      for (const card of cards) card.hidden = filter.value !== '' && card.dataset.season !== filter.value;
      emptySeason.hidden = cards.some(card => !card.hidden);
    });
  }
  for (const field of fields) {
    if (!field.disabled) {
      for (const button of field.closest('.stem-control').querySelectorAll('button')) button.hidden = false;
    }
  }
  if (presetStem && presetButtons.length) presetGroup.hidden = false;

  builder.addEventListener('input', refresh);
  builder.addEventListener('click', event => {
    const step = event.target.closest('[data-step]');
    const preset = event.target.closest('[data-preset]');
    if (step) {
      const field = step.closest('.stem-control').querySelector('[data-stem]');
      field.value = Math.max(0, Math.min(Number(field.max), amount(field) + Number(step.dataset.step)));
      refresh();
    } else if (preset && presetStem) {
      presetStem.value = preset.dataset.preset;
      if (filter?.value && filter.value !== presetStem.closest('[data-stem-card]').dataset.season) {
        filter.value = '';
        filter.dispatchEvent(new Event('change'));
      }
      refresh();
    }
  });
  refresh();
}
