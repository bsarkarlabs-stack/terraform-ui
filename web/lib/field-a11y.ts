// Ties a field's error (and hint) to its input, so a screen reader reads them with the field. The error element must
// have the id `${id}-error`.
export function fieldA11y(
  id: string,
  error: string | null | undefined,
  hintId?: string,
): { "aria-invalid": true | undefined; "aria-describedby": string | undefined } {
  const described = [hintId, error ? `${id}-error` : undefined].filter(Boolean).join(" ");
  return { "aria-invalid": error ? true : undefined, "aria-describedby": described || undefined };
}
