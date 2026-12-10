export const APP_CONFIG = {
  API_BASE: '',
  BRAND_DEFAULT: 'Royal Haven Luxury PG',
};

export function initThemeManager() {
  const meta = document.querySelector('meta[name="color-scheme"]');
  const applyScheme = (val) => {
    if (meta) meta.content = val || 'light dark';
  };

  try {
    applyScheme(localStorage.getItem('color-scheme') || 'light dark');
  } catch {
    applyScheme('light dark');
  }

  window.addEventListener('storage', (e) => {
    if (e.key === 'color-scheme') {
      applyScheme(e.newValue || 'light dark');
    }
  });
}

export function setThemePreference(mode) {
  const meta = document.querySelector('meta[name="color-scheme"]');
  try {
    if (!mode || mode === 'system') {
      localStorage.removeItem('color-scheme');
      if (meta) meta.content = 'light dark';
    } else {
      localStorage.setItem('color-scheme', mode);
      if (meta) meta.content = mode;
    }
  } catch {
    if (meta) meta.content = mode === 'system' ? 'light dark' : mode;
  }
}

export function toggleThemeQuick() {
  const meta = document.querySelector('meta[name="color-scheme"]');
  const sysDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  const currentStored = (() => {
    try { return localStorage.getItem('color-scheme'); } catch { return null; }
  })();
  const currentlyDark = currentStored ? currentStored === 'dark' : sysDark;
  const target = currentlyDark ? 'light' : 'dark';
  const matchesSystem = (target === 'dark') === sysDark;

  if (matchesSystem) {
    setThemePreference('system');
  } else {
    setThemePreference(target);
  }
  if (meta && !currentStored && !matchesSystem) meta.content = target;
}
