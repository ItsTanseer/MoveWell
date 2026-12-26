(() => {
  const form = document.querySelector('.travel-search-form[data-station-suggest-url]');
  if (!form) return;
  const endpoint = form.dataset.stationSuggestUrl;

  for (const field of form.querySelectorAll('[data-station-field]')) {
    const name = field.dataset.stationField;
    const input = field.querySelector(`#id_${name}`);
    const code = form.querySelector(`#id_${name}_code`);
    const list = field.querySelector('.station-suggestions');
    if (!input || !code || !list) continue;
    let timer;
    let controller;
    let options = [];
    let active = -1;
    list.id = `${name}-station-suggestions`;
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-controls', list.id);
    input.setAttribute('aria-expanded', 'false');

    function hide() {
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
      active = -1;
    }

    function select(item) {
      input.value = `${item.name} (${item.code})`;
      code.value = item.code;
      hide();
      input.focus();
    }

    function showMessage(message) {
      list.replaceChildren();
      const note = document.createElement('p');
      note.className = 'station-suggestion-note';
      note.textContent = message;
      list.append(note);
      list.hidden = false;
      input.setAttribute('aria-expanded', 'true');
      options = [];
    }

    function render(items) {
      list.replaceChildren();
      options = items;
      active = -1;
      if (!items.length) {
        showMessage('No matching station. Try another spelling or a station code.');
        return;
      }
      items.forEach((item, index) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'station-suggestion';
        button.setAttribute('role', 'option');
        button.id = `${name}-station-option-${index}`;
        button.textContent = `${item.name} (${item.code})${item.city ? ` · ${item.city}` : ''}${item.state ? `, ${item.state}` : ''}`;
        button.addEventListener('click', () => select(item));
        list.append(button);
      });
      list.hidden = false;
      input.setAttribute('aria-expanded', 'true');
    }

    function highlight(index) {
      active = (index + options.length) % options.length;
      for (const [position, button] of [...list.querySelectorAll('.station-suggestion')].entries()) {
        button.classList.toggle('active', position === active);
      }
      input.setAttribute('aria-activedescendant', `${name}-station-option-${active}`);
    }

    input.addEventListener('input', () => {
      code.value = '';
      clearTimeout(timer);
      controller?.abort();
      const query = input.value.trim();
      if (query.length < 3) {
        hide();
        return;
      }
      timer = setTimeout(async () => {
        controller = new AbortController();
        try {
          const url = new URL(endpoint, window.location.href);
          url.searchParams.set('q', query);
          const response = await fetch(url, {signal: controller.signal, credentials: 'same-origin'});
          if (!response.ok) throw new Error('Station search unavailable');
          const data = await response.json();
          if (input.value.trim() === query) render(data.results || []);
        } catch (error) {
          if (error.name !== 'AbortError' && input.value.trim() === query) {
            showMessage('Station suggestions are unavailable. Try again shortly.');
          }
        }
      }, 500);
    });

    input.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') hide();
      if (!options.length || list.hidden) return;
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault();
        highlight(active === -1 ? (event.key === 'ArrowDown' ? 0 : options.length - 1)
                                : active + (event.key === 'ArrowDown' ? 1 : -1));
      } else if (event.key === 'Enter' && active >= 0) {
        event.preventDefault();
        select(options[active]);
      }
    });
    document.addEventListener('click', (event) => {
      if (!field.contains(event.target)) hide();
    });
  }
})();
