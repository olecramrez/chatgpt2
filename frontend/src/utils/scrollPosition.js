export async function preserveWindowScroll(asyncAction) {
  const scrollY = window.scrollY;
  const result = await asyncAction();

  window.requestAnimationFrame(() => {
    window.scrollTo({ top: scrollY, behavior: 'instant' });
  });

  return result;
}