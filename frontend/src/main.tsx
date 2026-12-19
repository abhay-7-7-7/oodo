import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import 'gisketch-neumorphism/styles.css';
import 'leaflet/dist/leaflet.css';
import './styles/index.css';
import './lib/i18n';
import { AppProviders } from './app/providers';
import { AppRoutes } from './routes/AppRoutes';

import { shouldUseMocks, startMswWorkerIfNeeded } from './mocks/runtimeFallback';

async function enableMocks() {
  if (!shouldUseMocks()) return;
  await startMswWorkerIfNeeded();
}

void enableMocks().then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AppProviders>
          <AppRoutes />
        </AppProviders>
      </BrowserRouter>
    </StrictMode>,
  );
});
