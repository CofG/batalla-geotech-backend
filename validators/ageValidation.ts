export const MIN_BIRTH_DATE = '1940-01-01';
export const ADULT_AGE_ERROR_MESSAGE = 'Debes ser mayor de 18 años para postular';

function pad2(n: number): string {
  return String(n).padStart(2, '0');
}

/**
 * Returns YYYY-MM-DD representing the latest birth date allowed for an 18+ applicant today.
 */
export function getMaxAdultBirthDate(referenceDate: Date = new Date()): string {
  const year = referenceDate.getFullYear() - 18;
  const month = referenceDate.getMonth();
  const day = referenceDate.getDate();
  const target = new Date(year, month, day);
  // Handle Feb 29 on non-leap target years by rolling back to Feb 28
  if (target.getMonth() !== month) {
    target.setDate(0);
  }
  return `${target.getFullYear()}-${pad2(target.getMonth() + 1)}-${pad2(target.getDate())}`;
}

/**
 * Validates that a YYYY-MM-DD birth date is well-formed, >= 1940-01-01,
 * not in the future, and corresponds to a person aged 18 or older.
 * Returns an error message string when invalid, or null when valid.
 */
export function validateAdultBirthDate(
  rawDate: string | null | undefined,
  referenceDate: Date = new Date()
): string | null {
  const value = (rawDate || '').trim();
  if (!value) {
    return 'Debes ingresar tu fecha de nacimiento.';
  }

  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  if (!match) {
    return 'Ingresa una fecha de nacimiento válida.';
  }

  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  const parsed = new Date(year, month - 1, day);
  if (
    parsed.getFullYear() !== year ||
    parsed.getMonth() !== month - 1 ||
    parsed.getDate() !== day
  ) {
    return 'Ingresa una fecha de nacimiento válida.';
  }

  if (value < MIN_BIRTH_DATE) {
    return 'Ingresa una fecha de nacimiento válida (desde 1940-01-01).';
  }

  const maxBirthDate = getMaxAdultBirthDate(referenceDate);
  if (value > maxBirthDate) {
    return ADULT_AGE_ERROR_MESSAGE;
  }

  return null;
}
