import { api } from './http';
import type { Payment } from './types';

// The user's payments and refunds, newest first.
export const listPayments = () => api<Payment[]>('GET', '/payments');
