import type { Promo } from '../types';

export const promos: Promo[] = [
  { id: 'promo-1', shop: 'Amazon', title: '-20% on delivery', discountPercent: 20, validFrom: '2023-06-06', validTo: '2023-06-06', logo: '/promos/amazon.svg' },
  { id: 'promo-2', shop: 'DXL', title: '-5% on delivery', discountPercent: 5, validFrom: '2023-06-06', validTo: '2023-06-06', logo: '/promos/dxl.svg' },
  { id: 'promo-3', shop: 'Samsung', title: '-20% on delivery', discountPercent: 20, validFrom: '2023-06-06', validTo: '2023-06-06', logo: '/promos/samsung.svg' },
];
