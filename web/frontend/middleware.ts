import { NextResponse, type NextRequest } from "next/server";

/**
 * Route gating. ``ma_session`` is a non-sensitive marker cookie set beside the
 * httpOnly refresh cookie; it only says "a session probably exists". Real
 * authorisation happens in the API on every request.
 */
export function middleware(req: NextRequest) {
  const hasSession = req.cookies.get("ma_session")?.value === "1";
  const { pathname, search } = req.nextUrl;

  if (pathname.startsWith("/app") && !hasSession) {
    const url = req.nextUrl.clone();
    url.pathname = "/login";
    url.search = `?next=${encodeURIComponent(pathname + search)}`;
    return NextResponse.redirect(url);
  }
  if ((pathname === "/login" || pathname === "/signup") && hasSession) {
    const url = req.nextUrl.clone();
    url.pathname = "/app";
    url.search = "";
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = { matcher: ["/app/:path*", "/login", "/signup"] };
