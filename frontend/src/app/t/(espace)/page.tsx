import { getMe } from "@/lib/server";
import { Dashboard } from "./Dashboard";

export default async function Page() {
  const me = await getMe();
  return <Dashboard firstName={me?.full_name.split(/\s+/)[0] ?? ""} />;
}
