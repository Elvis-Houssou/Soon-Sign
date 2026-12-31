import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site";

/** Same file on every host: the console and the client spaces are kept out of search by the noindex of their layouts. */
export default function robots(): MetadataRoute.Robots {
  return { rules: { userAgent: "*", disallow: "/api/" }, sitemap: `${SITE_URL}/sitemap.xml` };
}
