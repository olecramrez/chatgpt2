import { TEXT } from '../constants';

export function autoSubmit(event) {
  event.currentTarget.form?.requestSubmit();
}

export function buildSidebarFormData(form, changedField) {
  const formData = new FormData();
  formData.set('action', 'update_sidebar');

  if (changedField instanceof HTMLInputElement && changedField.type === 'checkbox') {
    formData.set(changedField.name, changedField.checked ? '1' : '0');
  } else if (changedField.name) {
    formData.set(changedField.name, changedField.value);
  }

  if (changedField.name !== 'model') {
    const modelInput = form.querySelector('[name="model"]');
    if (modelInput instanceof HTMLSelectElement) {
      formData.set('model', modelInput.value);
    }
  }

  if (changedField.name !== 'document_ocr_mode') {
    const ocrInput = form.querySelector('[name="document_ocr_mode"]');
    if (ocrInput instanceof HTMLSelectElement) {
      formData.set('document_ocr_mode', ocrInput.value);
    }
  }

  if (changedField.name !== 'temperature') {
    const temperatureInput = form.querySelector('[name="temperature"]');
    if (temperatureInput instanceof HTMLInputElement) {
      formData.set('temperature', temperatureInput.value);
    }
  }

  if (changedField.name !== 'split_large_file') {
    const splitInput = form.querySelector('[name="split_large_file"][type="checkbox"]');
    if (splitInput instanceof HTMLInputElement) {
      formData.set('split_large_file', splitInput.checked ? '1' : '0');
    }
  }

  if (changedField.name !== 'index_previous_conversations') {
    const indexInput = form.querySelector('[name="index_previous_conversations"][type="checkbox"]');
    if (indexInput instanceof HTMLInputElement) {
      formData.set('index_previous_conversations', indexInput.checked ? '1' : '0');
    }
  }

  if (changedField.name !== 'automatic_token_management') {
    const autoTokenInput = form.querySelector('[name="automatic_token_management"][type="checkbox"]');
    if (autoTokenInput instanceof HTMLInputElement) {
      formData.set('automatic_token_management', autoTokenInput.checked ? '1' : '0');
    }
  }

  if (changedField.name !== 'file_split_max_tokens') {
    const selectedSplit = form.querySelector('[name="file_split_max_tokens"]:checked');
    if (selectedSplit instanceof HTMLInputElement) {
      formData.set('file_split_max_tokens', selectedSplit.value);
    }
  }

  return formData;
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