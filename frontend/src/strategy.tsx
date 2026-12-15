import { createRoot } from 'react-dom/client';
import Strategy from './pages/Strategy';
import { ThemeProvider } from './contexts/ThemeContext';
import ThemeToggle from './components/common/ThemeToggle';
import './styles/globals.css';

createRoot(document.getElementById('root')!).render(
  <ThemeProvider>
    <div className="mx-auto flex max-w-[1250px] justify-end px-3 pt-3">
      <ThemeToggle />
    </div>
    <Strategy />
  </ThemeProvider>
);
