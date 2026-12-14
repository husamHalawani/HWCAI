import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, filesToForm, type Assignment, type Check, type CheckType } from '../api'

const CHECK_HELP: Record<CheckType, string> = {
  test: 'Runs a command in a sandbox next to the student files (plus your hidden files below). Exit code 0 = full marks.',
  files: 'Required files or folders, one per line. Wildcards like src/*.py are allowed. Score = share found.',
  ai_rubric: 'Plain-language criterion the AI grades from 0 to 100% with feedback.',
}

const blankCheck = (type: CheckType): Check => ({
  type,
  name: type === 'test' ? 'Tests pass' : type === 'files' ? 'Required files' : 'Rubric item',
  weight: 10,
  config: type === 'test' ? { command: 'python -m pytest -q', image: 'python:3.12-slim', timeout: 60 } : type === 'files' ? { paths: [] } : { instruction: '' },
})

function toLocalInput(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
}

export default function AssignmentEditor() {
  const { courseId, assignmentId } = useParams()
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [due, setDue] = useState('')
  const [published, setPublished] = useState(true)
  const [qCount, setQCount] = useState(3)
  const [qWeight, setQWeight] = useState(20)
  const [qFocus, setQFocus] = useState('')
  const [teacherQs, setTeacherQs] = useState('')
  const [checks, setChecks] = useState<Check[]>([])
  const [resources, setResources] = useState<string[]>([])
  const [course, setCourse] = useState<number | null>(courseId ? Number(courseId) : null)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!assignmentId) return
    api.get<Assignment>(`/assignments/${assignmentId}`).then((a) => {
      setTitle(a.title)
      setDescription(a.description)
      setDue(toLocalInput(a.due_at))
      setPublished(a.published ?? true)
      setQCount(a.ai_questions_count)
      setQWeight(a.ai_questions_weight)
      setQFocus(a.ai_questions_focus ?? '')
      setTeacherQs((a.teacher_questions ?? []).join('\n'))
      setChecks(a.checks)
      setResources(a.resources ?? [])
      setCourse(a.course_id)
    })
  }, [assignmentId])

  const updateCheck = (i: number, patch: Partial<Check>) => setChecks(checks.map((c, j) => (j === i ? { ...c, ...patch } : c)))
  const updateConfig = (i: number, key: string, value: unknown) => updateCheck(i, { config: { ...checks[i].config, [key]: value } })

  const tqList = teacherQs.split('\n').map((s) => s.trim()).filter(Boolean)
  const totalWeight = checks.reduce((s, c) => s + Number(c.weight || 0), 0) + (qCount + tqList.length > 0 ? Number(qWeight || 0) : 0)

  async function save(e: FormEvent) {
    e.preventDefault()
    setError('')
    setSaving(true)
    const body = {
      title,
      description,
      due_at: due ? new Date(due).toISOString() : null,
      published,
      ai_questions_count: Number(qCount),
      ai_questions_weight: Number(qWeight),
      ai_questions_focus: qFocus,
      teacher_questions: tqList,
      checks: checks.map(({ type, name, weight, config }) => ({ type, name, weight: Number(weight), config })),
    }
    try {
      const saved = assignmentId
        ? await api.put<Assignment>(`/assignments/${assignmentId}`, body)
        : await api.post<Assignment>(`/courses/${courseId}/assignments`, body)
      navigate(assignmentId ? `/assignments/${saved.id}` : `/assignments/${saved.id}/edit`)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  async function uploadResources(files: FileList | null) {
    if (!files?.length) return
    try {
      setResources(await api.post<string[]>(`/assignments/${assignmentId}/resources`, filesToForm(Array.from(files))))
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <form className="stack" onSubmit={save}>
      <p>{course && <Link to={`/courses/${course}`}>← Course</Link>}</p>
      <h1>{assignmentId ? 'Edit assignment' : 'New assignment'}</h1>

      <section className="card stack">
        <label>Title<input value={title} onChange={(e) => setTitle(e.target.value)} required /></label>
        <label>Instructions for students<textarea rows={5} value={description} onChange={(e) => setDescription(e.target.value)} /></label>
        <div className="row">
          <label>Deadline<input type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} /></label>
          <label className="inline"><input type="checkbox" checked={published} onChange={(e) => setPublished(e.target.checked)} /> Visible to students</label>
        </div>
      </section>

      <section className="card stack">
        <div className="row between">
          <h2>Checks</h2>
          <div className="row">
            <button type="button" className="secondary" onClick={() => setChecks([...checks, blankCheck('test')])}>+ Test</button>
            <button type="button" className="secondary" onClick={() => setChecks([...checks, blankCheck('files')])}>+ Required files</button>
            <button type="button" className="secondary" onClick={() => setChecks([...checks, blankCheck('ai_rubric')])}>+ AI rubric item</button>
          </div>
        </div>
        {checks.length === 0 && <p className="muted">Add the things the system should check in every submission.</p>}
        {checks.map((c, i) => (
          <div key={i} className="check-edit stack">
            <div className="row">
              <span className="tag">{c.type === 'ai_rubric' ? 'AI rubric' : c.type}</span>
              <input value={c.name} onChange={(e) => updateCheck(i, { name: e.target.value })} placeholder="Name" />
              <label className="inline">Weight<input type="number" min={0} step="any" className="narrow" value={c.weight} onChange={(e) => updateCheck(i, { weight: Number(e.target.value) })} /></label>
              <button type="button" className="link danger" onClick={() => setChecks(checks.filter((_, j) => j !== i))}>Remove</button>
            </div>
            <p className="muted small">{CHECK_HELP[c.type]}</p>
            {c.type === 'test' && (
              <div className="row">
                <input className="grow mono" value={String(c.config.command ?? '')} onChange={(e) => updateConfig(i, 'command', e.target.value)} placeholder="Command, e.g. python -m pytest -q" />
                <input className="mono" value={String(c.config.image ?? '')} onChange={(e) => updateConfig(i, 'image', e.target.value)} placeholder="Docker image" />
                <label className="inline">Timeout (s)<input type="number" className="narrow" value={Number(c.config.timeout ?? 60)} onChange={(e) => updateConfig(i, 'timeout', Number(e.target.value))} /></label>
              </div>
            )}
            {c.type === 'files' && (
              <textarea rows={3} className="mono" value={((c.config.paths as string[]) ?? []).join('\n')} onChange={(e) => updateConfig(i, 'paths', e.target.value.split('\n'))} placeholder={'README.md\nsrc/main.py'} />
            )}
            {c.type === 'ai_rubric' && (
              <textarea rows={3} value={String(c.config.instruction ?? '')} onChange={(e) => updateConfig(i, 'instruction', e.target.value)} placeholder="e.g. Uses recursion correctly and handles the empty list." />
            )}
          </div>
        ))}
      </section>

      <section className="card stack">
        <h2>Follow-up questions after submission</h2>
        <p className="muted small">After the checks run, the student must answer these in writing. The AI writes its questions about the student's own files and grades every answer.</p>
        <div className="row">
          <label>Number of AI questions<input type="number" min={0} max={20} className="narrow" value={qCount} onChange={(e) => setQCount(Number(e.target.value))} /></label>
          <label>Weight of all answers together<input type="number" min={0} step="any" className="narrow" value={qWeight} onChange={(e) => setQWeight(Number(e.target.value))} /></label>
        </div>
        <label>What should the AI ask about?<input value={qFocus} onChange={(e) => setQFocus(e.target.value)} placeholder="e.g. time complexity, why they chose this data structure" /></label>
        <label>Your own questions (one per line, asked to every student)<textarea rows={3} value={teacherQs} onChange={(e) => setTeacherQs(e.target.value)} /></label>
      </section>

      {assignmentId && (
        <section className="card stack">
          <h2>Hidden files for tests</h2>
          <p className="muted small">Copied next to the student's files before test checks run (e.g. your unit tests). Students never see them.</p>
          {resources.length > 0 ? <ul className="mono small">{resources.map((r) => <li key={r}>{r}</li>)}</ul> : <p className="muted">None uploaded.</p>}
          <div className="row">
            <input type="file" multiple onChange={(e) => uploadResources(e.target.files)} />
            {resources.length > 0 && (
              <button type="button" className="link danger" onClick={() => api.del<string[]>(`/assignments/${assignmentId}/resources`).then(setResources)}>Remove all</button>
            )}
          </div>
        </section>
      )}

      <p className="muted">Total weight: {totalWeight}. Each part counts as its weight ÷ total, and the final grade is out of 100.</p>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button disabled={saving}>{assignmentId ? 'Save' : 'Create and add hidden files'}</button>
      </div>
    </form>
  )
}
