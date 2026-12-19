import type {
  AuditResponse,
  CreateDocumentResponse,
  LinkInfo,
  PublicCheck,
  VerifyResponse,
} from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";
export const MAILPIT_URL = "http://localhost:8025";
export const MAX_PDF_MB = 10;

export class ApiError extends Error {
  status: number;
  code: string;
  extra: Record<string, unknown>;

  constructor(status: number, code: string, message: string, extra: Record<string, unknown> = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.extra = extra;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new ApiError(0, "network", "Cannot reach the server. Check that the API is running.");
  }
  if (!res.ok) {
    let body: Record<string, unknown> = {};
    try {
      body = await res.json();
    } catch {
      /* non-JSON error body */
    }
    const message =
      typeof body.message === "string"
        ? body.message
        : body.detail
          ? "Check the form fields and try again."
          : "Something went wrong.";
    throw new ApiError(res.status, typeof body.error === "string" ? body.error : "error", message, body);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

const UPLOAD_EXTENSIONS = [".pdf", ".png", ".jpg", ".jpeg", ".webp"];
export const UPLOAD_ACCEPT = "application/pdf,image/png,image/jpeg,image/webp,.pdf,.png,.jpg,.jpeg,.webp";

/** Pre-check for the upload page: a PDF or an image (both keep their format). */
export function checkUpload(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!UPLOAD_EXTENSIONS.some((ext) => name.endsWith(ext))) return "Choose a PDF, PNG, JPG or WEBP file.";
  if (file.size > MAX_PDF_MB * 1024 * 1024) return `The file must be under ${MAX_PDF_MB} MB.`;
  return null;
}

/** For signed files, which can be slightly larger than the upload limit. The server checks the rest. */
export function checkSigned(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!UPLOAD_EXTENSIONS.some((ext) => name.endsWith(ext))) return "Choose a PDF, PNG, JPG or WEBP file.";
  if (file.size > (MAX_PDF_MB + 1) * 1000 * 1000) return "This file is too large.";
  return null;
}

/** SHA-256 in the browser. Returns null where Web Crypto is unavailable (plain-http LAN addresses). */
export async function sha256Hex(file: File): Promise<string | null> {
  if (typeof crypto === "undefined" || !crypto.subtle) return null;
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest)).map((b) => b.toString(16).padStart(2, "0")).join("");
}

export const api = {
  getCheck: (id: string) => request<PublicCheck>(`/check/${id}`),
  createDocument: (form: FormData) =>
    request<CreateDocumentResponse>("/documents", { method: "POST", body: form }),
  getLink: (token: string) => request<LinkInfo>(`/sign/${token}`),
  requestOtp: (token: string) =>
    request<{ sent: boolean; expires_in: number }>(`/sign/${token}/otp/request`, { method: "POST" }),
  verifyOtp: (token: string, code: string) =>
    request<{ session_token: string }>(`/sign/${token}/otp/verify`, json({ code })),
  submit: (token: string, sessionToken: string, signaturePng: string) =>
    request<{ document_id: string; final_hash: string }>(`/sign/${token}/submit`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Session-Token": sessionToken },
      body: JSON.stringify({ signature_png: signaturePng }),
    }),
  getAudit: (id: string) => request<AuditResponse>(`/documents/${id}/audit`),
  verifyPdf: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<VerifyResponse>("/verify", { method: "POST", body: form });
  },
  pdfUrl: (token: string) => `${API_URL}/sign/${token}/pdf`,
  downloadUrl: (id: string) => `${API_URL}/documents/${id}/download`,
};
