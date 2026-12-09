// Mirrors of what backend/app/routers return.
export type Tenant = { name: string; app_name: string; color: string; mono: string; logo_url: string | null; slug: string };
export type Brand = Pick<Tenant, "app_name" | "color" | "mono" | "logo_url">;
export type Me = { id: string; email: string; full_name: string; role: "admin" | "member" };
export type DocItem = { id: string; ref: string; title: string; status: string; signers_done: number; signers_total: number; updated_at: string };
export type DocList = { total: number; items: DocItem[] };
export type Stats = { pending: number; completed_this_month: number; avg_sign_minutes: number | null };
export type CreatedDoc = { id: string; ref: string; title: string; status: string; page_count: number };
