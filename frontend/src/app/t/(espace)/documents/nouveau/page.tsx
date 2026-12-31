import { getMe } from "@/lib/server";
import { Wizard } from "./Wizard";

export default async function Page() {
  const me = await getMe();
  return <Wizard phones={me ? { sms: me.sms, whatsapp: me.whatsapp } : undefined} />;
}
