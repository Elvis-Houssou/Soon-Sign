import type { NextConfig } from "next";

// Cache Components off: every page depends on the Host (tenant branding, session), nothing is shared between tenants.
const nextConfig: NextConfig = {};

export default nextConfig;
