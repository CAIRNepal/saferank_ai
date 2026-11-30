import type { RouteObject } from 'react-router-dom'
import { Navigate } from 'react-router-dom'
import { HomePage } from '../pages/HomePage'

// The public site is a single holding page during the early research phase.
export const appRoutes: RouteObject[] = [
  { path: '/', element: <HomePage /> },
  { path: '*', element: <Navigate to="/" replace /> },
]
