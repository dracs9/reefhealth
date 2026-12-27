import { NextResponse, type NextRequest } from "next/server";

/**
 * Route gating. ``ma_session`` is a non-sensitive marker cookie set beside the
 * httpOnly refresh cookie; it only says "a session probably exists". Real
 * authorisation happens in the API on every request.
 */
export function middleware(req: NextRequest) {
  const hasSession = req.cookies.get("ma_session")?.value === "1";
  const { pathname, search } = req.nextUrl;

  if (pathname.startsWith("/dev/") && process.env.NODE_ENV === "production")
    return new NextResponse(null, { status: 404 });
  if (process.env.NEXT_PUBLIC_DEMO_MODE === "true" && !pathname.startsWith("/dev/"))
    return NextResponse.redirect(new URL("/demo", req.url));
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

export const config = { matcher: ["/app/:path*", "/login", "/signup", "/forgot-password", "/reset-password/:path*", "/verify-email/:path*", "/r/:path*", "/dev/:path*"] };
