import React from 'react';
import ReactDOM from 'react-dom/client';
import OverlayHUD from './OverlayHUD';
import './styles/overlay.css';

ReactDOM.createRoot(document.getElementById('overlay-root')!).render(
  <React.StrictMode>
    <OverlayHUD />
  </React.StrictMode>
);