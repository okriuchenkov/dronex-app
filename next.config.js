/** @type {import('next').NextConfig} */
const nextConfig = {
  // A stray lockfile in a parent folder would otherwise be picked as the workspace root.
  turbopack: { root: __dirname },
  devIndicators: false,
}

module.exports = nextConfig
