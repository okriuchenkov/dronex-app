export class ApiError extends Error {
  constructor(public status: number, message: string, public field?: string, public code?: string) {
    super(message);
    this.name = 'ApiError';
  }
}
