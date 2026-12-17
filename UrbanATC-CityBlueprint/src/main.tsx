import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import './index.css';
import { BlueprintPage } from './pages/BlueprintPage';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BlueprintPage />
  </StrictMode>,
);
