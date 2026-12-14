export const LANGUAGES = [
  { code: 'en', name: 'English' },
  { code: 'id', name: 'Bahasa Indonesia' },
  { code: 'zh', name: 'Chinese' },
  { code: 'de', name: 'Deutsch' },
  { code: 'sv', name: 'Sweden' },
  { code: 'ja', name: 'Japanese' },
  { code: 'es', name: 'Spanish' },
  { code: 'fr', name: 'French' },
  { code: 'it', name: 'Italian' },
  { code: 'pl', name: 'Polish' },
];

export const languageName = (code: string) => LANGUAGES.find((l) => l.code === code)?.name ?? 'English';
