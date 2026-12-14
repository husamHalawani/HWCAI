import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, type Course } from '../api'
import { useAuth } from '../auth'

export default function Dashboard() {
  const { user } = useAuth()
  const [courses, setCourses] = useState<Course[]>([])
  const [name, setName] = useState('')
  const [code, setCode] = useState('')
  const [joinCode, setJoinCode] = useState('')
  const [error, setError] = useState('')

  const load = () => api.get<Course[]>('/courses').then(setCourses).catch((e) => setError(e.message))
  useEffect(() => {
    load()
  }, [])

  async function create(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      await api.post('/courses', { name, code })
      setName('')
      setCode('')
      load()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function join(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      await api.post('/courses/join', { join_code: joinCode })
      setJoinCode('')
      load()
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <div className="stack">
      <h1>My courses</h1>
      {courses.length === 0 && <p className="muted">No courses yet.</p>}
      <div className="grid">
        {courses.map((c) => (
          <Link key={c.id} to={`/courses/${c.id}`} className="card course-card">
            <strong>{c.name}</strong>
            <span className="muted">{c.code}</span>
            {user?.role === 'teacher' ? <span className="muted">Join code: {c.join_code}</span> : <span className="muted">{c.teacher.name}</span>}
          </Link>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      {user?.role === 'teacher' ? (
        <form className="card row" onSubmit={create}>
          <input placeholder="Course name" value={name} onChange={(e) => setName(e.target.value)} required />
          <input placeholder="Code (e.g. CS101)" value={code} onChange={(e) => setCode(e.target.value)} />
          <button>Create course</button>
        </form>
      ) : (
        <form className="card row" onSubmit={join}>
          <input placeholder="Join code from your teacher" value={joinCode} onChange={(e) => setJoinCode(e.target.value)} required />
          <button>Join course</button>
        </form>
      )}
    </div>
  )
}
