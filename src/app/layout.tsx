import type { Metadata, Viewport } from 'next';
import { Inter } from 'next/font/google';
import localFont from 'next/font/local';
import { headers } from 'next/headers';

import { WakingUp } from '@/components/WakingUp/WakingUp';
import { themeInitScript } from '@/lib/theme';
import './globals.css';

const kallisto = localFont({ src: '../../public/fonts/kallisto.otf', display: 'swap', variable: '--font-heading' });
const inter = Inter({ subsets: ['latin', 'cyrillic'], display: 'swap', variable: '--font-body' });

export const metadata: Metadata = {
  title: 'Dronex',
};

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  themeColor: [
    { media: '(prefers-color-scheme: dark)', color: '#101010' },
    { media: '(prefers-color-scheme: light)', color: '#ffffff' },
  ],
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const nonce = (await headers()).get('x-nonce') ?? undefined; // set by src/proxy.ts
  return (
    <html lang="en" suppressHydrationWarning className={`${kallisto.variable} ${inter.variable}`}>
      <head>
        <script nonce={nonce} dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body>
        {children}
        <WakingUp />
      </body>
    </html>
  );
}
