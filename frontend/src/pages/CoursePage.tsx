import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, type Assignment, type Course, type User } from '../api'
import { useAuth } from '../auth'

export default function CoursePage() {
  const { courseId } = useParams()
  const { user } = useAuth()
  const [course, setCourse] = useState<Course | null>(null)
  const [assignments, setAssignments] = useState<Assignment[]>([])
  const [students, setStudents] = useState<User[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    api.get<Course>(`/courses/${courseId}`).then(setCourse).catch((e) => setError(e.message))
    api.get<Assignment[]>(`/courses/${courseId}/assignments`).then(setAssignments).catch((e) => setError(e.message))
    if (user?.role === 'teacher') api.get<User[]>(`/courses/${courseId}/students`).then(setStudents)
  }, [courseId, user])

  if (error) return <p className="error">{error}</p>
  if (!course) return <p>Loading…</p>
  const isTeacher = user?.role === 'teacher'

  return (
    <div className="stack">
      <p><Link to="/">← Courses</Link></p>
      <h1>{course.name} <span className="muted">{course.code}</span></h1>
      {isTeacher && <p className="muted">Students join with code <strong>{course.join_code}</strong> · {students.length} enrolled</p>}
      <div className="row between">
        <h2>Assignments</h2>
        {isTeacher && <Link className="button" to={`/courses/${course.id}/assignments/new`}>New assignment</Link>}
      </div>
      {assignments.length === 0 && <p className="muted">No assignments yet.</p>}
      <ul className="list">
        {assignments.map((a) => (
          <li key={a.id} className="card">
            <Link to={`/assignments/${a.id}`}><strong>{a.title}</strong></Link>
            {a.published === false && <span className="tag">draft</span>}
            <div className="muted">
              {a.due_at ? `Due ${new Date(a.due_at).toLocaleString()}` : 'No deadline'} · {a.checks.length} checks
              {a.ai_questions_count > 0 && ` · ${a.ai_questions_count} AI questions`}
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
