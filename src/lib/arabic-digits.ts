const ARABIC_INDIC = '٠١٢٣٤٥٦٧٨٩';
const EXTENDED_ARABIC_INDIC = '۰۱۲۳۴۵۶۷۸۹';

/**
 * يقبل ما يكتبه المستخدم فعلًا على لوحة مفاتيح عربية: الأرقام العربية الهندية (٠-٩)،
 * والفارسية (۰-۹)، والفاصلة العشرية العربية (٫)، والفاصلة الألفية (٬).
 * يعيد نصًا بالأرقام الغربية كي يفهمه Number().
 */
export function toWesternDigits(input: string): string {
  let out = '';
  for (const char of input) {
    const arabic = ARABIC_INDIC.indexOf(char);
    if (arabic >= 0) {
      out += String(arabic);
      continue;
    }
    const extended = EXTENDED_ARABIC_INDIC.indexOf(char);
    if (extended >= 0) {
      out += String(extended);
      continue;
    }
    if (char === '٫' || char === ',') {
      out += '.';
      continue;
    }
    if (char === '٬' || char === ' ') {
      continue;
    }
    out += char;
  }
  return out;
}

/** يحوّل إحداثيًا مكتوبًا بأي أرقام إلى رقم، أو null إن لم يكن رقمًا معقولًا. */
export function parseCoordinate(input: string, limit: number): number | null {
  const normalized = toWesternDigits(input).trim();
  if (normalized === '' || !/^-?\d*(\.\d*)?$/.test(normalized)) return null;
  const value = Number(normalized);
  if (!Number.isFinite(value)) return null;
  if (Math.abs(value) > limit) return null;
  return value;
}
