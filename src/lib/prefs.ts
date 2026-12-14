const LANGUAGE_KEY = 'dronex.language';
const RATING_KEY = 'dronex.rating';

export function getLanguage(): string {
  return (typeof window !== 'undefined' && localStorage.getItem(LANGUAGE_KEY)) || 'en';
}

export function setLanguage(code: string): void {
  localStorage.setItem(LANGUAGE_KEY, code);
}

export function saveRating(stars: 1 | 2 | 3 | 4 | 5): void {
  localStorage.setItem(RATING_KEY, String(stars));
}
