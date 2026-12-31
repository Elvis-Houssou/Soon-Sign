import { Console } from "./Console";

export default function Page() {
  return <Console domain={process.env.SS_PLATFORM_DOMAIN ?? "soonsign.com"} />;
}
