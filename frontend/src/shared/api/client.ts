export class ApiError extends Error {
  status: number
  code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

interface ErrorBody {
  error?: { code?: string; message?: string }
}

function toApiError(status: number, body: ErrorBody | null): ApiError {
  return new ApiError(
    status,
    body?.error?.code ?? 'unknown',
    body?.error?.message ?? `The request failed (error ${status}).`,
  )
}

// All API errors share the shape {"error": {"code", "message", "details"}}.
export async function apiGet<T>(path: string, params?: Record<string, string | number | undefined>) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== '') query.set(key, String(value))
  }
  const url = query.size ? `${path}?${query}` : path
  let res: Response
  try {
    res = await fetch(url)
  } catch {
    throw new ApiError(
      0,
      'network_error',
      'The application cannot connect to the server. Make sure that you are connected to the network.',
    )
  }
  if (!res.ok) throw toApiError(res.status, await res.json().catch(() => null))
  return (await res.json()) as T
}

// XMLHttpRequest instead of fetch: it reports upload progress.
export function uploadFile<T>(file: File, onProgress: (percent: number) => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', '/api/reports')
    xhr.responseType = 'json'
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100))
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve(xhr.response as T)
      else reject(toApiError(xhr.status, xhr.response as ErrorBody | null))
    }
    xhr.onerror = () =>
      reject(new ApiError(0, 'network_error', 'The upload failed. The application cannot connect to the server.'))
    const form = new FormData()
    form.append('file', file)
    xhr.send(form)
  })
}
