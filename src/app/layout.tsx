import type { Metadata, Viewport } from 'next';
import localFont from 'next/font/local';

import './globals.css';

const kallisto = localFont({ src: '../../public/fonts/kallisto.otf', display: 'swap' });

export const metadata: Metadata = {
  title: 'Dronex',
};

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  themeColor: '#101010',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className={kallisto.className}>{children}</body>
    </html>
  );
}
