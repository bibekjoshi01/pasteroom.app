import { NextResponse, type NextRequest } from "next/server";

export function proxy(request: NextRequest) {
  const response = NextResponse.next();

  // Shared room URLs carry private, short-lived room codes in the query string.
  // Ask crawlers to keep those URLs out of their indexes while still allowing
  // the public homepage to be indexed.
  if (request.nextUrl.pathname === "/" && request.nextUrl.searchParams.has("room")) {
    response.headers.set("X-Robots-Tag", "noindex, follow");
  }

  return response;
}

export const config = { matcher: "/" };
