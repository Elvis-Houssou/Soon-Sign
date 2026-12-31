import type { NextConfig } from "next";

// Cache Components off: every page depends on the Host (tenant branding, session), nothing is shared between tenants.
// standalone: the Docker image only needs the files the server really uses.
const nextConfig: NextConfig = { output: process.env.DOCKER ? "standalone" : undefined };

export default nextConfig;
