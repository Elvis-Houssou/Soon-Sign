import { notFound } from "next/navigation";
import { getMe, getTenant } from "@/lib/server";
import { BrandForm } from "./BrandForm";

export default async function Page() {
  const [me, t] = await Promise.all([getMe(), getTenant()]);
  if (me?.role !== "admin" || !t) notFound();
  return <BrandForm tenant={{ app_name: t.app_name, color: t.color, mono: t.mono, logo_url: t.logo_url }} />;
}
