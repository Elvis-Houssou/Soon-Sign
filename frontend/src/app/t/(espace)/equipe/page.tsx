import { notFound } from "next/navigation";
import { getMe } from "@/lib/server";
import { Team } from "./Team";

export default async function Page() {
  const me = await getMe();
  if (me?.role !== "admin") notFound();
  return <Team meId={me.id} />;
}
