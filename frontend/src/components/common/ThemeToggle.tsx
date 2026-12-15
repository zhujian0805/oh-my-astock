import { useTheme } from '../../contexts/ThemeContext';

export default function ThemeToggle() {
  const { theme, preference, setPreference } = useTheme();
  return (
    <select
      aria-label="主题"
      className="min-h-11 rounded-lg border border-gray-300 bg-gray-50 px-2 text-sm text-gray-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary-500 dark:border-gray-600 dark:bg-gray-800 dark:text-gray-100"
      value={preference}
      onChange={(event) => {
        const value = event.currentTarget.value;
        setPreference(value === 'light' || value === 'dark' ? value : 'system');
      }}
    >
      <option value="system">跟随系统（{theme === 'dark' ? '深色' : '浅色'}）</option>
      <option value="light">浅色</option>
      <option value="dark">深色</option>
    </select>
  );
}
