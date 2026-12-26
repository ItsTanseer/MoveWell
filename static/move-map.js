(() => {
  const form = document.querySelector('[data-map-form]');
  const dialog = document.querySelector('[data-pin-dialog]');
  if (!form || !dialog) return;
  const status = dialog.querySelector('[data-pin-status]');
  const apply = dialog.querySelector('[data-pin-apply]');
  let map, marker, field, selected;
  const say = message => { status.textContent = message; };
  function setPoint(point) {
    selected = point;
    marker.setLatLng(point);
    apply.disabled = false;
    say('Pin selected. Use this location to save its coordinates with the address.');
  }
  function open(target) {
    field = target;
    selected = null;
    apply.disabled = true;
    dialog.showModal();
    if (!window.L) { say('The map could not load. You can still enter the address.'); return; }
    const lat = Number(form.elements[target + '_lat']?.value);
    const lng = Number(form.elements[target + '_lng']?.value);
    const saved = lat && lng;
    const center = saved ? [lat, lng] : [20.5937, 78.9629];
    if (!map) {
      map = L.map(dialog.querySelector('[data-pin-map]'), {scrollWheelZoom: true, touchZoom: true, zoomControl: true}).setView(center, saved ? 16 : 5);
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19,
        referrerPolicy: 'strict-origin-when-cross-origin',
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>'
      }).addTo(map);
      marker = L.marker(center, {draggable: true}).addTo(map);
      map.on('click', event => setPoint(event.latlng));
      marker.on('dragend', () => setPoint(marker.getLatLng()));
    } else { map.setView(center, saved ? 16 : 5); marker.setLatLng(center); }
    setTimeout(() => map.invalidateSize(), 0);
    if (saved) setPoint(L.latLng(lat, lng));
    else say('Pan or zoom to your address, then tap the map or drag the pin.');
    if (!saved && navigator.geolocation) navigator.geolocation.getCurrentPosition(position => {
      if (!dialog.open || field !== target || selected) return;
      const nearby = [position.coords.latitude, position.coords.longitude];
      map.setView(nearby, 14);
      marker.setLatLng(nearby);
      say('Map centered near you. Tap the exact location to select it.');
    }, () => {}, {timeout: 5000, maximumAge: 60000});
  }
  form.querySelectorAll('[data-pin-open]').forEach(button => button.addEventListener('click', () => open(button.dataset.pinOpen)));
  dialog.querySelector('[data-pin-close]').addEventListener('click', () => dialog.close());
  apply.addEventListener('click', async () => {
    if (!selected) return;
    apply.disabled = true;
    say('Finding the address…');
    const chosenField = field;
    const chosen = selected;
    let address = '';
    try {
      const params = new URLSearchParams({lat: chosen.lat.toFixed(6), lng: chosen.lng.toFixed(6)});
      const response = await fetch(dialog.dataset.reverseUrl + '?' + params, {credentials: 'same-origin'});
      if (response.ok) address = (await response.json()).address || '';
    } catch (_) { /* Keep the chosen coordinates even if lookup is unavailable. */ }
    const input = form.elements[chosenField];
    const limit = input.maxLength > 0 ? input.maxLength : 300;
    if (address) input.value = address.slice(0, limit);
    else if (!input.value.trim() || !form.elements[chosenField + '_pin_selected']) input.value = `${chosen.lat.toFixed(6)}, ${chosen.lng.toFixed(6)}`;
    if (form.elements[chosenField + '_lat']) form.elements[chosenField + '_lat'].value = chosen.lat.toFixed(6);
    if (form.elements[chosenField + '_lng']) form.elements[chosenField + '_lng'].value = chosen.lng.toFixed(6);
    if (form.elements[chosenField + '_pin_selected']) form.elements[chosenField + '_pin_selected'].value = '1';
    form.querySelector(`[data-pin-result="${chosenField}"]`).textContent = address ? 'Address filled from the pin. Check it before saving.' : 'Pin saved. Check or edit the address before saving.';
    dialog.close();
    apply.disabled = false;
  });
  form.querySelectorAll('[data-pin-open]').forEach(button => form.elements[button.dataset.pinOpen].addEventListener('input', () => {
    const name = button.dataset.pinOpen;
    if (form.elements[name + '_pin_selected']) form.elements[name + '_pin_selected'].value = '';
    if (form.elements[name + '_lat']) form.elements[name + '_lat'].value = '';
    if (form.elements[name + '_lng']) form.elements[name + '_lng'].value = '';
  }));
})();
