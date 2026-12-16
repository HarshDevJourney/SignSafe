export type CreateDocumentResponse = {
  document_id: string;
  signing_link: string;
  expires_at: string;
};

export type LinkInfo = {
  document_id: string;
  filename: string;
  signer_email: string;
  expires_at: string;
  is_image: boolean;
};

export type AuditEvent = {
  id: number;
  event_type: string;
  created_at: string;
  ip: string | null;
  event_hash: string;
  short_hash: string;
};

export type AuditResponse = {
  document_id: string;
  filename: string;
  is_image: boolean;
  status: string;
  chain_intact: boolean;
  broken_at: number | null;
  events: AuditEvent[];
};

export type VerifyResponse = {
  valid: boolean;
  document_id: string | null;
  filename: string | null;
  signer_email: string | null;
  file_hash_matches: boolean;
  seal_valid: boolean | null;
  audit_chain_intact: boolean | null;
  message: string;
};

export type PublicCheck = {
  document_id: string;
  filename: string;
  signed: boolean;
  signer_hint: string | null;
  signed_at: string | null;
  final_hash: string | null;
  seal_valid: boolean | null;
  audit_chain_intact: boolean;
};
