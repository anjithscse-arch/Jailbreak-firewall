export function extractApiErrorMessage(err: any, fallback: string): string {
  const status = err?.response?.status;
  const data = err?.response?.data;
  const detail = typeof data?.detail === 'string' ? data.detail : null;
  const structuredMsg = typeof data?.error?.message === 'string' ? data.error.message : null;

  if (detail) return detail;
  if (structuredMsg) return structuredMsg;
  if (status === 429) return 'Rate limit exceeded. Please wait a moment and try again.';
  if (status === 413) return 'Uploaded payload is too large.';
  if (status === 401) return 'Admin login required.';
  if (status === 403) return 'Administrative privileges required.';
  if (typeof err?.message === 'string' && err.message) return err.message;
  return fallback;
}
