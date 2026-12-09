// Mirrors of what backend/app/routers return.
export type Tenant = { name: string; app_name: string; color: string; mono: string; logo_url: string | null; slug: string };
export type Brand = Pick<Tenant, "app_name" | "color" | "mono" | "logo_url">;
export type Me = { id: string; email: string; full_name: string; role: "admin" | "member" };
export type DocItem = { id: string; ref: string; title: string; status: string; signers_done: number; signers_total: number; updated_at: string };
export type DocList = { total: number; items: DocItem[] };
export type Stats = { pending: number; completed_this_month: number; avg_sign_minutes: number | null };
export type CreatedDoc = { id: string; ref: string; title: string; status: string; page_count: number };
export type DocSigner = { id: string; position: number; full_name: string; email: string; phone: string | null; role: string;
  status: string; signed_at: string | null; refuse_reason: string | null; pages_viewed: number[] };
export type DocVersion = { id: string; seq: number; kind: string; label: string; sha256: string; created_at: string };
export type DocEvent = { id: string; type: string; signer_id: string | null; ip: string | null; user_agent: string | null;
  data: Record<string, unknown>; created_at: string };
export type DocDetail = { id: string; ref: string; title: string; status: string; folder_id: string | null; signature_level: string;
  placement: string; sequential: boolean; initials_each_page: boolean; message: string; expires_at: string | null; created_by: string;
  created_at: string; sent_at: string | null; completed_at: string | null; deleted_at: string | null; retention_until: string | null;
  signers: DocSigner[]; versions: DocVersion[]; events: DocEvent[] };
export type Folder = { id: string; name: string; parent_id: string | null };
