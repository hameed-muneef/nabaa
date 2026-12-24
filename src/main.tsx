import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import '@fontsource/tajawal/400.css';
import '@fontsource/tajawal/500.css';
import '@fontsource/tajawal/700.css';
import './styles/tokens.css';
import './styles/base.css';

import { App } from './app/App';

const container = document.getElementById('root');
if (!container) {
  throw new Error('root element is missing from index.html');
}

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
