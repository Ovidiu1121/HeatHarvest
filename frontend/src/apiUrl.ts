// RH-48: where the backend lives. Local development uses the FastAPI server on port 8000;
// a hosted build sets VITE_API_URL (for example on Render) to the hosted backend's address.
export const LOCAL_API_URL = 'http://127.0.0.1:8000'

export function resolveApiUrl(value: string | undefined): string {
    const url = value?.trim().replace(/\/+$/, '')
    return url ? url : LOCAL_API_URL
}

// `?.` keeps this module loadable outside Vite (the Node unit tests), where import.meta.env does not exist.
export const API_URL = resolveApiUrl(import.meta.env?.VITE_API_URL)
