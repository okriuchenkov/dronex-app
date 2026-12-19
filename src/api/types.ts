import type { components } from './schema';

export type OrderStatus = 'awaiting_payment' | 'payment_pending' | 'in_progress' | 'delivered' | 'cancelling' | 'cancelled';
export type Category = 'clothes' | 'food' | 'animals' | 'medicine' | 'electronics';
export type Stage = 'accepted' | 'sent' | 'arriving' | 'delivered';
export interface Order { id: string; trackingNumber: string; shop: string; category: Category; status: OrderStatus;
  createdAt: string; paidAt?: string | null; eta?: string | null; address: string; amount: number; taxes: number; discount?: number; uahPerUsd?: string; shopId: string; version: number; etaMinutes: number; drone?: string | null; departsAt?: string | null;
  goods?: number; // M6b: the goods at their checkout prices; 0 or absent for a delivery-only order
  heldUntil?: string | null; // M6b: an unpaid order holds its goods until then (null once paid or cancelled)
  lines?: OrderLine[] }
export type OrderLine = components['schemas']['OrderLineOut'];
export interface Quote { goods: number; amount: number; discount: number; taxes: number; total: number }
export interface NewCardInput { holder: string; number: string; exp: string; cvv: string }
export interface Promo { id: string; shop: string; title: string; discountPercent: number; validFrom: string; validTo: string; logo: string; used?: boolean }
export interface Notice { id: string; title: string; body: string; createdAt: string; read: boolean; orderId?: string }
export interface TrackingUpdate { orderId: string; route: [number, number][]; position: [number, number]; progress: number; stage: Stage;
  eta: string; departsAt: string; drone: string | null; status: OrderStatus; stages: { stage: Stage; at?: string }[]; events: { at: string; kind: 'wind' | 'hold'; delayS: number }[] }
// Backend types (generated from OpenAPI by `npm run gen:api`) under the M1 names; the rest move here with their modules.
export type Session = components['schemas']['Session'];
export type User = components['schemas']['UserOut'];
export type Card = Omit<components['schemas']['CardOut'], 'brand'> & { brand: components['schemas']['CardIn']['brand'] };
export type Payment = components['schemas']['PaymentOut'];
