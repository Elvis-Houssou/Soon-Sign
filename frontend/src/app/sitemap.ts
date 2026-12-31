import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/site";

// shortcut: the home page only; when the trial opens, add /essai here and drop its noindex
export default function sitemap(): MetadataRoute.Sitemap {
  return [{ url: SITE_URL }];
}
