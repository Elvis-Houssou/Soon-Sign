import { getMe } from "@/lib/server";
import { Detail } from "./Detail";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const [{ id }, me] = await Promise.all([params, getMe()]);
  return <Detail id={id} isAdmin={me?.role === "admin"} />;
}
