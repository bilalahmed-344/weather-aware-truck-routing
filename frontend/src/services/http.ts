import axios from 'axios'

export const API_TIMEOUT_MS = 20_000

export const http = axios.create({
  baseURL: import.meta.env?.VITE_API_BASE_URL || 'http://localhost:8000/api',
  timeout: API_TIMEOUT_MS,
  headers: { Accept: 'application/json' },
})
