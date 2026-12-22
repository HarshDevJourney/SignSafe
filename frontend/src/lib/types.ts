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
  download_available: boolean;
  download_expires_at: string | null;
  chain_intact: boolean;
  broken_at: number | null;
  events: AuditEvent[];
};

export type DiffPart = { text: string; changed: boolean };

export type DiffRow = {
  op: "context" | "add" | "del";
  old_no: number | null;
  new_no: number | null;
  text: string;
  parts: DiffPart[] | null;
};

export type PageDiff = {
  status: "unchanged" | "changed" | "added" | "removed";
  old_page: number | null;
  new_page: number | null;
  label: string | null;
  additions: number;
  deletions: number;
  rows: DiffRow[];
  note: string | null;
};

export type ImageRegion = { x: number; y: number; w: number; h: number };

export type ImageDiff = {
  width: number;
  height: number;
  original_width: number;
  original_height: number;
  changed_percent: number;
  regions: ImageRegion[];
};

export type MerkleInfo = {
  root: string;
  leaf_kind: "pages" | "tiles";
  leaves: number;
  compared: number;
  snapshot_intact: boolean;
};

export type DiffReport = {
  kind: "text" | "image" | "binary";
  additions: number;
  deletions: number;
  pages: PageDiff[];
  notes: string[];
  image: ImageDiff | null;
  truncated: boolean;
  method: "simple" | "merkle";
  merkle: MerkleInfo | null;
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
  diff: DiffReport | null;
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
