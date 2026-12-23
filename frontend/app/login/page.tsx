"use client";

import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { getToken } from "@/lib/session";

function GoogleMark() {
  return (
    <svg
      aria-hidden="true"
      width="18"
      height="18"
      viewBox="0 0 18 18"
      xmlns="http://www.w3.org/2000/svg"
    >
      <path
        fill="#4285F4"
        d="M17.64 9.2045c0-.6381-.0573-1.2518-.1636-1.8409H9v3.4814h4.8436c-.2086 1.125-.8427 2.0782-1.7955 2.7164v2.2581h2.9087c1.7018-1.5668 2.6836-3.874 2.6836-6.615z"
      />
      <path
        fill="#34A853"
        d="M9 18c2.43 0 4.4673-.806 5.9564-2.1805l-2.9087-2.2581c-.8059.54-1.8368.859-3.0477.859-2.344 0-4.3282-1.5831-5.036-3.7104H.9574v2.3318C2.4382 15.9832 5.4818 18 9 18z"
      />
      <path
        fill="#FBBC05"
        d="M3.964 10.71c-.18-.54-.2822-1.1168-.2822-1.71s.1023-1.17.2823-1.71V4.9582H.9573C.3477 6.1732 0 7.5477 0 9s.3477 2.8268.9573 4.0418L3.964 10.71z"
      />
      <path
        fill="#EA4335"
        d="M9 3.5795c1.3214 0 2.5077.4541 3.4405 1.3459l2.5813-2.5814C13.4632.8918 11.4264 0 9 0 5.4818 0 2.4382 2.0168.9573 4.9582L3.964 7.29C4.6718 5.1627 6.656 3.5795 9 3.5795z"
      />
    </svg>
  );
}

function LoginScreen({ error }: { error?: string }) {
  return (
    <div className="min-h-screen bg-background">
      <div className="mx-auto flex min-h-screen w-full max-w-[430px] flex-col justify-center px-5 py-10">
        <p className="text-[11px] font-medium tracking-[0.16em] text-stone-400 uppercase">
          Personal shelf
        </p>
        <h1 className="mt-3 text-[2.7rem] font-normal leading-none tracking-tight text-stone-900">
          Liner Notes
        </h1>
        <p className="mt-4 text-sm leading-6 text-stone-600">
          Sign in with Google. Each account keeps its own CDs, liner notes, and
          AI insights.
        </p>
        {error ? (
          <p className="mt-5 rounded-xl bg-white px-3 py-3 text-sm text-stone-700 ring-1 ring-black/5">
            Sign-in did not finish. No shelf was opened.
          </p>
        ) : null}
        <a
          href={api.googleLoginUrl}
          className="mt-8 flex h-12 w-full items-center justify-center gap-3 rounded-full bg-white text-sm font-medium text-stone-800 shadow-sm ring-1 ring-black/10 transition-colors hover:bg-stone-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-stone-400"
        >
          <GoogleMark />
          Continue with Google
        </a>
        <p className="mt-4 text-xs leading-5 text-stone-500">
          Google is asked only for OpenID, email, and profile. Liner Notes does
          not read Gmail.
        </p>
      </div>
    </div>
  );
}

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const error = searchParams.get("error")
    ? "Sign-in did not finish. No shelf was opened."
    : "";

  useEffect(() => {
    if (getToken()) router.replace("/");
  }, [router]);

  return <LoginScreen error={error} />;
}

export default function LoginPage() {
  return (
    <Suspense fallback={<LoginScreen />}>
      <LoginForm />
    </Suspense>
  );
}
