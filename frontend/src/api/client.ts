import createClient from "openapi-fetch";

import type { paths } from "./schema";

/** Typed client for the backend; paths and payloads come from the generated OpenAPI schema. */
export const api = createClient<paths>({ baseUrl: "" });

export const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly body?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === "object" && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object" && "message" in detail) {
      return String((detail as { message: unknown }).message);
    }
    return JSON.stringify(detail);
  }
  return `Request failed (${status})`;
}

type FetchResult<T> = { data?: T; error?: unknown; response: Response };

/** Unwrap an openapi-fetch result: return the data or throw an ApiError. */
export async function call<T>(request: Promise<FetchResult<T>>): Promise<T> {
  const { data, error, response } = await request;
  if (error !== undefined || !response.ok) {
    throw new ApiError(errorMessage(error, response.status), response.status, error);
  }
  return data as T;
}

/**
 * Same as `call`, for endpoints that do not declare a response model yet: the
 * schema types them as a loose object, so the caller names the shape.
 */
export async function callAs<T>(request: Promise<FetchResult<unknown>>): Promise<T> {
  return (await call(request)) as T;
}
