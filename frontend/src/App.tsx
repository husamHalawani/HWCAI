import { Link, Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import AssignmentEditor from './pages/AssignmentEditor'
import AssignmentPage from './pages/AssignmentPage'
import CoursePage from './pages/CoursePage'
import Dashboard from './pages/Dashboard'
import Login from './pages/Login'
import SubmissionPage from './pages/SubmissionPage'

export default function App() {
  const { user, loading, signOut } = useAuth()
  if (loading) return <p className="page">Loading…</p>
  if (!user) return <Login />

  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">HWCAI</Link>
        <span className="muted">
          {user.name} · {user.role}
        </span>
        <button className="link" onClick={signOut}>Sign out</button>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/courses/:courseId" element={<CoursePage />} />
          <Route path="/courses/:courseId/assignments/new" element={<AssignmentEditor />} />
          <Route path="/assignments/:assignmentId" element={<AssignmentPage />} />
          <Route path="/assignments/:assignmentId/edit" element={<AssignmentEditor />} />
          <Route path="/submissions/:submissionId" element={<SubmissionPage />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </>
  )
}
