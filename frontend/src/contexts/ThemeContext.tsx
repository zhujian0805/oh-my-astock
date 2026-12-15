import React, { createContext, useContext, useEffect, useState } from 'react';

type Theme = 'light' | 'dark';
type Preference = Theme | 'system';
const colorScheme = '(prefers-color-scheme: dark)';

const parsePreference = (value: string | null): Preference =>
  value === 'light' || value === 'dark' ? value : 'system';

interface ThemeContextType {
  theme: Theme;
  preference: Preference;
  setPreference: (preference: Preference) => void;
}

const ThemeContext = createContext<ThemeContextType | undefined>(undefined);

export const ThemeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [preference, setPreferenceState] = useState(() => {
    try {
      return parsePreference(localStorage.getItem('theme'));
    } catch {
      return 'system';
    }
  });
  const [system, setSystem] = useState<Theme>(() =>
    window.matchMedia(colorScheme).matches ? 'dark' : 'light'
  );
  const theme = preference === 'system' ? system : preference;

  useEffect(() => {
    const media = window.matchMedia(colorScheme);
    const syncSystem = () => setSystem(media.matches ? 'dark' : 'light');
    const syncPreference = (event: StorageEvent) => {
      if (event.storageArea === localStorage && (event.key === 'theme' || event.key === null)) {
        setPreferenceState(parsePreference(event.newValue));
      }
    };
    syncSystem();
    media.addEventListener('change', syncSystem);
    window.addEventListener('storage', syncPreference);
    return () => {
      media.removeEventListener('change', syncSystem);
      window.removeEventListener('storage', syncPreference);
    };
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    document
      .querySelector('meta[name="color-scheme"]')
      ?.setAttribute('content', preference === 'system' ? 'light dark' : preference);
  }, [theme, preference]);

  const setPreference = (value: Preference) => {
    setPreferenceState(value);
    try {
      if (value === 'system') localStorage.removeItem('theme');
      else localStorage.setItem('theme', value);
    } catch {
      /* The selection still applies for this page. */
    }
  };

  return (
    <ThemeContext.Provider value={{ theme, preference, setPreference }}>
      {children}
    </ThemeContext.Provider>
  );
};

export const useTheme = () => {
  const context = useContext(ThemeContext);
  if (context === undefined) {
    throw new Error('useTheme must be used within a ThemeProvider');
  }
  return context;
};
