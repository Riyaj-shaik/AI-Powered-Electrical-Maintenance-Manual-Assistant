async function request(url, options) {
  const response = await fetch(url, options);
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || data.error || `Request failed (${response.status})`);
  return data;
}

export function fetchManuals() {
  return request('/api/manuals');
}

export function searchManuals(payload) {
  return request('/api/chat', {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function fetchPageUrl(manualId, pageNumber) {
  return request(`/api/manuals/${encodeURIComponent(manualId)}/pages/${pageNumber}`);
}
