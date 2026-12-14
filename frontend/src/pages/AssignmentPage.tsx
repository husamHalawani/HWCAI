import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { STATUS_LABEL, api, filesToForm, type Assignment, type Submission } from '../api'
import { useAuth } from '../auth'

const folderProps = { webkitdirectory: '', directory: '' } as Record<string, string>

export default function AssignmentPage() {
  const { assignmentId } = useParams()
  const { user } = useAuth()
  const navigate = useNavigate()
  const [assignment, setAssignment] = useState<Assignment | null>(null)
  const [subs, setSubs] = useState<Submission[]>([])
  const [picked, setPicked] = useState<File[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const isTeacher = user?.role === 'teacher'

  useEffect(() => {
    api.get<Assignment>(`/assignments/${assignmentId}`).then(setAssignment).catch((e) => setError(e.message))
    api.get<Submission[]>(`/assignments/${assignmentId}/submissions`).then(setSubs)
  }, [assignmentId])

  async function submit() {
    setError('')
    setBusy(true)
    try {
      const sub = await api.post<Submission>(`/assignments/${assignmentId}/submissions`, filesToForm(picked))
      navigate(`/submissions/${sub.id}`)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  if (!assignment) return error ? <p className="error">{error}</p> : <p>Loading…</p>
  const latestPerStudent = Object.values(
    subs.reduce<Record<number, Submission>>((acc, s) => {
      if (!acc[s.student.id] || acc[s.student.id].version < s.version) acc[s.student.id] = s
      return acc
    }, {}),
  )
  const qTotal = assignment.ai_questions_count + (assignment.teacher_questions?.length ?? 0)

  return (
    <div className="stack">
      <p><Link to={`/courses/${assignment.course_id}`}>← Course</Link></p>
      <div className="row between">
        <h1>{assignment.title}</h1>
        {isTeacher && <Link className="button secondary" to={`/assignments/${assignment.id}/edit`}>Edit</Link>}
      </div>
      <p className="muted">{assignment.due_at ? `Due ${new Date(assignment.due_at).toLocaleString()}` : 'No deadline'}</p>
      {assignment.description && <div className="card pre">{assignment.description}</div>}

      <section className="card">
        <h3>How this is graded</h3>
        <ul>
          {assignment.checks.map((c, i) => (
            <li key={i}>{c.name} <span className="muted">({c.type === 'ai_rubric' ? 'AI rubric' : c.type}, weight {c.weight})</span></li>
          ))}
          {(assignment.ai_questions_count > 0 || qTotal > 0) && (
            <li>Follow-up questions after you submit <span className="muted">(weight {assignment.ai_questions_weight})</span></li>
          )}
        </ul>
      </section>

      {!isTeacher && (
        <section className="card stack">
          <h3>Submit your work</h3>
          <div className="row">
            <label className="button secondary">Choose files<input hidden type="file" multiple onChange={(e) => setPicked(Array.from(e.target.files ?? []))} /></label>
            <label className="button secondary">Choose a folder<input hidden type="file" {...folderProps} onChange={(e) => setPicked(Array.from(e.target.files ?? []))} /></label>
            <span className="muted">{picked.length ? `${picked.length} file(s) selected` : 'Zip files are extracted automatically.'}</span>
          </div>
          {error && <p className="error">{error}</p>}
          <div><button disabled={!picked.length || busy} onClick={submit}>{busy ? 'Uploading…' : 'Submit'}</button></div>
        </section>
      )}

      <section className="stack">
        <h2>{isTeacher ? 'Submissions (latest per student)' : 'Your submissions'}</h2>
        {subs.length === 0 && <p className="muted">None yet.</p>}
        <table>
          <thead>
            <tr>
              {isTeacher && <th>Student</th>}
              <th>Version</th>
              <th>Submitted</th>
              <th>Status</th>
              <th>Grade</th>
              {isTeacher && <th>Released</th>}
            </tr>
          </thead>
          <tbody>
            {(isTeacher ? latestPerStudent : subs).map((s) => (
              <tr key={s.id} onClick={() => navigate(`/submissions/${s.id}`)} className="clickable">
                {isTeacher && <td>{s.student.name}</td>}
                <td>v{s.version}</td>
                <td>{new Date(s.created_at).toLocaleString()}</td>
                <td><span className={`status ${s.status}`}>{STATUS_LABEL[s.status]}</span></td>
                <td>{s.final_score == null ? '—' : s.final_score}</td>
                {isTeacher && <td>{s.released ? 'Yes' : 'No'}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
