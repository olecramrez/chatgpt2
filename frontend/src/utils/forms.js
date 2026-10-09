import { TEXT } from '../constants';

export function autoSubmit(event) {
  event.currentTarget.form?.requestSubmit();
}

export function renderOcrCaption(mode) {
  if (mode === 'mistral') {
    return TEXT.ocrCaptionMistral;
  }
  if (mode === 'local') {
    return TEXT.ocrCaptionLocal;
  }
  return TEXT.ocrCaptionAuto;
}

export function escapeHtml(value) {
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}