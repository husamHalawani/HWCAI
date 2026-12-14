import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { STATUS_LABEL, api, pct, type Submission } from '../api'
import { useAuth } from '../auth'

const BUSY = new Set(['queued', 'checking', 'grading_answers'])

export default function SubmissionPage() {
  const { submissionId } = useParams()
  const { user } = useAuth()
  const isTeacher = user?.role === 'teacher'
  const [sub, setSub] = useState<Submission | null>(null)
  const [answers, setAnswers] = useState<Record<number, string>>({})
  const [override, setOverride] = useState('')
  const [comment, setComment] = useState('')
  const [openFile, setOpenFile] = useState<{ path: string; text: string } | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    const s = await api.get<Submission>(`/submissions/${submissionId}`)
    setSub(s)
    return s
  }, [submissionId])

  useEffect(() => {
    load().then((s) => {
      setOverride(s.override_score == null ? '' : String(s.override_score))
      setComment(s.teacher_comment)
    }).catch((e) => setError(e.message))
  }, [load])

  // Poll while grading is in progress.
  useEffect(() => {
    if (!sub || !BUSY.has(sub.status)) return
    const t = setTimeout(load, 2000)
    return () => clearTimeout(t)
  }, [sub, load])

  async function sendAnswers() {
    setError('')
    setBusy(true)
    try {
      setSub(await api.post<Submission>(`/submissions/${submissionId}/answers`, { answers }))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function saveReview(release?: boolean) {
    setError('')
    try {
      const body: Record<string, unknown> = { override_score: override === '' ? null : Number(override), teacher_comment: comment }
      if (release !== undefined) body.released = release
      setSub(await api.patch<Submission>(`/submissions/${submissionId}/review`, body))
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function regrade() {
    setError('')
    try {
      setSub(await api.post<Submission>(`/submissions/${submissionId}/regrade`))
    } catch (err) {
      setError((err as Error).message)
    }
  }

  async function showFile(path: string) {
    const text = await api.get<string>(`/submissions/${submissionId}/files/${path.split('/').map(encodeURIComponent).join('/')}`)
    setOpenFile({ path, text: typeof text === 'string' ? text : JSON.stringify(text, null, 2) })
  }

  if (!sub) return error ? <p className="error">{error}</p> : <p>Loading…</p>
  const awaiting = sub.status === 'awaiting_answers'

  return (
    <div className="stack">
      <p><Link to={`/assignments/${sub.assignment_id}`}>← {sub.assignment_title}</Link></p>
      <div className="row between">
        <h1>{isTeacher ? `${sub.student.name} — ` : ''}Submission v{sub.version}</h1>
        <span className={`status ${sub.status}`}>{STATUS_LABEL[sub.status]}{BUSY.has(sub.status) && '…'}</span>
      </div>
      <p className="muted">Submitted {new Date(sub.created_at).toLocaleString()} · {sub.file_count} files</p>
      {sub.error && <p className="error">{sub.error}</p>}

      <section className="card grade">
        {sub.final_score != null ? (
          <>
            <div className="big">{sub.final_score}<span className="muted">/100</span></div>
            {isTeacher && sub.override_score != null && <p className="muted">Computed {sub.computed_score}, overridden by teacher.</p>}
            {sub.teacher_comment && <p className="pre">{sub.teacher_comment}</p>}
          </>
        ) : (
          <p className="muted">{isTeacher ? 'No grade yet.' : sub.status === 'graded' ? 'Your teacher has not released the grade yet.' : 'Your grade will appear here once grading is done and your teacher releases it.'}</p>
        )}
      </section>

      {awaiting && !isTeacher && (
        <section className="card stack highlight">
          <h2>Answer these questions to finish your submission</h2>
          <p className="muted small">Answer in your own words. Your answers are graded and count toward your grade.</p>
          {sub.questions.map((q) => (
            <label key={q.id}>
              <strong>{q.position + 1}. {q.text}</strong>
              <textarea rows={4} value={answers[q.id] ?? ''} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })} />
            </label>
          ))}
          {error && <p className="error">{error}</p>}
          <div><button disabled={busy} onClick={sendAnswers}>Submit answers</button></div>
        </section>
      )}

      <section className="stack">
        <h2>Checks</h2>
        {sub.results.length === 0 && <p className="muted">{BUSY.has(sub.status) ? 'Running…' : 'No checks.'}</p>}
        {sub.results.map((r, i) => (
          <div key={i} className="card">
            <div className="row between">
              <strong>{r.name}</strong>
              <span><span className="tag">{r.type === 'ai_rubric' ? 'AI rubric' : r.type}</span> {pct(r.score)} · weight {r.weight}</span>
            </div>
            {r.feedback && <p>{r.feedback}</p>}
            {r.output && <details><summary>Output</summary><pre>{r.output}</pre></details>}
          </div>
        ))}
      </section>

      {sub.questions.length > 0 && (!awaiting || isTeacher) && (
        <section className="stack">
          <h2>Follow-up questions</h2>
          {sub.questions.map((q) => (
            <div key={q.id} className="card">
              <div className="row between">
                <strong>{q.position + 1}. {q.text}</strong>
                <span><span className="tag">{q.source}</span> {pct(q.score)}</span>
              </div>
              <p className="pre">{q.answer ?? <em className="muted">Not answered yet</em>}</p>
              {q.feedback && <p className="muted">{q.feedback}</p>}
            </div>
          ))}
        </section>
      )}

      <section className="stack">
        <h2>Files</h2>
        <ul className="mono small files">
          {sub.files.map((f) => <li key={f}><button className="link" onClick={() => showFile(f)}>{f}</button></li>)}
        </ul>
        {openFile && (
          <div className="card">
            <div className="row between"><strong className="mono">{openFile.path}</strong><button className="link" onClick={() => setOpenFile(null)}>Close</button></div>
            <pre>{openFile.text}</pre>
          </div>
        )}
      </section>

      {isTeacher && (
        <section className="card stack">
          <h2>Review</h2>
          <div className="row">
            <label>Override grade (0–100, blank = use computed)<input type="number" min={0} max={100} step="any" className="narrow" value={override} onChange={(e) => setOverride(e.target.value)} /></label>
          </div>
          <label>Comment to student<textarea rows={3} value={comment} onChange={(e) => setComment(e.target.value)} /></label>
          {error && <p className="error">{error}</p>}
          <div className="row">
            <button onClick={() => saveReview()}>Save</button>
            {sub.released ? (
              <button className="secondary" onClick={() => saveReview(false)}>Hide grade from student</button>
            ) : (
              <button className="secondary" onClick={() => saveReview(true)}>Save and release to student</button>
            )}
            <button className="secondary" disabled={BUSY.has(sub.status)} onClick={regrade}>Re-run checks</button>
          </div>
        </section>
      )}
    </div>
  )
}
