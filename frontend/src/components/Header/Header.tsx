import React, { useState } from 'react';
import { MenuItem } from '../../types';
import ThemeToggle from '../common/ThemeToggle';

interface HeaderProps {
  items: MenuItem[];
  activeId: string;
  onSelect: (id: string) => void;
}

const Header: React.FC<HeaderProps> = ({ items, activeId, onSelect }) => {
  return (
    <header className="bg-white dark:bg-gray-800 shadow-sm min-h-16 flex flex-wrap items-center px-3 md:px-6 py-2 z-50 relative shrink-0">
      <div className="text-xl font-bold md:mr-10 text-gray-900 dark:text-white flex items-center">
        Oh My Astock
      </div>
      <nav
        aria-label="主导航"
        className="flex flex-wrap md:space-x-2 items-center order-last md:order-none w-full md:w-auto text-sm md:text-base"
      >
        {items.map((item) => (
          <NavMenuItem key={item.id} item={item} activeId={activeId} onSelect={onSelect} />
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-2">
        <ThemeToggle />
        {import.meta.env.VITE_LAB && (
          <form method="post" action="/logout">
            <button className="px-3 py-2 text-sm text-gray-600 dark:text-gray-200 hover:text-blue-700">
              退出登录
            </button>
          </form>
        )}
      </div>
    </header>
  );
};

const NavMenuItem: React.FC<{
  item: MenuItem;
  activeId: string;
  onSelect: (id: string) => void;
}> = ({ item, activeId, onSelect }) => {
  const [isOpen, setIsOpen] = useState(false);

  // Check if this item or any of its children is active
  const isActive = item.id === activeId || item.children?.some((child) => child.id === activeId);

  if (item.children) {
    return (
      <div
        className="relative h-full flex items-center"
        onBlur={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget)) setIsOpen(false);
        }}
        onKeyDown={(e) => {
          if (e.key === 'Escape') {
            setIsOpen(false);
            e.currentTarget.querySelector('button')?.focus();
          }
        }}
      >
        <button
          aria-expanded={isOpen}
          onClick={() => setIsOpen(!isOpen)}
          className={`px-3 py-2 rounded-md transition-colors font-medium flex items-center gap-1 ${
            isActive
              ? 'text-blue-600 dark:text-blue-400'
              : 'text-gray-700 hover:text-blue-600 dark:text-gray-200 dark:hover:text-blue-400'
          }`}
        >
          {item.label}
          <svg
            className={`w-3 h-3 transition-transform ${isOpen ? 'rotate-180' : ''}`}
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
          </svg>
        </button>
        {isOpen && (
          <div className="absolute top-full right-0 md:left-0 w-44 bg-white dark:bg-gray-800 shadow-xl rounded-md py-1 border border-gray-100 dark:border-gray-700">
            {item.children.map((child) => (
              <button
                key={child.id}
                onClick={() => {
                  onSelect(child.id);
                  setIsOpen(false);
                }}
                className={`block w-full text-left px-4 py-2 text-sm transition-colors ${
                  child.id === activeId
                    ? 'bg-blue-50 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300'
                    : 'text-gray-700 hover:bg-gray-50 dark:text-gray-300 dark:hover:bg-gray-700'
                }`}
              >
                {child.label}
              </button>
            ))}
          </div>
        )}
      </div>
    );
  }

  return (
    <button
      onClick={() => onSelect(item.id)}
      className={`px-3 py-2 rounded-md transition-colors font-medium ${
        item.id === activeId
          ? 'text-blue-600 dark:text-blue-400'
          : 'text-gray-700 hover:text-blue-600 dark:text-gray-200 dark:hover:text-blue-400'
      }`}
    >
      {item.label}
    </button>
  );
};

export default Header;
