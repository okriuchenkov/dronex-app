/** @type {import('next').NextConfig} */
const nextConfig = {
  // A stray lockfile in a parent folder would otherwise be picked as the workspace root.
  turbopack: { root: __dirname },
  devIndicators: false,
  async rewrites() {
    return [{ source: '/api/:path*', destination: `${process.env.API_URL || 'http://localhost:8000'}/api/:path*` }]
  },
}

module.exports = nextConfig
