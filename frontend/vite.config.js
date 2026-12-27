import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const isGitHubPages = process.env.GITHUB_ACTIONS === 'true';

export default defineConfig({
  plugins: [react()],
  // GitHub Pages serves this repository beneath its project path.
  // Local development keeps root-relative URLs.
  base: isGitHubPages ? '/Bharat-Intraday-AI/' : '/',
  server: { port: 5173 },
});
