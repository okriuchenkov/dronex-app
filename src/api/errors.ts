export class ApiError extends Error {
  // body: the rest of the error JSON (`shop` of a 409 cart_other_shop, `lines` of a 409 out_of_stock)
  constructor(public status: number, message: string, public field?: string, public code?: string, public body: Record<string, unknown> = {}) {
    super(message);
    this.name = 'ApiError';
  }
}
