// Local users start in the shipping workflow. The full workspace stays available.
export const shipping = new URLSearchParams(window.location.search).get('mode') !== 'general'
  && ['127.0.0.1', 'localhost'].includes(window.location.hostname);
