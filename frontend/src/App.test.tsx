import { render, screen } from '@testing-library/react'
import { vi, it, expect } from 'vitest'
import App from './App'
vi.mock('./api/client', () => ({ health: vi.fn(() => Promise.resolve({ status: 'ok' })) }))
it('renders the trip planner', () => { render(<App />); expect(screen.getByText('Plan a safer haul.')).toBeInTheDocument() })
