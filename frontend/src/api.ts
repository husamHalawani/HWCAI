export type Role = 'teacher' | 'student'
export interface User { id: number; email: string; name: string; role: Role }
export interface Course { id: number; name: string; code: string; join_code: string | null; teacher: User }
export type CheckType = 'test' | 'files' | 'ai_rubric'
export interface Check { id?: number; type: CheckType; name: string; weight: number; config: Record<string, unknown> }
export interface Assignment {
  id: number
  course_id: number
  title: string
  description: string
  due_at: string | null
  published?: boolean
  ai_questions_count: number
  ai_questions_weight: number
  ai_questions_focus?: string
  teacher_questions?: string[]
  checks: Check[]
  resources?: string[]
}
export interface CheckResult { name: string; type: CheckType; weight: number; score: number; feedback: string; output: string }
export interface Question { id: number; position: number; source: 'ai' | 'teacher'; text: string; answer: string | null; score: number | null; feedback: string }
export type Status = 'queued' | 'checking' | 'awaiting_answers' | 'grading_answers' | 'graded' | 'error'
export interface Submission {
  id: number
  assignment_id: number
  assignment_title: string
  student: User
  version: number
  status: Status
  error: string
  file_count: number
  created_at: string
  released: boolean
  computed_score: number | null
  override_score: number | null
  final_score: number | null
  teacher_comment: string
  results: CheckResult[]
  questions: Question[]
  files: string[]
}

const TOKEN_KEY = 'hwcai.token'
export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t: string | null) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY))

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const headers: Record<string, string> = {}
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let payload: BodyInit | undefined
  if (body instanceof FormData) payload = body
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  const res = await fetch(`/api${path}`, { method, headers, body: payload })
  if (!res.ok) {
    let message = res.statusText
    try {
      const data = await res.json()
      if (typeof data.detail === 'string') message = data.detail
      else if (Array.isArray(data.detail)) message = data.detail.map((d: { msg: string }) => d.msg).join('; ')
    } catch {
      /* not JSON */
    }
    if (res.status === 401) setToken(null)
    throw new ApiError(res.status, message)
  }
  const type = res.headers.get('content-type') ?? ''
  return (type.includes('application/json') ? res.json() : res.text()) as Promise<T>
}

export const api = {
  get: <T>(path: string) => request<T>('GET', path),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, body),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  del: <T>(path: string) => request<T>('DELETE', path),
}

/** Build multipart form data from picked files, keeping folder structure (webkitRelativePath). */
export function filesToForm(files: File[]): FormData {
  const form = new FormData()
  for (const f of files) form.append('files', f, f.webkitRelativePath || f.name)
  return form
}

export const STATUS_LABEL: Record<Status, string> = {
  queued: 'Queued',
  checking: 'Running checks',
  awaiting_answers: 'Waiting for your answers',
  grading_answers: 'Grading answers',
  graded: 'Graded',
  error: 'Error',
}

export const pct = (x: number | null | undefined) => (x == null ? '—' : `${Math.round(x * 100)}%`)
