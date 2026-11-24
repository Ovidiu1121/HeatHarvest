import { existsSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { defineConfig, devices } from '@playwright/test'

// End-to-end tests run locally only: Chromium, real FastAPI backend, Vite dev server.
const backendDir = fileURLToPath(new URL('../backend/', import.meta.url))
const python = fileURLToPath(new URL(
    process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python',
    new URL('../backend/', import.meta.url),
))

if (!existsSync(python)) {
    throw new Error(`Backend virtual environment not found at ${python}. Set up backend/.venv first (see README).`)
}

export default defineConfig({
    testDir: './e2e',
    fullyParallel: true,
    retries: 0,
    reporter: [['list'], ['html', { open: 'never' }]],
    use: {
        // The backend's CORS policy only allows this exact origin.
        baseURL: 'http://localhost:5173',
        trace: 'retain-on-failure',
        screenshot: 'only-on-failure',
    },
    projects: [
        { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    ],
    webServer: [
        {
            name: 'backend',
            command: `"${python}" -m uvicorn app.main:app --host 127.0.0.1 --port 8000`,
            cwd: backendDir,
            url: 'http://127.0.0.1:8000/health',
            reuseExistingServer: true,
        },
        {
            name: 'frontend',
            // strictPort: fail instead of moving to another port, which CORS would block.
            command: 'npm run dev -- --host localhost --port 5173 --strictPort',
            url: 'http://localhost:5173',
            reuseExistingServer: true,
        },
    ],
})
