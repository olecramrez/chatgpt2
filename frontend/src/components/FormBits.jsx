export function HiddenInput({ name, value, ...props }) {
  return <input type="hidden" name={name} value={value} {...props} />;
}

export function CsrfToken({ token }) {
  return <HiddenInput name="csrfmiddlewaretoken" value={token} />;
}