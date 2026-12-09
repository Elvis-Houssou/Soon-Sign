import type { Metadata } from "next";
import { SignFlow } from "./SignFlow";

export const metadata: Metadata = { title: "Signer un document", robots: { index: false } };

export default async function Page({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return <SignFlow token={token} />;
}
