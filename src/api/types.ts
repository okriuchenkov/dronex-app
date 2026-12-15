import type { components } from './schema';

export type OrderStatus = 'awaiting_payment' | 'in_progress' | 'delivered';
export type Category = 'clothes' | 'food' | 'animals' | 'medicine' | 'electronics';
export type Stage = 'accepted' | 'sent' | 'arriving' | 'delivered';
export interface Order { id: string; trackingNumber: string; shop: string; category: Category; status: OrderStatus;
  createdAt: string; eta?: string | null; address: string; amount: number; taxes: number }
export interface Quote { amount: number; discount: number; taxes: number; total: number }
export interface User { id: string; name: string; email: string; city: string; avatarUrl: string }
export interface Card { id: string; brand: 'visa' | 'mastercard'; last4: string; holder: string; exp: string; isDefault: boolean }
export interface NewCardInput { holder: string; number: string; exp: string; cvv: string }
export interface Promo { id: string; shop: string; title: string; discountPercent: number; validFrom: string; validTo: string; logo: string; used?: boolean }
export interface Notice { id: string; title: string; body: string; createdAt: string; read: boolean; orderId?: string }
export interface TrackingUpdate { orderId: string; route: [number, number][]; position: [number, number]; progress: number; stage: Stage;
  eta: string; stages: { stage: Stage; at?: string }[] }
// Backend types (generated from OpenAPI by `npm run gen:api`) under the M1 names; the rest move here with their modules.
export type Session = components['schemas']['Session'];
